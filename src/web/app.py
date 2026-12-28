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
_last_cycle = None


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
    """Mobile dashboard with run cycle, reset and trade history."""
    return HTMLResponse("""<!DOCTYPE html>
<html lang="nl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<title>Trading Lab · Paper</title>
<style>
body{font-family:-apple-system,system-ui,sans-serif;background:#0f172a;color:#f1f5f9;margin:0;padding:16px 16px 160px;}
.card{background:#1e293b;border-radius:16px;padding:18px;margin-bottom:12px;}
.big{font-size:2rem;font-weight:700;text-align:center;}
.sub{text-align:center;color:#94a3b8;font-size:0.85rem;margin-top:4px;}
.row{display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid #334155;font-size:0.88rem;}
.row:last-child{border:none;}
.pos{color:#22c55e;} .neg{color:#ef4444;}
.btn{position:fixed;bottom:16px;left:16px;right:16px;display:flex;gap:8px;flex-wrap:wrap;}
.btn button{flex:1;min-width:90px;border:none;border-radius:12px;padding:14px;font-size:0.95rem;font-weight:600;color:#fff;}
.b1{background:#3b82f6;} .b2{background:#10b981;} .b3{background:#ef4444;}
.toast{position:fixed;top:200px;left:50%;transform:translateX(-50%);background:#1e293b;padding:10px 16px;border-radius:10px;opacity:0;transition:opacity .2s;pointer-events:none;font-size:0.85rem;z-index:10;max-width:90%;text-align:center;}
.toast.show{opacity:1;}
.small{font-size:0.75rem;color:#94a3b8;}
</style>
</head>
<body>
<h2 style="margin:0 0 12px;">Trading Lab <span style="background:#166534;color:#bbf7d0;padding:2px 8px;border-radius:8px;font-size:0.7rem;">PAPER</span></h2>

<div class="card">
  <div class="big" id="eq">$100,000.00</div>
  <div class="sub" id="st">Klaar voor paper trading</div>
  <div class="sub small" id="last">Laatste cycle: nooit</div>
</div>

<div class="card" id="positions"><div class="sub">Geen open posities</div></div>
<div class="card" id="trades"><div class="sub">Nog geen trades</div></div>
<div class="card" id="info"><div class="sub small">Conservatieve Dual MA + RSI · max 10% per positie · alleen paper</div></div>

<div class="btn">
  <button class="b1" onclick="loadStatus()">Status</button>
  <button class="b2" onclick="runCycle()">Run cycle</button>
  <button class="b3" onclick="resetPortfolio()">Reset</button>
</div>
<div class="toast" id="toast"></div>

<script>
function toast(m){const t=document.getElementById('toast');t.textContent=m;t.classList.add('show');setTimeout(()=>t.classList.remove('show'),2800);}
async function loadStatus(){
  try{
    const r=await fetch(window.location.origin+'/api/status');
    const d=await r.json();
    document.getElementById('eq').textContent='$'+Number(d.equity||100000).toLocaleString('en-US',{minimumFractionDigits:2});
    document.getElementById('st').textContent='Return: '+(d.return_pct||0).toFixed(2)+'% · Posities: '+(d.open_positions||0)+' · Trades: '+(d.total_trades||0);
    if(d.last_cycle) document.getElementById('last').textContent='Laatste cycle: '+d.last_cycle;
    loadPositions(); loadTrades();
  }catch(e){toast('Status fout');}
}
async function loadPositions(){
  try{
    const r=await fetch(window.location.origin+'/api/status');
    const d=await r.json();
    const el=document.getElementById('positions');
    if(!d.positions || Object.keys(d.positions).length===0){el.innerHTML='<div class="sub">Geen open posities</div>';return;}
    let h='';
    for(const [sym,p] of Object.entries(d.positions)){
      const cls=p.uPnL_pct>=0?'pos':'neg';
      h+=`<div class="row"><div><b>${sym}</b><br><small>${p.qty} @ $${Number(p.entry).toFixed(2)}</small></div><div class="${cls}" style="text-align:right">${p.uPnL_pct>=0?'+':''}${p.uPnL_pct.toFixed(1)}%<br><small>$${p.uPnL>=0?'+':''}${Math.round(p.uPnL)}</small></div></div>`;
    }
    el.innerHTML=h;
  }catch(e){}
}
async function loadTrades(){
  try{
    const r=await fetch(window.location.origin+'/api/trades?limit=8');
    const trades=await r.json();
    const el=document.getElementById('trades');
    if(!trades.length){el.innerHTML='<div class="sub">Nog geen trades</div>';return;}
    el.innerHTML=trades.map(t=>{
      const cls=t.side==='BUY'?'pos':'neg';
      const time=t.timestamp?t.timestamp.slice(0,16).replace('T',' '):'';
      const pnl=t.realized_pnl?`<br><small class="${t.realized_pnl>=0?'pos':'neg'}">${t.realized_pnl>=0?'+':''}${t.realized_pnl.toFixed(0)}</small>`:'';
      return `<div class="row"><div><span class="${cls}">${t.side}</span> ${t.quantity} ${t.symbol}<br><small>${time}</small></div><div style="text-align:right">$${Number(t.price).toFixed(2)}${pnl}</div></div>`;
    }).join('');
  }catch(e){}
}
async function runCycle(){
  toast('Cycle gestart… even geduld');
  try{
    const r=await fetch(window.location.origin+'/api/run-cycle',{method:'POST'});
    const d=await r.json();
    toast(d.message||'Cycle gestart');
    setTimeout(loadStatus,5000);
    setTimeout(loadStatus,15000);
    setTimeout(loadStatus,25000);
  }catch(e){toast('Cycle fout');}
}
async function resetPortfolio(){
  if(!confirm('Echt resetten naar $100.000 paper? Alle trades verdwijnen.')) return;
  toast('Resetten…');
  try{
    const r=await fetch(window.location.origin+'/api/reset',{method:'POST'});
    const d=await r.json();
    toast(d.message||'Reset');
    setTimeout(loadStatus,1500);
  }catch(e){toast('Reset fout');}
}
loadStatus();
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
            "positions": s.get("positions", {}),
            "halted": bool(getattr(agent.risk, "halted", False)),
            "mode": "paper",
            "last_cycle": _last_cycle,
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
            global _last_cycle
            from datetime import datetime
            _last_cycle = datetime.utcnow().strftime('%Y-%m-%d %H:%M')
        except Exception as e:
            logger.error(f"Cycle failed: {e}")
        finally:
            _running_cycle = False

    background_tasks.add_task(_run)
    return {"ok": True, "message": "Cycle gestart – wacht op resultaat"}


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
