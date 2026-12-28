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
    """Static mobile dashboard that never crashes."""
    return HTMLResponse("""<!DOCTYPE html>
<html lang="nl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<title>Trading Lab · Paper</title>
<style>
body{font-family:-apple-system,system-ui,sans-serif;background:#0f172a;color:#f1f5f9;margin:0;padding:20px 16px 100px;}
.card{background:#1e293b;border-radius:16px;padding:24px;text-align:center;margin-bottom:16px;}
.big{font-size:2.2rem;font-weight:700;}
.btn{position:fixed;bottom:20px;left:16px;right:16px;background:#3b82f6;color:#fff;border:none;border-radius:12px;padding:16px;font-size:1.05rem;font-weight:600;}
.status{color:#94a3b8;font-size:0.9rem;margin-top:8px;}
</style>
</head>
<body>
<h2>Trading Lab <span style="background:#166534;color:#bbf7d0;padding:2px 8px;border-radius:8px;font-size:0.7rem;">PAPER</span></h2>
<div class="card">
  <div style="color:#94a3b8;font-size:0.85rem;">Portfolio waarde</div>
  <div class="big" id="eq">$100,000.00</div>
  <div class="status" id="st">Klaar voor paper trading</div>
</div>
<p style="text-align:center;color:#94a3b8;">De bot draait in de cloud.<br>Geen echt geld wordt gebruikt.</p>
<button class="btn" onclick="loadStatus()">Status laden</button>
<script>
async function loadStatus(){
  const btn=document.querySelector('.btn');
  btn.textContent='Laden…'; document.getElementById('st').textContent='Ophalen…';
  try{
    const r=await fetch(window.location.origin + '/api/status');
    const d=await r.json();
    if(!d.ok && d.error){ document.getElementById('st').textContent='Fout: '+d.error; return; }
    document.getElementById('eq').textContent='$'+Number(d.equity||100000).toLocaleString('en-US',{minimumFractionDigits:2});
    document.getElementById('st').textContent='Return: '+(d.return_pct||0).toFixed(2)+'% · Posities: '+(d.open_positions||0);
  }catch(e){
    document.getElementById('st').textContent='Status niet beschikbaar ('+(e.message||'fout')+')';
  }
  btn.textContent='Status laden';
}
</script>
</body>
</html>""")


@app.get("/api/status")
async def api_status():
    """JSON status – never crashes the endpoint."""
    try:
        agent = get_agent()
        s = agent.portfolio.summary()
        return {
            "equity": float(s.get("equity", 100000)),
            "cash": float(s.get("cash", 100000)),
            "return_pct": float(s.get("return_pct", 0)),
            "open_positions": int(s.get("open_positions", 0)),
            "total_trades": int(s.get("total_trades", 0)),
            "halted": bool(getattr(agent.risk, "halted", False)),
            "mode": "paper",
            "ok": True,
        }
    except Exception as e:
        logger.error(f"Status endpoint error: {e}")
        return {
            "equity": 100000.0,
            "cash": 100000.0,
            "return_pct": 0.0,
            "open_positions": 0,
            "total_trades": 0,
            "halted": False,
            "mode": "paper",
            "ok": False,
            "error": str(e)[:200],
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
