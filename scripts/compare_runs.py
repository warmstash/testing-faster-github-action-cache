#!/usr/bin/env python3
"""Compare 3-way GitHub Actions benchmark runs (Stock vs. Tuned vs. WarmStash)."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime


DEFAULT_REPO = "warmstash/testing-faster-github-action-cache"
APT_BUCKETS = {"Install Linux dependencies", "Install build dependencies"}
ROLES = ("stock", "tuned", "warmstash")


def parse_ts(ts: str | None) -> datetime | None:
    if not ts:
        return None
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def dur_secs(started: str | None, completed: str | None) -> float:
    st = parse_ts(started)
    co = parse_ts(completed)
    if not st or not co:
        return 0.0
    return max(0.0, (co - st).total_seconds())


def classify_job(name: str) -> str | None:
    low = name.lower()
    if "probe" in low:
        return None
    if "warmstash" in low:
        return "warmstash"
    if "tuned" in low or "mtime" in low:
        return "tuned"
    if "stock" in low or "baseline" in low:
        return "stock"
    return None


def fetch_run_meta(repo: str, run_id: str) -> dict:
    raw = subprocess.check_output(
        ["gh", "api", f"repos/{repo}/actions/runs/{run_id}"],
        text=True,
    )
    return json.loads(raw)


def fetch_job_hw(repo: str, job_id: int) -> tuple[str, str]:
    try:
        log = subprocess.check_output(
            ["gh", "api", f"repos/{repo}/actions/jobs/{job_id}/logs"],
            text=True,
            errors="ignore",
        )
    except subprocess.CalledProcessError:
        return "unknown", "unknown"

    cpu = "unknown"
    disk = "unknown"
    for line in log.splitlines():
        body = line.split(" ", 1)[-1] if " " in line else line
        if body.startswith("BENCH_CPU_MODEL=") and "${" not in body:
            cpu = body.split("=", 1)[1].strip()
        elif body.startswith("BENCH_ROOT_DISK=") and "${" not in body:
            disk = body.split("=", 1)[1].strip()
    if cpu == "unknown":
        m = re.search(r"Model name:\s+(.+)", log)
        if m:
            cpu = m.group(1).strip()
    if disk == "unknown":
        d2 = re.search(r"DISK 0->1 [^\[]+\[([^\]]+)\]", log)
        if d2:
            disk = d2.group(1).strip()
    return cpu, disk


def _parse_job_record(repo: str, run_id: str, job: dict, fetch_hw: bool) -> dict:
    steps = [
        {
            "number": s.get("number"),
            "name": s.get("name", ""),
            "conclusion": s.get("conclusion", ""),
            "duration_s": dur_secs(s.get("started_at"), s.get("completed_at")),
        }
        for s in job.get("steps", [])
    ]
    jid = int(job["id"])
    cpu, disk = fetch_job_hw(repo, jid) if fetch_hw else ("unknown", "unknown")
    return {
        "id": jid,
        "run_id": run_id,
        "name": job.get("name", ""),
        "conclusion": job.get("conclusion"),
        "runner_name": job.get("runner_name"),
        "duration_s": dur_secs(job.get("started_at"), job.get("completed_at")),
        "cpu": cpu,
        "disk": disk,
        "steps": steps,
    }


def _fetch_run_jobs_raw(repo: str, run_id: str) -> list[dict]:
    raw = subprocess.check_output(
        ["gh", "api", f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=100"],
        text=True,
    )
    return json.loads(raw).get("jobs", [])


def fetch_jobs(repo: str, spec: str) -> tuple[dict[str, dict], list[str]]:
    """Resolve single run ID, comma-separated run IDs, or `stock=1,tuned=2,warmstash=3`."""
    jobs: dict[str, dict] = {}
    run_ids_used: list[str] = []
    tokens = [t.strip() for t in spec.split(",") if t.strip()]

    if all("=" in t for t in tokens):
        role_runs: dict[str, str] = {}
        for tok in tokens:
            role, rid = tok.split("=", 1)
            role = role.strip().lower()
            rid = rid.strip()
            if role not in ROLES:
                raise ValueError(f"Unknown role '{role}' in spec '{spec}'")
            role_runs[role] = rid
            if rid not in run_ids_used:
                run_ids_used.append(rid)

        cache: dict[str, list[dict]] = {
            rid: _fetch_run_jobs_raw(repo, rid) for rid in run_ids_used
        }
        for role, rid in role_runs.items():
            candidates = [j for j in cache[rid] if classify_job(j.get("name", "")) == role]
            chosen = next((j for j in candidates if j.get("conclusion") == "success"), None)
            if chosen is None and candidates:
                chosen = candidates[0]
            if chosen:
                jobs[role] = _parse_job_record(repo, rid, chosen, fetch_hw=True)
        return jobs, run_ids_used

    for rid in tokens:
        if rid not in run_ids_used:
            run_ids_used.append(rid)
        for job in _fetch_run_jobs_raw(repo, rid):
            role = classify_job(job.get("name", ""))
            if not role:
                continue
            prev = jobs.get(role)
            if prev is None or (
                prev.get("conclusion") != "success" and job.get("conclusion") == "success"
            ):
                jobs[role] = _parse_job_record(repo, rid, job, fetch_hw=False)

    for role, job in list(jobs.items()):
        cpu, disk = fetch_job_hw(repo, job["id"])
        job["cpu"] = cpu
        job["disk"] = disk
    return jobs, run_ids_used


def canonical_bucket(step_name: str) -> str:
    low = step_name.strip().lower()
    if low == "cpu sku gate":
        return "CPU SKU Gate"
    if low == "set up job":
        return "Set up job"
    if low == "complete job":
        return "Complete job"
    if low == "pre warmstash cache":
        return "Cache Pre"
    if "checkout" in low:
        return "Post Checkout" if low.startswith("post ") else "Checkout"
    if low == "fleet & storage snapshot":
        return "Fleet & storage snapshot"
    if "apply incremental edit" in low:
        return "Apply incremental edit"
    if low == "restore git mtimes":
        return "Restore git mtimes"
    if low in (
        "warmstash cache",
        "rust cache (swatinem)",
        "setup pnpm store cache",
        "setup tuned cache (actions/cache@v4)",
        "setup ccache cache (actions/cache@v4)",
    ):
        return "Cache Restore"
    if low in (
        "post warmstash cache",
        "post rust cache (swatinem)",
        "post setup pnpm store cache",
        "post setup tuned cache (actions/cache@v4)",
        "post setup ccache cache (actions/cache@v4)",
    ):
        return "Cache Save / Post"
    if low.startswith("post "):
        return "Post Cleanup (other)"
    return step_name.strip()


def bucket_totals(steps: list[dict]) -> tuple[dict[str, float], list[str]]:
    totals: dict[str, float] = {}
    order: list[str] = []
    for s in steps:
        b = canonical_bucket(s["name"])
        if b not in totals:
            order.append(b)
        totals[b] = totals.get(b, 0.0) + s["duration_s"]
    return totals, order


def merge_step_order(orders: list[list[str]]) -> list[str]:
    merged: list[str] = []
    seen: set[str] = set()
    preferred_prefix = [
        "Set up job",
        "CPU SKU Gate",
        "Cache Pre",
        "Checkout",
        "Fleet & storage snapshot",
        "Apply incremental edit",
        "Restore git mtimes",
    ]
    preferred_suffix = [
        "Cache Save / Post",
        "Post Checkout",
        "Post Cleanup (other)",
        "Complete job",
    ]
    all_keys = [k for order in orders for k in order]
    for k in preferred_prefix:
        if k in all_keys and k not in seen:
            merged.append(k)
            seen.add(k)
    for order in orders:
        for k in order:
            if k in preferred_suffix or k in seen:
                continue
            merged.append(k)
            seen.add(k)
    for k in preferred_suffix:
        if k in all_keys and k not in seen:
            merged.append(k)
            seen.add(k)
    return merged


def fmt_delta(baseline_s: float | None, warmstash_s: float | None) -> str:
    if baseline_s is None or warmstash_s is None or baseline_s <= 0 or warmstash_s <= 0:
        return "—"
    diff = warmstash_s - baseline_s
    sign = "+" if diff > 0 else ""
    pct = (diff / baseline_s) * 100.0
    pct_sign = "+" if pct > 0 else ""
    speedup = baseline_s / warmstash_s
    return f"{sign}{diff:.1f}s ({pct_sign}{pct:.1f}%, {speedup:.2f}x)"


def fmt_speedup_cell(baseline_s: float | None, warmstash_s: float | None) -> str:
    if baseline_s is None or warmstash_s is None or baseline_s <= 0 or warmstash_s <= 0:
        return "—"
    diff = warmstash_s - baseline_s
    sign = "+" if diff > 0 else ""
    speedup = baseline_s / warmstash_s
    return f"{sign}{diff:.1f}s ({speedup:.2f}x)"


def fmt_secs(val: float | None) -> str:
    if val is None:
        return "—"
    return f"{val:.1f}s"


def parity_summary(jobs: dict[str, dict]) -> str:
    present = [jobs[r] for r in ROLES if r in jobs]
    if len(present) < 2:
        return "N/A"
    cpus = {j["cpu"] for j in present}
    if len(cpus) == 1:
        cpu = next(iter(cpus))
        if cpu != "unknown":
            return f"MATCHED ({cpu})"
    detail = " / ".join(jobs[r]["cpu"] if r in jobs else "—" for r in ROLES)
    return f"MISMATCHED ({detail})"


def job_metrics(job: dict | None) -> dict:
    if not job:
        return {
            "present": False,
            "total": None,
            "non_apt": None,
            "apt": 0.0,
            "cache": None,
            "buckets": {},
            "order": [],
        }
    buckets, order = bucket_totals(job["steps"])
    total = job["duration_s"]
    apt_s = sum(buckets.get(b, 0.0) for b in APT_BUCKETS)
    cache_s = (
        buckets.get("Cache Pre", 0.0)
        + buckets.get("Cache Restore", 0.0)
        + buckets.get("Cache Save / Post", 0.0)
    )
    return {
        "present": True,
        "total": total,
        "non_apt": max(0.0, total - apt_s),
        "apt": apt_s,
        "cache": cache_s,
        "buckets": buckets,
        "order": order,
    }


def render_phase(
    phase_label: str, spec: str, jobs: dict[str, dict], run_ids_used: list[str]
) -> list[str]:
    run_disp = spec if len(run_ids_used) <= 1 else ", ".join(run_ids_used)
    lines = [f"## Phase: {phase_label} (Run `{run_disp}`)", ""]
    if not jobs:
        lines.append(f"No recognized benchmark jobs found in `{spec}`.")
        lines.append("")
        return lines

    lines.append(f"- **Hardware Parity:** `{parity_summary(jobs)}`")
    role_labels = [
        ("stock", "Baseline Stock"),
        ("tuned", "Baseline Tuned"),
        ("warmstash", "WarmStash"),
    ]
    metrics = {role: job_metrics(jobs.get(role)) for role, _ in role_labels}

    for role, label in role_labels:
        job = jobs.get(role)
        m = metrics[role]
        if job and m["present"]:
            extra = ""
            if m["apt"] > 0:
                extra = f", Non-APT **{m['non_apt']:.1f}s**"
            run_note = f" | run `{job['run_id']}`" if len(run_ids_used) > 1 else ""
            lines.append(
                f"- **{label} (`{job['name']}`):** `{job['conclusion']}` — "
                f"**{m['total']:.1f}s** ({m['total']/60:.2f}m{extra}, Cache **{m['cache']:.1f}s**; "
                f"CPU `{job['cpu']}`, Disk `{job['disk']}`{run_note})"
            )
        else:
            lines.append(f"- **{label}:** _not run / missing_")

    ws_m = metrics["warmstash"]
    st_m = metrics["stock"]
    tu_m = metrics["tuned"]
    if ws_m["present"] and st_m["present"]:
        lines.append(
            f"- **WarmStash vs. Stock:** `{fmt_delta(st_m['total'], ws_m['total'])}` wall | "
            f"`{fmt_delta(st_m['non_apt'], ws_m['non_apt'])}` Non-APT"
        )
    if ws_m["present"] and tu_m["present"]:
        lines.append(
            f"- **WarmStash vs. Tuned:** `{fmt_delta(tu_m['total'], ws_m['total'])}` wall | "
            f"`{fmt_delta(tu_m['non_apt'], ws_m['non_apt'])}` Non-APT"
        )
    lines.append("")

    ordered_buckets = merge_step_order(
        [metrics[r]["order"] for r, _ in role_labels if metrics[r]["present"]]
    )

    lines.append("### Aligned Per-Step Comparison")
    lines.append("")
    lines.append(
        "| Step / Phase | Stock (s) | Tuned (s) | WarmStash (s) | WarmStash vs Stock | WarmStash vs Tuned |"
    )
    lines.append("| :--- | ---: | ---: | ---: | ---: | ---: |")

    for b in ordered_buckets:
        ss = st_m["buckets"].get(b, 0.0) if st_m["present"] else None
        ts = tu_m["buckets"].get(b, 0.0) if tu_m["present"] else None
        ws = ws_m["buckets"].get(b, 0.0) if ws_m["present"] else None
        lines.append(
            f"| {b} | {fmt_secs(ss)} | {fmt_secs(ts)} | {fmt_secs(ws)} | "
            f"{fmt_speedup_cell(ss, ws)} | {fmt_speedup_cell(ts, ws)} |"
        )

    lines.append(
        f"| **Cache Lifecycle (Pre + Restore + Save/Post)** | "
        f"**{fmt_secs(st_m['cache'])}** | **{fmt_secs(tu_m['cache'])}** | **{fmt_secs(ws_m['cache'])}** | "
        f"**{fmt_speedup_cell(st_m['cache'], ws_m['cache'])}** | **{fmt_speedup_cell(tu_m['cache'], ws_m['cache'])}** |"
    )
    if any(metrics[r]["present"] and metrics[r]["apt"] > 0 for r, _ in role_labels):
        lines.append(
            f"| **Non-APT Wall-Clock** | "
            f"**{fmt_secs(st_m['non_apt'])}** | **{fmt_secs(tu_m['non_apt'])}** | **{fmt_secs(ws_m['non_apt'])}** | "
            f"**{fmt_speedup_cell(st_m['non_apt'], ws_m['non_apt'])}** | **{fmt_speedup_cell(tu_m['non_apt'], ws_m['non_apt'])}** |"
        )
    lines.append(
        f"| **Total Job Wall-Clock** | "
        f"**{fmt_secs(st_m['total'])}** | **{fmt_secs(tu_m['total'])}** | **{fmt_secs(ws_m['total'])}** | "
        f"**{fmt_speedup_cell(st_m['total'], ws_m['total'])}** | **{fmt_speedup_cell(tu_m['total'], ws_m['total'])}** |"
    )
    lines.append("")

    lines.append("<details>")
    lines.append("<summary>Raw GitHub Actions step timings</summary>")
    lines.append("")
    for role, label in role_labels:
        job = jobs.get(role)
        if not job:
            continue
        lines.append(
            f"**{label} raw steps (`{job['name']}`, run `{job['run_id']}`, CPU `{job['cpu']}`):**"
        )
        for s in job["steps"]:
            lines.append(f"- `{s['name']}`: {s['duration_s']:.1f}s ({s['conclusion']})")
        lines.append("")
    lines.append("</details>")
    lines.append("")
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compare 3-way GitHub Actions benchmark runs (Stock vs. Tuned vs. WarmStash)."
    )
    parser.add_argument("--repo", default=DEFAULT_REPO, help="GitHub repository owner/name")
    parser.add_argument("--cold", default="", help="Cold seed run ID or role=id map")
    parser.add_argument("--warm-clean", default="", help="Warm clean run ID (Warm #1) or role=id map")
    parser.add_argument("--warm-repeat", default="", help="Optional repeat warm clean run ID (Warm #2) or role=id map")
    parser.add_argument("--warm-incremental", default="", help="Warm incremental edit run ID or role=id map")
    parser.add_argument("--title", default="", help="Optional report title override")
    parser.add_argument("--out", default="", help="Optional markdown output file")
    args = parser.parse_args()

    phases = [
        (label, spec.strip())
        for label, spec in [
            ("Cold Seed", args.cold),
            ("Warm Clean #1", args.warm_clean),
            ("Warm Clean #2", args.warm_repeat),
            ("Warm Incremental", args.warm_incremental),
        ]
        if spec and spec.strip()
    ]
    if not phases:
        parser.error("Provide at least one run ID (--cold, --warm-clean, --warm-repeat, or --warm-incremental).")

    title = args.title.strip()
    first_rid = phases[0][1].split(",")[0].split("=")[-1].strip()
    if not title:
        try:
            meta = fetch_run_meta(args.repo, first_rid)
            wf_name = meta.get("name") or meta.get("display_title") or "GitHub Actions Benchmark"
            title = f"Benchmark Report: {wf_name}"
        except Exception:
            title = "3-Way GitHub Actions Cache Benchmark Report"

    all_lines = [
        f"# {title}",
        "",
        f"Repository: `https://github.com/{args.repo}`",
        "",
        "## Summary Across Phases (Wall-Clock)",
        "",
        "| Phase | Stock | Tuned | WarmStash | vs Stock | vs Tuned | Cache (Stock / Tuned / WS) | Hardware Parity |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]

    non_apt_rows: list[str] = []
    phase_outputs: list[str] = []

    for label, spec in phases:
        jobs, run_ids_used = fetch_jobs(args.repo, spec)
        st = job_metrics(jobs.get("stock"))
        tu = job_metrics(jobs.get("tuned"))
        ws = job_metrics(jobs.get("warmstash"))
        hw = parity_summary(jobs)

        cache_triplet = (
            f"{fmt_secs(st['cache'])} / {fmt_secs(tu['cache'])} / {fmt_secs(ws['cache'])}"
        )
        all_lines.append(
            f"| {label} | {fmt_secs(st['total'])} | {fmt_secs(tu['total'])} | {fmt_secs(ws['total'])} | "
            f"{fmt_speedup_cell(st['total'], ws['total'])} | {fmt_speedup_cell(tu['total'], ws['total'])} | {cache_triplet} | {hw} |"
        )
        if any(m["present"] and m["apt"] > 0 for m in (st, tu, ws)):
            non_apt_rows.append(
                f"| {label} | {fmt_secs(st['non_apt'])} | {fmt_secs(tu['non_apt'])} | {fmt_secs(ws['non_apt'])} | "
                f"{fmt_speedup_cell(st['non_apt'], ws['non_apt'])} | {fmt_speedup_cell(tu['non_apt'], ws['non_apt'])} | {hw} |"
            )

        phase_outputs.extend(render_phase(label, spec, jobs, run_ids_used))

    if non_apt_rows:
        all_lines.extend(
            [
                "",
                "## Summary Across Phases (Non-APT Work Time)",
                "",
                "| Phase | Stock | Tuned | WarmStash | vs Stock | vs Tuned | Hardware Parity |",
                "| :--- | ---: | ---: | ---: | ---: | ---: | :--- |",
                *non_apt_rows,
            ]
        )

    all_lines.append("")
    all_lines.extend(phase_outputs)
    report = "\n".join(all_lines)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(report)
    print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
