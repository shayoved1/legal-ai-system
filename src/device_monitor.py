"""
Device Monitor Module – iPhone / network / Tailscale monitoring.

Safe device connectivity checks without any OS-level modifications.
Read-only monitoring: Tailscale VPN, USB, network services, Superman sync.
"""
from __future__ import annotations

import json
import socket
import logging
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Optional

logger = logging.getLogger("LegalAgent.Device")

HOME = Path.home()
YDHNSO = HOME / "Documents" / "YDHNSO"

# Known devices (Tailscale)
DEVICES = {
    "iphone": {"name": "iPhone", "ip": "100.123.46.100"},
    "luck": {"name": "LUCK PC", "ip": "100.109.132.62"},
    "mac": {"name": "MacBook", "ip": "100.122.47.27"},
}


def port_open(host: str, port: int, timeout: float = 3.0) -> bool:
    """Check if a TCP port is open."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (socket.timeout, ConnectionRefusedError, OSError):
        return False


def check_tailscale() -> dict:
    """Check Tailscale VPN status."""
    result = {"running": False, "ip": None, "peers": []}
    try:
        out = subprocess.run(
            ["tailscale", "status", "--json"],
            capture_output=True, text=True, timeout=10
        )
        if out.returncode == 0:
            data = json.loads(out.stdout)
            result["running"] = True
            self_node = data.get("Self", {})
            addrs = self_node.get("TailscaleIPs", [])
            if addrs:
                result["ip"] = addrs[0]
            for peer_id, peer in data.get("Peer", {}).items():
                result["peers"].append({
                    "name": peer.get("HostName", ""),
                    "ip": peer.get("TailscaleIPs", [""])[0] if peer.get("TailscaleIPs") else "",
                    "online": peer.get("Online", False),
                })
    except (FileNotFoundError, subprocess.TimeoutExpired, json.JSONDecodeError):
        pass
    return result


def check_services() -> dict:
    """Check key local services."""
    services = {}
    checks = [
        ("gateway", "127.0.0.1", 8000),
        ("yahav", "127.0.0.1", 8001),
        ("tate", "127.0.0.1", 8010),
        ("ollama", "127.0.0.1", 11434),
        ("redis", "127.0.0.1", 6379),
        ("streamlit", "127.0.0.1", 8501),
    ]
    for name, host, port in checks:
        services[name] = {"port": port, "alive": port_open(host, port, timeout=2)}
    return services


def check_device_reachability() -> dict:
    """Check if known Tailscale devices are reachable."""
    devices = {}
    for key, info in DEVICES.items():
        reachable = port_open(info["ip"], 22, timeout=3) if key != "mac" else True
        devices[key] = {
            "name": info["name"],
            "ip": info["ip"],
            "reachable": reachable,
        }
    return devices


def check_superman() -> dict:
    """Check Superman sync process."""
    result = {"running": False, "pid": None}
    try:
        out = subprocess.run(
            ["pgrep", "-f", "superman"],
            capture_output=True, text=True, timeout=5
        )
        if out.returncode == 0 and out.stdout.strip():
            pids = out.stdout.strip().split("\n")
            result["running"] = True
            result["pid"] = pids[0]
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    return result


def device_report() -> dict:
    """Generate full device/connectivity status report."""
    tailscale = check_tailscale()
    services = check_services()
    devices = check_device_reachability()
    superman = check_superman()

    # Calculate overall score
    total_checks = 0
    passed = 0

    # Tailscale
    total_checks += 1
    if tailscale["running"]:
        passed += 1

    # Services
    for svc in services.values():
        total_checks += 1
        if svc["alive"]:
            passed += 1

    # Devices
    for dev in devices.values():
        total_checks += 1
        if dev["reachable"]:
            passed += 1

    # Superman
    total_checks += 1
    if superman["running"]:
        passed += 1

    score = int((passed / total_checks) * 100) if total_checks > 0 else 0

    return {
        "timestamp": datetime.now().isoformat(),
        "tailscale": tailscale,
        "services": services,
        "devices": devices,
        "superman": superman,
        "score": score,
        "total_checks": total_checks,
        "passed": passed,
    }
