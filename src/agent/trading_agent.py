"""Autonomous trading agent – the main orchestrator."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from loguru import logger
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from src.data.market_data import MarketDataProvider
from src.strategy.dual_ma_rsi import DualMARSIStrategy
from src.strategy.base import SignalAction
from src.risk.manager import RiskManager
from src.portfolio.portfolio import Portfolio
from src.execution.paper_broker import PaperBroker
from src.utils.config import load_config, ensure_dirs


console = Console()


class TradingAgent:
    """
    Autonomous paper-trading agent.

    Cycle:
      1. Fetch / refresh market data
      2. Generate signals from strategy
      3. Apply risk filters & size positions
      4. Execute via paper broker
      5. Check stops
      6. Record equity & persist state
      7. Report
    """

    def __init__(self, config_path: Optional[str] = None):
        self.cfg = load_config(config_path)
        ensure_dirs(self.cfg)

        # Components
        data_cfg = self.cfg.get("data", {})
        self.data = MarketDataProvider(
            cache_dir=data_cfg.get("cache_dir", "data/cache"),
            interval=data_cfg.get("interval", "1d"),
            lookback_days=data_cfg.get("lookback_days", 365),
        )

        strat_cfg = self.cfg.get("strategy", {})
        self.strategy = DualMARSIStrategy(
            fast_ma=strat_cfg.get("fast_ma", 20),
            slow_ma=strat_cfg.get("slow_ma", 50),
            rsi_period=strat_cfg.get("rsi_period", 14),
            rsi_oversold=strat_cfg.get("rsi_oversold", 30),
            rsi_overbought=strat_cfg.get("rsi_overbought", 70),
            min_confidence=strat_cfg.get("min_confidence", 0.55),
        )

        self.portfolio = Portfolio(
            initial_capital=self.cfg.get("initial_capital", 100_000.0),
            save_dir="data/portfolio",
        )

        self.risk = RiskManager(self.cfg.get("risk", {}))
        # Seed peak equity
        self.risk.peak_equity = self.portfolio.equity()
        self.risk.daily_start_equity = self.portfolio.equity()

        exec_cfg = self.cfg.get("execution", {})
        self.broker = PaperBroker(
            portfolio=self.portfolio,
            risk_manager=self.risk,
            slippage_bps=exec_cfg.get("slippage_bps", 5.0),
            commission=exec_cfg.get("commission_per_trade", 0.0),
        )

        self.symbols = self.cfg.get("symbols", ["SPY", "QQQ", "AAPL"])
        self.mode = self.cfg.get("mode", "paper")
        if self.mode != "paper":
            raise RuntimeError(
                "Live trading is disabled. Set mode: paper or obtain explicit permission."
            )

        logger.info(
            f"TradingAgent ready | mode={self.mode} | capital={self.portfolio.initial_capital:,.0f} "
            f"| symbols={len(self.symbols)} | strategy={self.strategy.name}"
        )

    # ------------------------------------------------------------------
    def run_once(self, force_refresh: bool = False) -> dict:
        """Execute one full decision cycle. Returns summary dict."""
        logger.info("=" * 60)
        logger.info(f"Cycle start @ {datetime.utcnow().isoformat()}Z")

        # 1. Market data
        market_data = self.data.get_multiple(self.symbols, force_refresh=force_refresh)
        prices = {
            sym: float(df["close"].iloc[-1])
            for sym, df in market_data.items()
            if not df.empty
        }
        self.portfolio.update_prices(prices)

        # 2. Stops first
        stop_trades = self.broker.check_and_apply_stops(prices)

        # 3. Signals
        current_positions = {
            s: p.quantity for s, p in self.portfolio.positions.items()
        }
        signals = self.strategy.generate_signals(market_data, current_positions)

        actionable = [s for s in signals if s.action != SignalAction.HOLD]
        logger.info(f"Signals: {len(actionable)} actionable / {len(signals)} total")

        # 4. Execute
        trades = self.broker.process_signals(signals)

        # 5. Record
        self.portfolio.record_equity()
        self.portfolio.save_state()

        # 6. Summary
        summary = self.portfolio.summary()
        summary["cycle_trades"] = len(trades) + len(stop_trades)
        summary["actionable_signals"] = len(actionable)
        summary["halted"] = self.risk.halted

        self._print_status(summary, signals, trades + stop_trades)
        return summary

    def _print_status(self, summary: dict, signals, trades) -> None:
        console.print()
        console.print(Panel.fit(
            f"[bold cyan]Autonomous AI Trading Lab[/]  |  Paper Mode\n"
            f"Equity: [green]${summary['equity']:,.2f}[/]  "
            f"({summary['return_pct']:+.2f}%)  |  "
            f"Cash: ${summary['cash']:,.2f}  |  "
            f"Positions: {summary['open_positions']}",
            title="Portfolio",
        ))

        if summary["positions"]:
            table = Table(title="Open Positions")
            table.add_column("Symbol")
            table.add_column("Qty", justify="right")
            table.add_column("Entry", justify="right")
            table.add_column("Price", justify="right")
            table.add_column("uPnL", justify="right")
            table.add_column("uPnL%", justify="right")
            for sym, p in summary["positions"].items():
                color = "green" if p["uPnL"] >= 0 else "red"
                table.add_row(
                    sym,
                    f"{p['qty']:.0f}",
                    f"${p['entry']:.2f}",
                    f"${p['price']:.2f}",
                    f"[{color}]${p['uPnL']:+.2f}[/{color}]",
                    f"[{color}]{p['uPnL%']:+.1f}%[/{color}]",
                )
            console.print(table)

        if trades:
            console.print("\n[bold]Trades this cycle:[/]")
            for t in trades:
                side_color = "green" if t.side == "BUY" else "red"
                console.print(
                    f"  [{side_color}]{t.side}[/{side_color}] {t.quantity:.0f} {t.symbol} "
                    f"@ ${t.price:.2f}  ({t.reason})"
                )

        # Signal overview (only non-HOLD)
        actionable = [s for s in signals if s.action != SignalAction.HOLD]
        if actionable:
            console.print("\n[bold]Actionable signals:[/]")
            for s in actionable:
                console.print(
                    f"  {s.action.value:4} {s.symbol:6} conf={s.confidence:.2f}  {s.reason}"
                )

        if self.risk.halted:
            console.print(f"\n[bold red]RISK HALT: {self.risk.halt_reason}[/]")

        console.print()
