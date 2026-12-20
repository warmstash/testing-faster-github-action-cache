"""Download and summarize `warmstash/xray` JSON report artifacts via `gh`."""

from __future__ import annotations

import io
import json
import subprocess
import zipfile

ROLE_ARTIFACT_NAMES = {
    "stock": "xray-baseline-stock",
    "tuned": "xray-baseline-tuned",
    "warmstash": "xray-warmstash",
}


def fetch_xray_report(repo: str, run_id: str | int, role: str) -> dict | None:
    """Fetches and parses `xray-report.json` from the arm's uploaded Actions artifact.

    Returns `None` when no matching non-expired artifact exists (e.g., pre-v0.3.0 runs).
    """
    artifact_name = ROLE_ARTIFACT_NAMES.get(role)
    if not artifact_name:
        return None
    try:
        raw = subprocess.check_output(
            ["gh", "api", f"repos/{repo}/actions/runs/{run_id}/artifacts?per_page=30"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        listing = json.loads(raw)
    except Exception:
        return None

    matches = [
        a
        for a in listing.get("artifacts", [])
        if a.get("name") == artifact_name and not a.get("expired", False)
    ]
    if not matches:
        return None

    artifact_id = matches[-1].get("id")
    if not artifact_id:
        return None

    try:
        zip_bytes = subprocess.check_output(
            ["gh", "api", f"repos/{repo}/actions/artifacts/{artifact_id}/zip"],
            stderr=subprocess.DEVNULL,
        )
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            for member in zf.namelist():
                if member == "xray-report.json" or member.endswith("/xray-report.json"):
                    return json.loads(zf.read(member).decode("utf-8"))
    except Exception:
        return None
    return None


def extract_hw_summary(report: dict) -> dict:
    """Extracts normalized hardware, kernel, and storage topology from an `xray-report.json`."""
    hw = report.get("hardware") or {}
    storage = report.get("storage") or {}
    mounts = storage.get("mounts") or []
    root_mount = next((m for m in mounts if m.get("path") == "/"), {})
    mnt_nvme = any(m.get("path") == "/mnt" and m.get("is_ephemeral") for m in mounts)
    return {
        "cpu": hw.get("cpu_model") or "unknown",
        "sku_key": hw.get("cpu_sku_key") or "unknown",
        "cores": hw.get("logical_cpus") or 0,
        "kernel": hw.get("kernel_release") or "unknown",
        "disk": root_mount.get("parent_block_dev") or "unknown",
        "transport": root_mount.get("transport") or "unknown",
        "erofs": bool(hw.get("erofs_loaded", False)),
        "overlay": bool(hw.get("overlay_loaded", False)),
        "mnt_nvme": mnt_nvme,
    }


def summarize_xray_job(report: dict) -> dict:
    """Computes job-level resource footprint metrics from an `xray-report.json`."""
    run_ctx = report.get("run_context") or {}
    meta = report.get("collector_meta") or {}
    samples = report.get("samples") or []
    steps = [s for s in (report.get("steps") or []) if not s.get("skipped")]
    interval_s = max(1, int(meta.get("sample_interval_ms") or 1000)) / 1000.0

    cpu_vals = sorted(float(s.get("active_cores") or 0.0) for s in samples)
    if cpu_vals:
        avg_cores = sum(cpu_vals) / len(cpu_vals)
        p95_idx = max(0, ((len(cpu_vals) * 95 + 99) // 100) - 1)
        p95_cores = cpu_vals[p95_idx]
        core_s = sum(cpu_vals) * interval_s
    else:
        avg_cores = 0.0
        p95_cores = 0.0
        core_s = sum(float(s.get("cpu_core_seconds") or 0.0) for s in steps)

    peak_ram_mib = max((int(s.get("mem_used_mib") or 0) for s in samples), default=0)
    peak_shmem_mib = max((int(s.get("mem_shmem_mib") or 0) for s in samples), default=0)

    disk_devices = report.get("disk_devices") or []
    if disk_devices:
        disk_read_mib = sum(float(d.get("read_mib") or 0.0) for d in disk_devices)
        disk_write_mib = sum(float(d.get("write_mib") or 0.0) for d in disk_devices)
        disk_io_ms = sum(int(d.get("io_ms") or 0) for d in disk_devices)
    else:
        disk_read_mib = sum(float(s.get("disk_read_kib_s") or 0.0) * interval_s / 1024.0 for s in samples)
        disk_write_mib = sum(float(s.get("disk_write_kib_s") or 0.0) * interval_s / 1024.0 for s in samples)
        disk_io_ms = sum(int(s.get("disk_io_ms") or 0) for s in steps)

    net_interfaces = report.get("net_interfaces") or []
    if net_interfaces:
        net_rx_mib = sum(float(n.get("rx_mib") or 0.0) for n in net_interfaces)
        net_tx_mib = sum(float(n.get("tx_mib") or 0.0) for n in net_interfaces)
    else:
        net_rx_mib = sum(float(s.get("net_rx_kib_s") or 0.0) * interval_s / 1024.0 for s in samples)
        net_tx_mib = sum(float(s.get("net_tx_kib_s") or 0.0) * interval_s / 1024.0 for s in samples)

    ws_growth_mib = 0
    if samples:
        start_avail = int(samples[0].get("workspace_avail_mib") or samples[0].get("root_avail_mib") or 0)
        min_avail = min(
            int(s.get("workspace_avail_mib") or s.get("root_avail_mib") or start_avail)
            for s in samples
        )
        ws_growth_mib = max(0, start_avail - min_avail)

    badge_steps = [s for s in steps if (s.get("bottleneck_badge") or "none") != "none"]
    top_bottleneck = (
        max(badge_steps, key=lambda s: int(s.get("duration_ms") or 0)).get("bottleneck_badge")
        if badge_steps
        else "none"
    )

    return {
        "wall_s": float(run_ctx.get("job_duration_ms") or 0) / 1000.0,
        "core_s": round(core_s, 1),
        "avg_cores": round(avg_cores, 2),
        "p95_cores": round(p95_cores, 2),
        "peak_ram_mib": peak_ram_mib,
        "peak_shmem_mib": peak_shmem_mib,
        "disk_read_mib": round(disk_read_mib, 1),
        "disk_write_mib": round(disk_write_mib, 1),
        "disk_io_ms": disk_io_ms,
        "disk_devices": disk_devices,
        "net_rx_mib": round(net_rx_mib, 1),
        "net_tx_mib": round(net_tx_mib, 1),
        "workspace_growth_mib": ws_growth_mib,
        "top_bottleneck": top_bottleneck,
        "annotations": report.get("annotations") or {},
        "findings": report.get("findings") or [],
    }
