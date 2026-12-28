"""Basic unit tests for strategy and portfolio."""

import pandas as pd
import numpy as np
from datetime import datetime

from src.strategy.dual_ma_rsi import DualMARSIStrategy
from src.strategy.base import SignalAction, Signal
from src.portfolio.portfolio import Portfolio
from src.risk.manager import RiskManager, RiskConfig


def _make_ohlcv(n: int = 100, trend: float = 0.001, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.date_range(end=datetime.now(), periods=n, freq="B")
    close = 100 * np.cumprod(1 + trend + rng.normal(0, 0.01, n))
    high = close * (1 + rng.uniform(0, 0.01, n))
    low = close * (1 - rng.uniform(0, 0.01, n))
    open_ = close * (1 + rng.normal(0, 0.002, n))
    volume = rng.integers(1_000_000, 5_000_000, n)
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume},
        index=dates,
    )


def test_strategy_generates_signals():
    strat = DualMARSIStrategy(fast_ma=5, slow_ma=20, rsi_period=7, min_confidence=0.4)
    data = {"TEST": _make_ohlcv(80, trend=0.002)}
    signals = strat.generate_signals(data)
    assert len(signals) == 1
    assert signals[0].symbol == "TEST"
    assert signals[0].action in (SignalAction.BUY, SignalAction.SELL, SignalAction.HOLD)


def test_portfolio_buy_sell(tmp_path):
    port = Portfolio(initial_capital=10_000, save_dir=tmp_path)
    trade = port.execute_order("AAPL", "BUY", 10, 150.0, reason="test")
    assert trade is not None
    assert "AAPL" in port.positions
    assert port.cash < 10_000

    trade2 = port.close_position("AAPL", 160.0, reason="test exit")
    assert trade2 is not None
    assert "AAPL" not in port.positions
    assert trade2.realized_pnl > 0


def test_risk_sizing():
    risk = RiskManager(RiskConfig(max_position_pct=0.1, min_cash_reserve=0.1))
    sig = Signal(symbol="SPY", action=SignalAction.BUY, confidence=0.8, price=400.0)
    qty = risk.size_position(sig, equity=100_000, cash=100_000, current_exposure=0)
    assert qty > 0
    assert qty * 400 <= 100_000 * 0.1 * 0.8 + 1  # roughly max 10% * conf


def test_risk_halt():
    risk = RiskManager(RiskConfig(max_daily_loss_pct=0.02))
    risk.daily_start_equity = 100_000
    risk.update_equity(97_000)  # -3%
    assert risk.halted is True
