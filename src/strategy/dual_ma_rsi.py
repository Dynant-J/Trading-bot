"""Dual Moving Average + RSI strategy – first production strategy."""

from __future__ import annotations

import pandas as pd
from loguru import logger

from .base import Strategy, Signal, SignalAction


class DualMARSIStrategy(Strategy):
    """
    Classic dual moving-average crossover filtered by RSI.

    BUY when:
      - fast MA crosses above slow MA
      - RSI is not overbought (< overbought threshold)

    SELL / CLOSE when:
      - fast MA crosses below slow MA
      - or RSI is overbought
    """

    name = "dual_ma_rsi"

    def __init__(
        self,
        fast_ma: int = 20,
        slow_ma: int = 50,
        rsi_period: int = 14,
        rsi_oversold: float = 30.0,
        rsi_overbought: float = 70.0,
        min_confidence: float = 0.55,
    ):
        self.fast_ma = fast_ma
        self.slow_ma = slow_ma
        self.rsi_period = rsi_period
        self.rsi_oversold = rsi_oversold
        self.rsi_overbought = rsi_overbought
        self.min_confidence = min_confidence

    def required_lookback(self) -> int:
        return max(self.slow_ma, self.rsi_period) + 5

    def _compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        out["sma_fast"] = out["close"].rolling(self.fast_ma).mean()
        out["sma_slow"] = out["close"].rolling(self.slow_ma).mean()

        # RSI (Wilder)
        delta = out["close"].diff()
        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)
        avg_gain = gain.ewm(alpha=1 / self.rsi_period, min_periods=self.rsi_period).mean()
        avg_loss = loss.ewm(alpha=1 / self.rsi_period, min_periods=self.rsi_period).mean()
        rs = avg_gain / avg_loss.replace(0, 1e-10)
        out["rsi"] = 100 - (100 / (1 + rs))

        out["cross_up"] = (out["sma_fast"] > out["sma_slow"]) & (
            out["sma_fast"].shift(1) <= out["sma_slow"].shift(1)
        )
        out["cross_down"] = (out["sma_fast"] < out["sma_slow"]) & (
            out["sma_fast"].shift(1) >= out["sma_slow"].shift(1)
        )
        return out

    def generate_signals(
        self,
        data: dict[str, pd.DataFrame],
        current_positions: dict[str, float] | None = None,
    ) -> list[Signal]:
        current_positions = current_positions or {}
        signals: list[Signal] = []

        for symbol, df in data.items():
            if len(df) < self.required_lookback():
                logger.debug(f"{symbol}: insufficient data ({len(df)} bars)")
                continue

            ind = self._compute_indicators(df)
            last = ind.iloc[-1]

            def _s(x):
                if hasattr(x, "iloc"):
                    return float(x.iloc[0]) if pd.notna(x.iloc[0]) else 0.0
                return float(x) if pd.notna(x) else 0.0

            price = _s(last["close"])
            rsi = _s(last["rsi"]) or 50.0
            cross_up = bool(_s(last["cross_up"]))
            cross_down = bool(_s(last["cross_down"]))
            sma_fast = _s(last["sma_fast"])
            sma_slow = _s(last["sma_slow"])
            has_position = current_positions.get(symbol, 0.0) != 0.0

            action = SignalAction.HOLD
            confidence = 0.5
            reason = "no clear signal"

            # Strong bullish crossover
            if cross_up and rsi < self.rsi_overbought:
                action = SignalAction.BUY
                # Confidence based on RSI distance from overbought + MA separation
                ma_sep = abs(sma_fast - sma_slow) / price if price else 0
                conf = 0.55 + min(0.35, (self.rsi_overbought - rsi) / 100) + min(0.1, ma_sep * 50)
                confidence = min(0.95, conf)
                reason = f"bullish MA cross + RSI={rsi:.1f}"

            # Bearish crossover or overbought while long
            elif cross_down or (has_position and rsi > self.rsi_overbought):
                action = SignalAction.SELL if has_position else SignalAction.HOLD
                conf = 0.55 + min(0.35, (rsi - self.rsi_oversold) / 100)
                confidence = min(0.95, conf)
                reason = f"bearish MA cross or overbought RSI={rsi:.1f}"

            # Mean-reversion buy near oversold with uptrend
            elif (
                not has_position
                and rsi < self.rsi_oversold
                and sma_fast > sma_slow
            ):
                action = SignalAction.BUY
                confidence = 0.60 + (self.rsi_oversold - rsi) / 100
                reason = f"oversold bounce in uptrend RSI={rsi:.1f}"

            if action != SignalAction.HOLD and confidence >= self.min_confidence:
                signals.append(
                    Signal(
                        symbol=symbol,
                        action=action,
                        confidence=confidence,
                        price=price,
                        reason=reason,
                        metadata={
                            "rsi": rsi,
                            "sma_fast": sma_fast,
                            "sma_slow": sma_slow,
                        },
                    )
                )
            else:
                # Always emit a HOLD for transparency (optional, can filter later)
                signals.append(
                    Signal(
                        symbol=symbol,
                        action=SignalAction.HOLD,
                        confidence=0.5,
                        price=price,
                        reason=reason,
                        metadata={"rsi": rsi},
                    )
                )

        return signals
