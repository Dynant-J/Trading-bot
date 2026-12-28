"""Market data provider – currently yfinance (free, no key required)."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import pandas as pd
import yfinance as yf
from loguru import logger


class MarketDataProvider:
    """Fetch and cache OHLCV data."""

    def __init__(
        self,
        cache_dir: str | Path = "data/cache",
        interval: str = "1d",
        lookback_days: int = 365,
    ):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.interval = interval
        self.lookback_days = lookback_days

    def _cache_path(self, symbol: str) -> Path:
        return self.cache_dir / f"{symbol}_{self.interval}.csv"

    def get_history(
        self,
        symbol: str,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
        force_refresh: bool = False,
    ) -> pd.DataFrame:
        """Return OHLCV DataFrame for a symbol."""
        cache_file = self._cache_path(symbol)

        if not force_refresh and cache_file.exists():
            try:
                df = pd.read_csv(cache_file, index_col=0, parse_dates=True)
                mtime = datetime.fromtimestamp(cache_file.stat().st_mtime)
                if datetime.now() - mtime < timedelta(hours=12) and not df.empty:
                    logger.debug(f"Cache hit for {symbol}")
                    return df
            except Exception as e:
                logger.debug(f"Cache read failed for {symbol}: {e}")

        if start is None:
            start = datetime.now() - timedelta(days=self.lookback_days)
        if end is None:
            end = datetime.now()

        logger.info(f"Fetching {symbol} from yfinance ({start.date()} → {end.date()})")
        ticker = yf.Ticker(symbol)
        df = ticker.history(start=start, end=end, interval=self.interval, auto_adjust=True)

        if df.empty:
            logger.warning(f"No data returned for {symbol}")
            return df

        # Normalize columns
        df = df.rename(columns={
            "Open": "open",
            "High": "high",
            "Low": "low",
            "Close": "close",
            "Volume": "volume",
        })
        df = df[["open", "high", "low", "close", "volume"]].copy()
        df.index.name = "datetime"
        df = df.dropna()

        try:
            df.to_csv(cache_file)
        except Exception as e:
            logger.warning(f"Could not write cache for {symbol}: {e}")
        return df

    def get_latest_price(self, symbol: str) -> float:
        """Fast latest close price."""
        df = self.get_history(symbol)
        if df.empty:
            raise ValueError(f"No price data for {symbol}")
        return float(df["close"].iloc[-1])

    def get_multiple(self, symbols: list[str], force_refresh: bool = False) -> dict[str, pd.DataFrame]:
        """Fetch several symbols sequentially (rate-limit friendly)."""
        result = {}
        for sym in symbols:
            try:
                result[sym] = self.get_history(sym, force_refresh=force_refresh)
            except Exception as e:
                logger.error(f"Failed to fetch {sym}: {e}")
        return result

    def is_market_open(self) -> bool:
        """Rough US equity market hours check (Mon-Fri 09:30-16:00 ET)."""
        try:
            import pytz
            et = pytz.timezone("America/New_York")
            now = datetime.now(et)
        except ImportError:
            # Fallback without pytz
            now = datetime.utcnow() - timedelta(hours=5)  # approximate ET

        if now.weekday() >= 5:  # weekend
            return False
        market_open = now.replace(hour=9, minute=30, second=0, microsecond=0)
        market_close = now.replace(hour=16, minute=0, second=0, microsecond=0)
        return market_open <= now <= market_close
