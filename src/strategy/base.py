"""Base strategy interface and signal types."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

import pandas as pd


class SignalAction(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"
    CLOSE = "CLOSE"  # close existing position


@dataclass
class Signal:
    symbol: str
    action: SignalAction
    confidence: float  # 0.0 – 1.0
    price: float
    reason: str = ""
    metadata: dict = field(default_factory=dict)

    def __post_init__(self):
        self.confidence = max(0.0, min(1.0, self.confidence))


class Strategy(ABC):
    """Abstract trading strategy."""

    name: str = "base"

    @abstractmethod
    def generate_signals(
        self,
        data: dict[str, pd.DataFrame],
        current_positions: dict[str, float] | None = None,
    ) -> list[Signal]:
        """
        Produce trading signals from market data.

        Parameters
        ----------
        data : dict
            symbol → OHLCV DataFrame
        current_positions : dict
            symbol → quantity (positive long, negative short)

        Returns
        -------
        list of Signal
        """
        ...

    def required_lookback(self) -> int:
        """Minimum bars needed for the strategy."""
        return 60
