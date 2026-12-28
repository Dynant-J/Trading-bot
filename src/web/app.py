"""
Mobile-friendly web dashboard for the Autonomous AI Trading Lab.
Designed for iPhone Safari and other mobile browsers.
Paper trading only.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request, BackgroundTasks
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from loguru import logger

# Project root on path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.utils.logger import setup_logger
from src.utils.config import load_config
from src.agent.trading_agent import TradingAgent

setup_logger(log_dir=ROOT / "logs", level="INFO")

app = FastAPI(
    title="Autonomous AI Trading Lab",
    description="Paper trading dashboard – mobile friendly",
    version="0.2.0",
)

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# Singleton agent (lazy init)
_agent: Optional[TradingAgent] = None
_running_cycle = False


def get_agent() -> TradingAgent:
    global _agent
    if _agent is None:
        try:
            # Ensure dirs exist before agent init
            for d in ["data/cache", "data/portfolio", "data/equity", "data/trades", "logs"]:
                Path(d).mkdir(parents=True, exist_ok=True)
            _agent = TradingAgent()
        except Exception as e:
            logger.error(f"Failed to initialize TradingAgent: {e}")
            raise
    return _agent


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Main mobile dashboard."""
    try:
        agent = get_agent()
        s = agent.portfolio.summary()
        positions = []
        for sym, p in s.get("positions", {}).items():
            pnl_pct = p.get("uPnL_pct", 0)
            positions.append({
                "symbol": sym,
                "qty": int(p.get("qty", 0)),
                "entry": round(p.get("entry", 0), 2),
                "pnl": round(p.get("uPnL", 0), 0),
                "pnl_pct": f"{pnl_pct:+.1f}",
                "cls": "pos" if pnl_pct >= 0 else "neg",
            })
        return templates.TemplateResponse(
            "dashboard.html",
            {
                "request": request,
                "equity_fmt": f"${s.get('equity', 0):,.2f}",
                "return_fmt": f"{s.get('return_pct', 0):+.2f}%",
                "return_class": "pos" if s.get("return_pct", 0) >= 0 else "neg",
                "cash_fmt": f"${s.get('cash', 0):,.0f}",
                "open_positions": s.get("open_positions", 0),
                "positions": positions,
            },
        )
    except Exception as e:
        logger.error(f"Dashboard error: {e}")
        return HTMLResponse(
            f"<h1>Trading Lab</h1><p>Error: {str(e)[:300]}</p><p><a href='/'>Retry</a></p>",
            status_code=500,
        )


@app.get("/api/status")
async def api_status():
    """JSON status for AJAX refresh."""
    agent = get_agent()
    summary = agent.portfolio.summary()
    return {
        "equity": summary["equity"],
        "cash": summary["cash"],
        "return_pct": summary["return_pct"],
        "open_positions": summary["open_positions"],
        "positions": summary["positions"],
        "total_trades": summary["total_trades"],
        "halted": agent.risk.halted,
        "halt_reason": agent.risk.halt_reason,
        "mode": agent.mode,
    }


@app.post("/api/run-cycle")
async def api_run_cycle(background_tasks: BackgroundTasks):
    """Trigger one decision cycle (runs in background)."""
    global _running_cycle
    if _running_cycle:
        return JSONResponse(
            {"ok": False, "message": "Cycle already running"}, status_code=409
        )

    def _run():
        global _running_cycle
        _running_cycle = True
        try:
            agent = get_agent()
            agent.run_once(force_refresh=False)
        except Exception as e:
            logger.error(f"Cycle failed: {e}")
        finally:
            _running_cycle = False

    background_tasks.add_task(_run)
    return {"ok": True, "message": "Cycle started"}


@app.get("/api/trades")
async def api_trades(limit: int = 20):
    """Recent trades."""
    agent = get_agent()
    trades = agent.portfolio.trades[-limit:][::-1]
    return [
        {
            "timestamp": t.timestamp,
            "symbol": t.symbol,
            "side": t.side,
            "quantity": t.quantity,
            "price": round(t.price, 2),
            "realized_pnl": round(t.realized_pnl, 2),
            "reason": t.reason,
        }
        for t in trades
    ]


@app.post("/api/reset")
async def api_reset():
    """Reset paper portfolio (confirmation should be done in UI)."""
    global _agent
    from src.portfolio.portfolio import Portfolio

    agent = get_agent()
    state_file = Path("data/portfolio/state.json")
    if state_file.exists():
        state_file.unlink()
    agent.portfolio = Portfolio(
        initial_capital=agent.cfg.get("initial_capital", 100_000.0),
        save_dir="data/portfolio",
    )
    agent.portfolio.save_state()
    agent.risk.peak_equity = agent.portfolio.equity()
    agent.risk.daily_start_equity = agent.portfolio.equity()
    agent.risk.reset_halt()
    return {"ok": True, "message": "Portfolio reset to initial capital"}


@app.get("/health")
async def health():
    return {"status": "ok", "mode": "paper"}


@app.on_event("startup")
async def startup():
    """Ensure data directories exist (important on cloud free tiers)."""
    for d in ["data/cache", "data/portfolio", "data/equity", "data/trades", "logs"]:
        Path(d).mkdir(parents=True, exist_ok=True)
    logger.info("Web dashboard started (paper mode)")
