"""Paper portfolio tracker – positions, cash, equity, P&L."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Optional

from loguru import logger


@dataclass
class Position:
    symbol: str
    quantity: float
    avg_entry: float
    current_price: float = 0.0
    high_water: float = 0.0  # for trailing stop
    opened_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    @property
    def market_value(self) -> float:
        return self.quantity * self.current_price

    @property
    def unrealized_pnl(self) -> float:
        return (self.current_price - self.avg_entry) * self.quantity

    @property
    def unrealized_pnl_pct(self) -> float:
        if self.avg_entry == 0:
            return 0.0
        return (self.current_price - self.avg_entry) / self.avg_entry


@dataclass
class Trade:
    timestamp: str
    symbol: str
    side: str  # BUY / SELL
    quantity: float
    price: float
    commission: float
    reason: str
    realized_pnl: float = 0.0


class Portfolio:
    def __init__(
        self,
        initial_capital: float = 100_000.0,
        save_dir: str | Path = "data/portfolio",
    ):
        self.initial_capital = initial_capital
        self.cash = initial_capital
        self.positions: dict[str, Position] = {}
        self.trades: list[Trade] = []
        self.equity_curve: list[dict] = []
        self.save_dir = Path(save_dir)
        self.save_dir.mkdir(parents=True, exist_ok=True)
        self._load_state()

    # ------------------------------------------------------------------
    # Core operations
    # ------------------------------------------------------------------
    def update_prices(self, prices: dict[str, float]) -> None:
        for sym, pos in self.positions.items():
            if sym in prices:
                pos.current_price = prices[sym]
                pos.high_water = max(pos.high_water, prices[sym])

    def equity(self) -> float:
        mv = sum(p.market_value for p in self.positions.values())
        return self.cash + mv

    def exposure(self) -> float:
        return sum(p.market_value for p in self.positions.values())

    def execute_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        price: float,
        commission: float = 0.0,
        reason: str = "",
        slippage_bps: float = 5.0,
    ) -> Optional[Trade]:
        """Simulate fill with slippage."""
        if quantity <= 0:
            return None

        # Apply slippage
        slip = price * (slippage_bps / 10_000)
        fill_price = price + slip if side == "BUY" else price - slip

        cost = fill_price * quantity + commission

        if side == "BUY":
            if cost > self.cash:
                logger.warning(f"Insufficient cash for {symbol}: need {cost:.2f}, have {self.cash:.2f}")
                # Partial fill
                quantity = max(0, int((self.cash - commission) / fill_price))
                if quantity < 1:
                    return None
                cost = fill_price * quantity + commission

            self.cash -= cost
            if symbol in self.positions:
                pos = self.positions[symbol]
                total_qty = pos.quantity + quantity
                pos.avg_entry = (pos.avg_entry * pos.quantity + fill_price * quantity) / total_qty
                pos.quantity = total_qty
                pos.current_price = fill_price
                pos.high_water = max(pos.high_water, fill_price)
            else:
                self.positions[symbol] = Position(
                    symbol=symbol,
                    quantity=quantity,
                    avg_entry=fill_price,
                    current_price=fill_price,
                    high_water=fill_price,
                )

            trade = Trade(
                timestamp=datetime.utcnow().isoformat(),
                symbol=symbol,
                side="BUY",
                quantity=quantity,
                price=fill_price,
                commission=commission,
                reason=reason,
            )
            self.trades.append(trade)
            logger.bind(TRADE=True).info(
                f"BUY {quantity:.0f} {symbol} @ {fill_price:.2f} | cash={self.cash:.2f} | {reason}"
            )
            return trade

        elif side == "SELL":
            if symbol not in self.positions or self.positions[symbol].quantity < quantity:
                logger.warning(f"Cannot sell {quantity} {symbol} – insufficient position")
                return None

            pos = self.positions[symbol]
            realized = (fill_price - pos.avg_entry) * quantity
            self.cash += fill_price * quantity - commission
            pos.quantity -= quantity

            if pos.quantity < 1e-8:
                del self.positions[symbol]

            trade = Trade(
                timestamp=datetime.utcnow().isoformat(),
                symbol=symbol,
                side="SELL",
                quantity=quantity,
                price=fill_price,
                commission=commission,
                reason=reason,
                realized_pnl=realized,
            )
            self.trades.append(trade)
            logger.bind(TRADE=True).info(
                f"SELL {quantity:.0f} {symbol} @ {fill_price:.2f} | PnL={realized:+.2f} | {reason}"
            )
            return trade

        return None

    def close_position(self, symbol: str, price: float, reason: str = "close") -> Optional[Trade]:
        if symbol not in self.positions:
            return None
        qty = self.positions[symbol].quantity
        return self.execute_order(symbol, "SELL", qty, price, reason=reason)

    # ------------------------------------------------------------------
    # Persistence & reporting
    # ------------------------------------------------------------------
    def record_equity(self) -> None:
        eq = self.equity()
        self.equity_curve.append({
            "timestamp": datetime.utcnow().isoformat(),
            "equity": eq,
            "cash": self.cash,
            "exposure": self.exposure(),
            "positions": len(self.positions),
        })

    def summary(self) -> dict:
        eq = self.equity()
        total_realized = sum(t.realized_pnl for t in self.trades)
        return {
            "equity": round(eq, 2),
            "cash": round(self.cash, 2),
            "exposure": round(self.exposure(), 2),
            "return_pct": round((eq / self.initial_capital - 1) * 100, 2),
            "realized_pnl": round(total_realized, 2),
            "open_positions": len(self.positions),
            "total_trades": len(self.trades),
            "positions": {
                s: {
                    "qty": p.quantity,
                    "entry": round(p.avg_entry, 2),
                    "price": round(p.current_price, 2),
                    "uPnL": round(p.unrealized_pnl, 2),
                    "uPnL_pct": round(p.unrealized_pnl_pct * 100, 2),
                }
                for s, p in self.positions.items()
            },
        }

    def save_state(self) -> None:
        state = {
            "cash": self.cash,
            "initial_capital": self.initial_capital,
            "positions": {s: asdict(p) for s, p in self.positions.items()},
            "trades": [asdict(t) for t in self.trades],
            "equity_curve": self.equity_curve[-500:],  # keep last 500
        }
        path = self.save_dir / "state.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
        logger.debug(f"Portfolio state saved → {path}")

    def _load_state(self) -> None:
        path = self.save_dir / "state.json"
        if not path.exists():
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                state = json.load(f)
            self.cash = state.get("cash", self.initial_capital)
            self.initial_capital = state.get("initial_capital", self.initial_capital)
            for s, pdata in state.get("positions", {}).items():
                self.positions[s] = Position(**pdata)
            for tdata in state.get("trades", []):
                self.trades.append(Trade(**tdata))
            self.equity_curve = state.get("equity_curve", [])
            logger.info(f"Loaded portfolio state: equity≈{self.equity():.2f}, positions={len(self.positions)}")
        except Exception as e:
            logger.warning(f"Could not load portfolio state: {e}")
