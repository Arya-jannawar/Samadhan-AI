"""Unified HackFusion demo API: citizen drafts, LangGraph workflows, and officer casework."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _ensure_lab_path() -> None:
    dev = Path(__file__).resolve().parents[2] / "apps" / "officer-portal" / "dev"
    dev_str = str(dev)
    if dev_str not in sys.path:
        sys.path.insert(0, dev_str)


def create_unified_demo_app():
    """Factory entry for uvicorn when SAMADHAN_DEMO_MODE=unified."""
    if os.environ.get("SAMADHAN_DEMO_MODE") != "unified":
        raise RuntimeError("Set SAMADHAN_DEMO_MODE=unified for the combined demo API")
    _ensure_lab_path()
    from officer_lab import create_officer_lab

    return create_officer_lab()