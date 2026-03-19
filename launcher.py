#!/usr/bin/env python3
"""
YDHN Legal AI Agent – Unified Launcher
=======================================
Single entry point for the unified agent system:
  - Legal AI pipeline (PDF analysis, Q&A, comparison, risk, etc.)
  - Storage monitoring (disk health, LaCie, cleanup)
  - Device monitoring (Tailscale, services, connectivity)
  - Streamlit web UI

Usage:
    python launcher.py                  # Start everything (UI + monitor)
    python launcher.py ui               # Start Streamlit UI only
    python launcher.py status           # Print system status and exit
    python launcher.py ingest           # Ingest all PDFs in pdfs/
    python launcher.py ingest file.pdf  # Ingest a single PDF
    python launcher.py ask "question"   # Ask a legal question
    python launcher.py monitor          # Run background monitors only
"""
from __future__ import annotations

import os
import sys
import json
import time
import signal
import logging
import argparse
import subprocess
import threading
from pathlib import Path
from datetime import datetime

# Ensure the project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import cfg

# === Logging ===
LOG_DIR = PROJECT_ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)
LOG_FILE = LOG_DIR / f"agent_{datetime.now().strftime('%Y%m%d')}.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("LegalAgent")

# === State ===
STATE_FILE = PROJECT_ROOT / "agent_state.json"
HEARTBEAT_INTERVAL = 300  # 5 minutes


def save_state(state: dict):
    """Save agent state to disk."""
    state["updated_at"] = datetime.now().isoformat()
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2, default=str)


def load_state() -> dict:
    """Load agent state from disk."""
    if STATE_FILE.exists():
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"status": "initialized", "created_at": datetime.now().isoformat()}


# ===============================================================
#  COMMAND: status
# ===============================================================
def cmd_status():
    """Print full system status."""
    from src.agent import get_system_status
    from src.storage_monitor import full_storage_check
    from src.device_monitor import device_report

    print("=" * 64)
    print("  YDHN Legal AI Agent – System Status")
    print("=" * 64)

    # Legal system
    print("\n--- Legal AI System ---")
    legal = get_system_status()
    print(f"  LLM Provider:    {legal['config']['llm_provider']}")
    print(f"  OpenAI Key:      {'✓' if legal['config']['openai_key_set'] else '✗'}")
    print(f"  Anthropic Key:   {'✓' if legal['config']['anthropic_key_set'] else '✗'}")
    print(f"  PDFs Available:  {legal['pdfs_available']}")
    print(f"  Analyses Done:   {legal['analyses_completed']}")
    print(f"  Vector Store:    {legal['vector_store']}")
    print(f"  Pipeline Steps:  {legal['pipeline_steps']}")
    print(f"  Ready:           {'✓' if legal['ready'] else '✗ (need PDFs + API key)'}")

    # Storage
    print("\n--- Storage ---")
    storage = full_storage_check()
    disk = storage["local_disk"]
    print(f"  Disk Free:       {disk['free_gb']} GB ({disk['status']})")
    print(f"  Disk Usage:      {disk['usage_percent']}%")
    lacie = storage["lacie"]
    if lacie["connected"]:
        print(f"  LaCie:           Connected ({lacie['free_gb']} GB free)")
    else:
        print("  LaCie:           Not connected")
    for rec in storage.get("recommendations", []):
        print(f"  ⚠ {rec}")

    # Device
    print("\n--- Connectivity ---")
    dev = device_report()
    print(f"  Tailscale:       {'✓ Online' if dev['tailscale']['running'] else '✗ Offline'}")
    if dev["tailscale"]["ip"]:
        print(f"  Tailscale IP:    {dev['tailscale']['ip']}")
    for key, info in dev["devices"].items():
        status = "✓" if info["reachable"] else "✗"
        print(f"  {info['name']:14s}  {status} ({info['ip']})")
    print(f"  Superman Sync:   {'✓ Running' if dev['superman']['running'] else '✗ Stopped'}")
    print(f"\n  Services:")
    for name, svc in dev["services"].items():
        status = "✓" if svc["alive"] else "✗"
        print(f"    {name:12s}  :{svc['port']}  {status}")
    print(f"\n  Overall Score:   {dev['score']}/100")

    print("\n" + "=" * 64)


# ===============================================================
#  COMMAND: ingest
# ===============================================================
def cmd_ingest(args):
    """Ingest PDFs."""
    from src.agent import ingest_pdf, ingest_all

    if args.file:
        pdf_path = Path(args.file)
        if not pdf_path.exists():
            print(f"File not found: {pdf_path}")
            sys.exit(1)
        record = ingest_pdf(pdf_path, skip_llm=args.skip_llm)
        if record:
            print(f"\n✓ Ingested: {record.file_name} ({record.char_count} chars, {len(record.citations)} citations)")
        else:
            print(f"\n✗ Failed to ingest: {pdf_path.name}")
    else:
        records = ingest_all(skip_llm=args.skip_llm)
        print(f"\n✓ Ingested {len(records)} documents")


