"""
Storage Monitor Module – Safe macOS storage management.

Provides disk monitoring, cache cleanup, and LaCie drive management
WITHOUT triggering iCloud UN hangs. All iCloud-backed paths are excluded.
"""
from __future__ import annotations

import os
import json
import shutil
import logging
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Optional

logger = logging.getLogger("LegalAgent.Storage")

HOME = Path.home()
YDHNSO = HOME / "Documents" / "YDHNSO"
LACIE_MOUNT = Path("/Volumes/LaCie")

# Paths that MUST NOT be walked/stat'd (iCloud-backed → kernel UN hang)
SKIP_PATHS = {
    str(HOME / "Library"),
    str(HOME / "Desktop"),
    str(HOME / "Downloads"),
    str(HOME / "Movies"),
    str(HOME / "Music"),
    str(HOME / "Pictures"),
    str(HOME / "Documents"),  # iCloud-backed
    str(HOME / "Mobile Documents"),
}

# Safe paths we CAN walk
SAFE_SCAN_PATHS = [
    YDHNSO / "services",
    YDHNSO / "TheCorridor",
    YDHNSO / "YDHN_HUB",
    YDHNSO / "AI_OS",
]


def disk_free_gb() -> float:
    """Get free disk space in GB (safe — uses statvfs, no iCloud)."""
    try:
        st = os.statvfs("/")
        return (st.f_bavail * st.f_frsize) / (1024 ** 3)
    except Exception:
        return -1.0


def disk_total_gb() -> float:
    """Get total disk space in GB."""
    try:
        st = os.statvfs("/")
        return (st.f_blocks * st.f_frsize) / (1024 ** 3)
    except Exception:
        return -1.0


def disk_usage_percent() -> float:
    """Get disk usage percentage."""
    total = disk_total_gb()
    free = disk_free_gb()
    if total <= 0:
        return -1.0
    return ((total - free) / total) * 100


def lacie_connected() -> bool:
    """Check if LaCie drive is mounted."""
    return LACIE_MOUNT.is_dir() and any(LACIE_MOUNT.iterdir())


def lacie_free_gb() -> float:
    """Get LaCie free space in GB."""
    if not lacie_connected():
        return -1.0
    try:
        st = os.statvfs(str(LACIE_MOUNT))
        return (st.f_bavail * st.f_frsize) / (1024 ** 3)
    except Exception:
        return -1.0


def clean_caches() -> dict:
    """Clean safe cache directories. Returns bytes freed."""
    freed = 0
    cleaned = []
    cache_dirs = [
        HOME / ".cache" / "pip",
        HOME / ".cache" / "huggingface",
        HOME / ".npm" / "_cacache",
        YDHNSO / "services" / "legal_agent" / ".venv" / "share",
    ]
    for d in cache_dirs:
        if d.exists() and d.is_dir():
            try:
                size = sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
                shutil.rmtree(d, ignore_errors=True)
                d.mkdir(parents=True, exist_ok=True)
                freed += size
                cleaned.append(str(d))
            except Exception as e:
                logger.warning("Failed to clean %s: %s", d, e)
    return {"freed_mb": round(freed / (1024 * 1024), 1), "cleaned": cleaned}


def safe_dir_size_mb(path: Path, max_depth: int = 3) -> float:
    """Get directory size WITHOUT triggering iCloud. Only walks safe paths."""
    if str(path) in SKIP_PATHS:
        return -1.0
    total = 0
    try:
        for root, dirs, files in os.walk(path):
            depth = str(root).count(os.sep) - str(path).count(os.sep)
            if depth >= max_depth:
                dirs.clear()
                continue
            for f in files:
                try:
                    fp = os.path.join(root, f)
                    total += os.path.getsize(fp)
                except (OSError, PermissionError):
                    pass
    except (OSError, PermissionError):
        pass
    return total / (1024 * 1024)


def storage_report() -> dict:
    """Generate a safe storage status report."""
    local_free = disk_free_gb()
    local_total = disk_total_gb()
    lacie_avail = lacie_connected()
    lacie_gb = lacie_free_gb() if lacie_avail else -1

    services_mb = safe_dir_size_mb(YDHNSO / "services", max_depth=2)

    report = {
        "timestamp": datetime.now().isoformat(),
        "local_disk": {
            "free_gb": round(local_free, 1),
            "total_gb": round(local_total, 1),
            "usage_percent": round(disk_usage_percent(), 1),
            "status": "critical" if local_free < 15 else "warning" if local_free < 40 else "healthy",
        },
        "lacie": {
            "connected": lacie_avail,
            "free_gb": round(lacie_gb, 1) if lacie_gb > 0 else None,
        },
        "services_size_mb": round(services_mb, 1),
    }

    return report


def full_storage_check() -> dict:
    """Run a complete storage check (safe, no iCloud paths)."""
    report = storage_report()

    # Check for large temp files
    tmp_sizes = {}
    for tmp_dir in [Path("/tmp"), HOME / ".Trash"]:
        try:
            if tmp_dir.exists():
                size = sum(
                    f.stat().st_size for f in tmp_dir.iterdir()
                    if f.is_file()
                ) / (1024 * 1024)
                tmp_sizes[str(tmp_dir)] = round(size, 1)
        except (OSError, PermissionError):
            pass

    report["temp_sizes_mb"] = tmp_sizes
    report["recommendations"] = []

    if report["local_disk"]["free_gb"] < 15:
        report["recommendations"].append("CRITICAL: Less than 15GB free. Run cleanup.")
    elif report["local_disk"]["free_gb"] < 40:
        report["recommendations"].append("WARNING: Less than 40GB free. Consider cleanup.")

    if report["lacie"]["connected"] and report["local_disk"]["free_gb"] < 40:
        report["recommendations"].append("LaCie connected — consider offloading large files.")

    return report
