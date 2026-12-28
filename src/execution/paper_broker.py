"""Paper broker – executes orders against the Portfolio simulator."""

from __future__ import annotations

from typing import Optional

from loguru import logger

from src.portfolio.portfolio import Portfolio, Trade
from src.strategy.base import Signal, SignalAction
from src.risk.manager import RiskManager


class PaperBroker:
    def __init__(
        self,
        portfolio: Portfolio,
        risk_manager: RiskManager,
        slippage_bps: float = 5.0,
        commission: float = 0.0,
    ):
        self.portfolio = portfolio
        self.risk = risk_manager
        self.slippage_bps = slippage_bps
        self.commission = commission

    def process_signals(self, signals: list[Signal]) -> list[Trade]:
        """Turn strategy signals into simulated trades under risk constraints."""
        executed: list[Trade] = []
        equity = self.portfolio.equity()
        cash = self.portfolio.cash
        exposure = self.portfolio.exposure()

        # Update risk equity tracking
        self.risk.update_equity(equity)

        if self.risk.halted:
            logger.warning(f"Broker halted: {self.risk.halt_reason}")
            return executed

        # First handle exits / sells
        for sig in signals:
            if sig.action in (SignalAction.SELL, SignalAction.CLOSE):
                current_qty = self.portfolio.positions.get(sig.symbol)
                if current_qty and current_qty.quantity > 0:
                    trade = self.portfolio.close_position(
                        sig.symbol, sig.price, reason=sig.reason
                    )
                    if trade:
                        executed.append(trade)

        # Then handle entries
        for sig in signals:
            if sig.action != SignalAction.BUY:
                continue

            current_qty = 0.0
            if sig.symbol in self.portfolio.positions:
                current_qty = self.portfolio.positions[sig.symbol].quantity

            target_qty = self.risk.size_position(
                signal=sig,
                equity=equity,
                cash=cash,
                current_exposure=exposure,
                current_qty=current_qty,
            )

            if target_qty > current_qty:
                delta = target_qty - current_qty
                trade = self.portfolio.execute_order(
                    symbol=sig.symbol,
                    side="BUY",
                    quantity=delta,
                    price=sig.price,
                    commission=self.commission,
                    reason=sig.reason,
                    slippage_bps=self.slippage_bps,
                )
                if trade:
                    executed.append(trade)
                    # Update running exposure/cash for subsequent sizing
                    equity = self.portfolio.equity()
                    cash = self.portfolio.cash
                    exposure = self.portfolio.exposure()

        return executed

    def check_and_apply_stops(self, prices: dict[str, float]) -> list[Trade]:
        """Scan open positions for stop-loss / take-profit / trailing."""
        closed: list[Trade] = []
        for symbol, pos in list(self.portfolio.positions.items()):
            price = prices.get(symbol, pos.current_price)
            reason = self.risk.check_stops(
                symbol=symbol,
                entry_price=pos.avg_entry,
                current_price=price,
                quantity=pos.quantity,
                high_water=pos.high_water,
            )
            if reason:
                trade = self.portfolio.close_position(symbol, price, reason=reason)
                if trade:
                    closed.append(trade)
                    logger.info(f"Stop triggered ({reason}) on {symbol}")
        return closed
