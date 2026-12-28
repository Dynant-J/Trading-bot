# Autonomous AI Trading Lab

**Paper-trading only.** Never uses real money unless you give explicit separate permission.

A modular, autonomous paper-trading agent written in Python.  
It fetches market data, generates signals from a dual moving-average + RSI strategy, applies strict risk controls, and executes simulated trades against a virtual portfolio.

## Current Status (v0.1.0)

| Component              | Status      | Notes                                      |
|------------------------|-------------|--------------------------------------------|
| Market data (yfinance) | ✅ Working  | Free, no API key, daily bars, CSV cache    |
| Dual MA + RSI strategy | ✅ Working  | Configurable, confidence scoring           |
| Risk manager           | ✅ Working  | Position sizing, stops, daily/DD circuit breakers |
| Paper portfolio        | ✅ Working  | Cash, positions, equity curve, persistence |
| Paper broker           | ✅ Working  | Slippage, commission, stop execution       |
| Autonomous loop        | ✅ Working  | Single cycle or continuous                 |
| Unit tests             | ✅ 4/4 pass | Strategy, portfolio, risk                  |
| Live trading           | 🔒 Disabled | Hard-blocked until explicit permission     |
| Multi-agent LLM        | ⏳ Planned  | Next major iteration                       |
| Backtester             | ⏳ Planned  | Walk-forward evaluation                    |
| Alpaca paper API       | ⏳ Planned  | Optional real paper account bridge         |

## Quick Start

```bash
cd autonomous_trading_lab

# Install dependencies (preferably in a venv)
pip install -r requirements.txt

# Run one decision cycle
python main.py

# Force fresh data
python main.py --force-refresh

# Continuous loop (every 60 min by default)
python main.py --loop

# Show current portfolio
python main.py --status

# Reset virtual portfolio to $100k
python main.py --reset
```

## Project Structure

```
autonomous_trading_lab/
├── config/default.yaml      # All tunable parameters
├── src/
│   ├── data/                # Market data provider
│   ├── strategy/            # Signal generation
│   ├── risk/                # Sizing, stops, circuit breakers
│   ├── portfolio/           # Paper account state
│   ├── execution/           # Paper broker
│   ├── agent/               # Orchestrator
│   └── utils/               # Config, logging
├── tests/
├── data/                    # Cache, portfolio state, equity
├── logs/
└── main.py
```

## Design Principles

1. **Paper-first, always.** Live mode is deliberately hard-disabled.
2. **Risk before return.** Circuit breakers, max position, cash reserve, stops.
3. **Transparent decisions.** Every signal and trade is logged with reason + confidence.
4. **Modular.** Swap strategy, data source or broker without rewriting the agent.
5. **Autonomous but observable.** Runs unattended, yet state and logs are always readable.

## Configuration

Edit `config/default.yaml`:

- Universe of symbols
- Strategy parameters (MA periods, RSI thresholds)
- Risk limits (max position %, daily loss, drawdown)
- Cycle interval

## Limitations (honest)

- Strategy is classic technical (no edge claimed). Current market conditions may produce few signals.
- Daily bars only → not suitable for intraday.
- No transaction-cost modelling beyond simple slippage.
- No portfolio optimization / correlation controls yet.
- yfinance can be rate-limited or temporarily unavailable.
- No LLM reasoning layer yet (planned).

## Next Steps (I will continue autonomously)

1. Simple walk-forward backtester for the current strategy.
2. Position correlation / sector exposure limits.
3. Optional Alpaca paper-trading bridge (still paper money).
4. Multi-agent debate layer (bull/bear/arbiter) using local or API LLM.
5. Daily equity report + basic performance metrics (Sharpe, max DD).

---

Built and maintained as a self-directed engineering project.  
All decisions, tests and improvements are performed without requiring micro-approvals for every technical choice.
