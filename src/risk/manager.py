"""Risk management – position sizing, stops, circuit breakers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from loguru import logger

from src.strategy.base import Signal, SignalAction


@dataclass
class RiskConfig:
    max_position_pct: float = 0.10
    max_total_exposure: float = 0.80
    stop_loss_pct: float = 0.05
    take_profit_pct: float = 0.12
    max_daily_loss_pct: float = 0.03
    max_drawdown_pct: float = 0.15
    trailing_stop_pct: float = 0.04
    min_cash_reserve: float = 0.15


@dataclass
class PositionRisk:
    symbol: str
    entry_price: float
    quantity: float
    stop_price: float
    take_profit_price: float
    trailing_stop: Optional[float] = None


class RiskManager:
    def __init__(self, config: RiskConfig | dict):
        if isinstance(config, dict):
            self.cfg = RiskConfig(**{k: v for k, v in config.items() if k in RiskConfig.__annotations__})
        else:
            self.cfg = config

        self.peak_equity: float = 0.0
        self.daily_start_equity: float = 0.0
        self.halted: bool = False
        self.halt_reason: str = ""

    def update_equity(self, equity: float, is_new_day: bool = False) -> None:
        if is_new_day or self.daily_start_equity == 0.0:
            self.daily_start_equity = equity
        self.peak_equity = max(self.peak_equity, equity)

        # Circuit breakers
        if self.daily_start_equity > 0:
            daily_pnl_pct = (equity - self.daily_start_equity) / self.daily_start_equity
            if daily_pnl_pct <= -self.cfg.max_daily_loss_pct:
                self.halted = True
                self.halt_reason = f"Daily loss limit hit: {daily_pnl_pct:.2%}"
                logger.warning(self.halt_reason)

        if self.peak_equity > 0:
            dd = (self.peak_equity - equity) / self.peak_equity
            if dd >= self.cfg.max_drawdown_pct:
                self.halted = True
                self.halt_reason = f"Max drawdown hit: {dd:.2%}"
                logger.warning(self.halt_reason)

    def reset_halt(self) -> None:
        self.halted = False
        self.halt_reason = ""
        logger.info("Risk halt reset")

    def size_position(
        self,
        signal: Signal,
        equity: float,
        cash: float,
        current_exposure: float,
        current_qty: float = 0.0,
    ) -> float:
        """
        Return target quantity (shares) for the signal.
        Positive = long, 0 = no trade / close.
        """
        if self.halted:
            logger.warning(f"Risk halted – ignoring {signal.symbol}")
            return 0.0

        if signal.action == SignalAction.HOLD:
            return current_qty

        price = signal.price
        if price <= 0:
            return 0.0

        # Close / sell existing
        if signal.action in (SignalAction.SELL, SignalAction.CLOSE):
            return 0.0  # full close for now

        # BUY
        if signal.action == SignalAction.BUY:
            # Max notional for this position
            max_notional = equity * self.cfg.max_position_pct
            # Respect remaining exposure budget
            remaining_exposure = max(0.0, equity * self.cfg.max_total_exposure - current_exposure)
            # Respect cash reserve
            usable_cash = max(0.0, cash - equity * self.cfg.min_cash_reserve)

            notional = min(max_notional, remaining_exposure, usable_cash)
            # Scale by confidence
            notional *= signal.confidence

            qty = notional / price
            # Round down to whole shares for simplicity (US equities)
            qty = float(int(qty))

            if qty < 1:
                logger.debug(f"{signal.symbol}: sized to 0 shares (notional too small)")
                return 0.0

            logger.info(
                f"Size {signal.symbol}: {qty:.0f} shares @ {price:.2f} "
                f"(conf={signal.confidence:.2f}, notional=${notional:.0f})"
            )
            return qty

        return current_qty

    def check_stops(
        self,
        symbol: str,
        entry_price: float,
        current_price: float,
        quantity: float,
        high_water: Optional[float] = None,
    ) -> Optional[str]:
        """Return 'stop' or 'take_profit' or 'trailing' if exit triggered, else None."""
        if quantity == 0:
            return None

        pnl_pct = (current_price - entry_price) / entry_price

        if pnl_pct <= -self.cfg.stop_loss_pct:
            return "stop_loss"
        if pnl_pct >= self.cfg.take_profit_pct:
            return "take_profit"

        if high_water is not None and self.cfg.trailing_stop_pct > 0:
            trail_level = high_water * (1 - self.cfg.trailing_stop_pct)
            if current_price <= trail_level:
                return "trailing_stop"

        return None