# ===============================================================
#  COMMAND: ask
# ===============================================================
def cmd_ask(args):
    """Ask a legal question."""
    from src.agent import ask

    question = " ".join(args.question)
    if not question:
        print("Usage: launcher.py ask 'your question here'")
        sys.exit(1)

    result = ask(question)
    print(f"\nQuestion: {result.question}")
    print(f"\nAnswer:\n{result.answer}")
    if result.sources:
        print(f"\nSources ({len(result.sources)}):")
        for s in result.sources:
            print(f"  - {s['source']} (relevance: {s['score']:.2f})")


# ===============================================================
#  COMMAND: ui
# ===============================================================
def cmd_ui():
    """Start the Streamlit web UI."""
    app_path = PROJECT_ROOT / "app.py"
    port = cfg.STREAMLIT_PORT
    venv_streamlit = PROJECT_ROOT / ".venv" / "bin" / "streamlit"
    streamlit_cmd = str(venv_streamlit) if venv_streamlit.exists() else "streamlit"

    logger.info("Starting Streamlit UI on port %d", port)
    print(f"\n  Starting Legal AI Agent UI → http://localhost:{port}\n")

    os.execvp(streamlit_cmd, [
        streamlit_cmd, "run", str(app_path),
        "--server.port", str(port),
        "--server.headless", "true",
        "--browser.gatherUsageStats", "false",
    ])


# ===============================================================
#  COMMAND: monitor (background daemon)
# ===============================================================
def _monitor_loop(stop_event: threading.Event):
    """Background monitoring loop."""
    from src.storage_monitor import full_storage_check
    from src.device_monitor import device_report

    while not stop_event.is_set():
        try:
            storage = full_storage_check()
            devices = device_report()

            state = load_state()
            state["status"] = "running"
            state["last_heartbeat"] = datetime.now().isoformat()
            state["storage"] = storage
            state["devices"] = devices
            save_state(state)

            # Log warnings
            if storage["local_disk"]["status"] == "critical":
                logger.warning("CRITICAL: Disk space low — %.1f GB free", storage["local_disk"]["free_gb"])
            if not devices["tailscale"]["running"]:
                logger.warning("Tailscale VPN is offline")

        except Exception as e:
            logger.error("Monitor loop error: %s", e)

        stop_event.wait(HEARTBEAT_INTERVAL)


def cmd_monitor():
    """Run background monitors only."""
    stop_event = threading.Event()

    def signal_handler(sig, frame):
        logger.info("Stopping monitors...")
        stop_event.set()

    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)

    logger.info("Starting background monitors (heartbeat every %ds)", HEARTBEAT_INTERVAL)
    state = load_state()
    state["status"] = "running"
    state["mode"] = "monitor"
    state["pid"] = os.getpid()
    save_state(state)

    _monitor_loop(stop_event)

    state["status"] = "stopped"
    save_state(state)
    logger.info("Monitors stopped.")


# ===============================================================
#  COMMAND: run (full startup — UI + monitors)
# ===============================================================
def cmd_run():
    """Start everything: monitors in background thread, then Streamlit UI."""
    stop_event = threading.Event()

    def signal_handler(sig, frame):
        stop_event.set()
        sys.exit(0)

    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)

    # Start monitors in background thread
    monitor_thread = threading.Thread(target=_monitor_loop, args=(stop_event,), daemon=True)
    monitor_thread.start()
    logger.info("Background monitors started")

    state = load_state()
    state["status"] = "running"
    state["mode"] = "full"
    state["pid"] = os.getpid()
    save_state(state)

    # Launch Streamlit (blocks)
    cmd_ui()


# ===============================================================
#  CLI
# ===============================================================
def main():
    parser = argparse.ArgumentParser(
        description="YDHN Legal AI Agent – Unified Launcher",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", help="Command to run")

    # status
    sub.add_parser("status", help="Show full system status")

    # ingest
    p_ingest = sub.add_parser("ingest", help="Ingest PDF documents")
    p_ingest.add_argument("file", nargs="?", help="Single PDF to ingest (omit for all)")
    p_ingest.add_argument("--skip-llm", action="store_true", help="Skip LLM analysis")

    # ask
    p_ask = sub.add_parser("ask", help="Ask a legal question")
    p_ask.add_argument("question", nargs="+", help="Your question")

    # ui
    sub.add_parser("ui", help="Start Streamlit web UI")

    # monitor
    sub.add_parser("monitor", help="Run background monitors only")

    # run (default)
    sub.add_parser("run", help="Start UI + background monitors")

    args = parser.parse_args()

    if args.command == "status":
        cmd_status()
    elif args.command == "ingest":
        cmd_ingest(args)
    elif args.command == "ask":
        cmd_ask(args)
    elif args.command == "ui":
        cmd_ui()
    elif args.command == "monitor":
        cmd_monitor()
    elif args.command == "run":
        cmd_run()
    else:
        # Default: show status
        cmd_status()


if __name__ == "__main__":
    main()
