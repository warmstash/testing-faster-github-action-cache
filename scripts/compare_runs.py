#!/usr/bin/env python3
"""Compare GitHub Actions benchmark runs (Baseline vs. Taut) with per-step diffs."""

import argparse
import json
import subprocess
import sys
from datetime import datetime


DEFAULT_REPO = "taut-sh/testing-faster-github-action-cache"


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


def fetch_jobs(repo: str, run_id: str) -> dict:
    raw = subprocess.check_output(
        ["gh", "api", f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=100"],
        text=True,
    )
    data = json.loads(raw)
    jobs = {}
    for job in data.get("jobs", []):
        name = job.get("name", "")
        low = name.lower()
        key = "baseline" if "baseline" in low else "taut" if ("taut" in low or "strata" in low) else name
        steps = []
        for s in job.get("steps", []):
            steps.append(
                {
                    "number": s.get("number"),
                    "name": s.get("name", ""),
                    "conclusion": s.get("conclusion", ""),
                    "duration_s": dur_secs(s.get("started_at"), s.get("completed_at")),
                }
            )
        jobs[key] = {
            "id": job.get("id"),
            "name": name,
            "conclusion": job.get("conclusion"),
            "runner_name": job.get("runner_name"),
            "duration_s": dur_secs(job.get("started_at"), job.get("completed_at")),
            "steps": steps,
        }
    return jobs


def canonical_bucket(step_name: str) -> str:
    low = step_name.lower()
    if low == "set up job":
        return "Set up job"
    if low == "complete job":
        return "Complete job"
    if low in ("pre taut cache", "pre strata cache"):
        return "Cache Pre (Taut)"
    if "checkout" in low:
        return "Post Checkout" if low.startswith("post ") else "Checkout"
    if "apply incremental edit" in low:
        return "Apply incremental edit"
    if "install rust" in low:
        return "Install Rust"
    if "install linux dependencies" in low:
        return "Install Linux dependencies"
    if low in ("rust cache (swatinem)", "taut cache", "strata cache"):
        return "Cache Restore / Mount"
    if low in ("verify taut mount", "verify strata mount"):
        return "Verify Taut mount"
    if low in ("post rust cache (swatinem)", "post taut cache", "post strata cache"):
        return "Cache Save / Post"
    if low.startswith("post "):
        return "Post Cleanup (other)"
    return step_name


def bucket_totals(steps: list[dict]) -> dict[str, float]:
    totals: dict[str, float] = {}
    for s in steps:
        b = canonical_bucket(s["name"])
        totals[b] = totals.get(b, 0.0) + s["duration_s"]
    return totals


def fmt_delta(base_s: float, taut_s: float) -> tuple[str, str]:
    diff = taut_s - base_s
    sign = "+" if diff > 0 else ""
    pct = ((taut_s - base_s) / base_s * 100.0) if base_s > 0 else 0.0
    pct_sign = "+" if pct > 0 else ""
    speedup = f"{base_s / taut_s:.2f}x" if taut_s > 0 and base_s > 0 else "—"
    return f"{sign}{diff:.1f}s ({pct_sign}{pct:.1f}%)", speedup


def render_phase(phase_label: str, run_id: str, jobs: dict) -> list[str]:
    lines = [f"## Phase: {phase_label} (Run `{run_id}`)", ""]
    base = jobs.get("baseline")
    taut = jobs.get("taut")
    if not base or not taut:
        lines.append(f"Missing baseline or taut job in run {run_id}: found {list(jobs.keys())}")
        lines.append("")
        return lines

    lines.append(
        f"- **Baseline (`{base['name']}`):** `{base['conclusion']}` — **{base['duration_s']:.1f}s** ({base['duration_s']/60:.2f}m)"
    )
    lines.append(
        f"- **Taut (`{taut['name']}`):** `{taut['conclusion']}` — **{taut['duration_s']:.1f}s** ({taut['duration_s']/60:.2f}m)"
    )
    overall_diff, overall_speedup = fmt_delta(base["duration_s"], taut["duration_s"])
    lines.append(f"- **Overall Wall-Clock Diff:** `{overall_diff}` | **Speedup:** `{overall_speedup}`")
    lines.append("")

    base_b = bucket_totals(base["steps"])
    taut_b = bucket_totals(taut["steps"])

    ordered_buckets = [
        "Set up job",
        "Cache Pre (Taut)",
        "Checkout",
        "Apply incremental edit",
        "Install Rust",
        "Install Linux dependencies",
        "Cache Restore / Mount",
        "Verify Taut mount",
        "test tauri-utils",
        "run acl-tests",
        "test tauri",
        "test tauri-runtime-wry",
        "test tauri examples",
        "Cache Save / Post",
        "Post Checkout",
        "Post Cleanup (other)",
        "Complete job",
    ]
    for k in list(base_b.keys()) + list(taut_b.keys()):
        if k not in ordered_buckets:
            ordered_buckets.append(k)

    lines.append("### Aligned Per-Step Comparison")
    lines.append("")
    lines.append("| Step / Phase | Baseline (s) | Taut (s) | Diff (Taut - Base) | Speedup |")
    lines.append("| :--- | ---: | ---: | ---: | ---: |")

    for b in ordered_buckets:
        if b not in base_b and b not in taut_b:
            continue
        bs = base_b.get(b, 0.0)
        ts = taut_b.get(b, 0.0)
        diff_str, spd = fmt_delta(bs, ts)
        lines.append(f"| {b} | {bs:.1f}s | {ts:.1f}s | {diff_str} | {spd} |")

    base_cache_total = base_b.get("Cache Restore / Mount", 0.0) + base_b.get("Cache Save / Post", 0.0)
    taut_cache_total = (
        taut_b.get("Cache Pre (Taut)", 0.0)
        + taut_b.get("Cache Restore / Mount", 0.0)
        + taut_b.get("Cache Save / Post", 0.0)
    )
    cache_diff, cache_spd = fmt_delta(base_cache_total, taut_cache_total)
    lines.append(
        f"| **Total Cache Lifecycle (Pre + Restore/Mount + Save/Post)** | **{base_cache_total:.1f}s** | **{taut_cache_total:.1f}s** | **{cache_diff}** | **{cache_spd}** |"
    )
    overall_d, overall_s = fmt_delta(base["duration_s"], taut["duration_s"])
    lines.append(
        f"| **Total Job Wall-Clock** | **{base['duration_s']:.1f}s** | **{taut['duration_s']:.1f}s** | **{overall_d}** | **{overall_s}** |"
    )
    lines.append("")

    lines.append("<details>")
    lines.append("<summary>Raw GitHub Actions step timings</summary>")
    lines.append("")
    lines.append("**Baseline raw steps:**")
    for s in base["steps"]:
        lines.append(f"- `{s['name']}`: {s['duration_s']:.1f}s ({s['conclusion']})")
    lines.append("")
    lines.append("**Taut raw steps:**")
    for s in taut["steps"]:
        lines.append(f"- `{s['name']}`: {s['duration_s']:.1f}s ({s['conclusion']})")
    lines.append("")
    lines.append("</details>")
    lines.append("")
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare baseline vs Taut benchmark runs.")
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--cold", required=True, help="Cold seed run ID")
    parser.add_argument("--warm-clean", required=True, help="Warm clean run ID")
    parser.add_argument("--warm-incremental", required=True, help="Warm incremental run ID")
    parser.add_argument("--out", default="", help="Optional markdown output file")
    args = parser.parse_args()

    phases = [
        ("Cold Seed", args.cold),
        ("Warm Clean Hit", args.warm_clean),
        ("Warm Incremental Edit", args.warm_incremental),
    ]

    all_lines = [
        "# Benchmark Report: `tauri-apps/tauri` (`test-core`, `--all-features`, `ubuntu-24.04`)",
        "",
        f"Repository: `https://github.com/{args.repo}`",
        "",
        "## Summary Across Phases",
        "",
        "| Phase | Baseline Total | Taut Total | Overall Diff | Overall Speedup | Baseline Cache Steps | Taut Cache Steps | Cache Speedup |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    phase_outputs = []
    for label, run_id in phases:
        jobs = fetch_jobs(args.repo, run_id)
        base = jobs.get("baseline")
        taut = jobs.get("taut")
        if base and taut:
            od, os_ = fmt_delta(base["duration_s"], taut["duration_s"])
            bb = bucket_totals(base["steps"])
            tb = bucket_totals(taut["steps"])
            bc = bb.get("Cache Restore / Mount", 0.0) + bb.get("Cache Save / Post", 0.0)
            tc = (
                tb.get("Cache Pre (Taut)", 0.0)
                + tb.get("Cache Restore / Mount", 0.0)
                + tb.get("Cache Save / Post", 0.0)
            )
            cd, cs = fmt_delta(bc, tc)
            all_lines.append(
                f"| {label} | {base['duration_s']:.1f}s | {taut['duration_s']:.1f}s | {od} | {os_} | {bc:.1f}s | {tc:.1f}s | {cs} |"
            )
        phase_outputs.extend(render_phase(label, run_id, jobs))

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
