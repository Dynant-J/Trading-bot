"""Centralized logging setup using loguru."""

from __future__ import annotations

import sys
from pathlib import Path
from loguru import logger


def setup_logger(log_dir: str | Path = "logs", level: str = "INFO") -> None:
    """Configure loguru for both console and file output."""
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    logger.remove()

    # Console – rich-friendly
    logger.add(
        sys.stderr,
        level=level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
               "<level>{level: <8}</level> | "
               "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
               "<level>{message}</level>",
        colorize=True,
    )

    # Rotating file
    logger.add(
        log_path / "trading_lab_{time:YYYY-MM-DD}.log",
        level=level,
        rotation="1 day",
        retention="30 days",
        compression="zip",
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{function}:{line} - {message}",
    )

    # Trade-specific log
    logger.add(
        log_path / "trades_{time:YYYY-MM-DD}.log",
        level="INFO",
        filter=lambda record: "TRADE" in record["extra"],
        rotation="1 day",
        retention="90 days",
        format="{time:YYYY-MM-DD HH:mm:ss} | {message}",
    )


def get_logger(name: str = __name__):
    return logger.bind(name=name)
