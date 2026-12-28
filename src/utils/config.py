"""Configuration loader."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from loguru import logger


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    """Load YAML configuration. Falls back to default.yaml."""
    if path is None:
        # Look relative to project root
        candidates = [
            Path("config/default.yaml"),
            Path(__file__).resolve().parents[2] / "config" / "default.yaml",
            Path("/home/workdir/artifacts/autonomous_trading_lab/config/default.yaml"),
        ]
        for candidate in candidates:
            if candidate.exists():
                path = candidate
                break
        else:
            raise FileNotFoundError("No config file found")

    path = Path(path)
    with open(path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    logger.info(f"Loaded config from {path}")
    return cfg


def ensure_dirs(cfg: dict[str, Any]) -> None:
    """Create required directories from config."""
    dirs = [
        cfg.get("data", {}).get("cache_dir", "data/cache"),
        "logs",
        "data/portfolio",
        "data/trades",
        "data/equity",
    ]
    for d in dirs:
        Path(d).mkdir(parents=True, exist_ok=True)
