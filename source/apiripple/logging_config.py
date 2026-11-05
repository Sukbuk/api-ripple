from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

_CONFIGURED = False


def configure_logging(data_dir: Path, *, level: int = logging.INFO) -> None:
    """File + console logging (PLAT-9). Safe to call multiple times."""
    global _CONFIGURED
    if _CONFIGURED:
        return
    log_dir = data_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "apiripple.log"

    root = logging.getLogger()
    root.setLevel(level)

    fmt = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(fmt)
    root.addHandler(file_handler)

    stderr_enabled = os.environ.get("APIRIPPLE_LOG_STDERR") == "1"
    if stderr_enabled or (sys.stderr is not None and sys.stderr.isatty()):
        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(fmt)
        root.addHandler(console)

    from apiripple.logging_buffer import install_ring_buffer_handler

    install_ring_buffer_handler(root)

    logging.getLogger("apiripple").setLevel(level)
    _CONFIGURED = True
