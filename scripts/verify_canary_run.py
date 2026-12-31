#!/usr/bin/env python3
"""Verify all 24 canary-qualify benchmark jobs (8 ecosystems x 3 phases) and their logs."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime

BENCHMARKS = (
    "tauri",
    "shadcn",
    "llama",
    "prometheus",
    "caddy",
    "gradle",
    "uv",
    "terraform",
)
PHASES = ("cold", "warm-clean", "warm-incremental")

FORBIDDEN_PATTERNS = (
    "commit warning:",
    "trace upload warning:",
    "warmstash post phase encountered non-fatal error",
    "warmstash post phase failed",
    "launch_crash",
    "launch_fallback",
    "checksum_mismatch",
    "mount_error",
)

CALLER_NAME_RE = re.compile(
    r"^(?P<bench>[a-z0-9-]+)-(?P<phase>cold|warm-clean|warm-incremental)\s*/\s*WarmStash\b"
)


def parse_duration_secs(started: str | None, completed: str | None) -> float:
    if not started or not completed:
        return 0.0
    st = datetime.fromisoformat(started.replace("Z", "+00:00"))
    co = datetime.fromisoformat(completed.replace("Z", "+00:00"))
    return max(0.0, (co - st).total_seconds())


def match_expected_jobs(jobs: list[dict]) -> dict[tuple[str, str], dict]:
    """Map `(bench, phase)` -> job object for WarmStash callee jobs in a workflow run."""
    matched: dict[tuple[str, str], dict] = {}
    for job in jobs:
        name = str(job.get("name") or "")
        m = CALLER_NAME_RE.match(name)
        if not m:
            continue
        bench = m.group("bench")
        phase = m.group("phase")
        if bench in BENCHMARKS and phase in PHASES:
            matched[(bench, phase)] = job
    return matched


def verify_job_log(
    *,
    bench: str,
    phase: str,
    expected_version: str,
    run_prefix: str,
    log: str,
) -> list[str]:
    """Return a list of error strings for a single job log (empty list means pass)."""
    errors: list[str] = []
    bare = expected_version.removeprefix("v")
    version_markers = (
        f"warmstashd/{expected_version}/",
        f'"daemonVersion":"{expected_version}"',
        f'"daemonVersion":"{bare}"',
    )
    if not any(marker in log for marker in version_markers):
        errors.append(f"missing expected daemon version '{expected_version}'")

    low = log.lower()
    for pat in FORBIDDEN_PATTERNS:
        if pat in low:
            errors.append(f"forbidden log pattern '{pat}'")

    if "Post phase completed successfully." not in log:
        errors.append("missing 'Post phase completed successfully.'")

    if phase == "warm-clean":
        if "cache-hit=true" not in low or "exact-match=true" not in low:
            errors.append("warm-clean missing cache-hit=true / exact-match=true")
    elif phase == "warm-incremental":
        expected_seed = f"{run_prefix}-{bench}-seed"
        expected_build = f"build-{expected_seed}"
        found = False
        for line in log.splitlines():
            if "restored-key=" not in line:
                continue
            restored = line.split("restored-key=", 1)[1].strip().split()[0]
            keys = [k.strip() for k in restored.split(",") if k.strip()]
            if expected_seed in keys or expected_build in keys:
                found = True
                break
        if not found:
            errors.append(
                f"warm-incremental missing restored-key containing '{expected_seed}' or '{expected_build}'"
            )

    return errors


def fetch_run_jobs(repo: str, run_id: str) -> list[dict]:
    raw = subprocess.check_output(
        [
            "gh",
            "api",
            "--paginate",
            "--slurp",
            f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=100",
        ],
        text=True,
    )
    pages = json.loads(raw)
    jobs: list[dict] = []
    for page in pages:
        if isinstance(page, dict):
            jobs.extend(page.get("jobs") or [])
    return jobs


def fetch_job_log(repo: str, job_id: int, retries: int = 5, sleep_secs: float = 3.0) -> str:
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            return subprocess.check_output(
                ["gh", "api", f"repos/{repo}/actions/jobs/{job_id}/logs"],
                text=True,
                errors="ignore",
                stderr=subprocess.STDOUT,
            )
        except subprocess.CalledProcessError as exc:
            last_err = exc
            if attempt + 1 < retries:
                time.sleep(sleep_secs)
    raise RuntimeError(f"Failed to fetch log for job {job_id} after {retries} attempts: {last_err}")


def verify_run(
    *,
    jobs: list[dict],
    expected_version: str,
    run_prefix: str,
    log_fetcher,
) -> tuple[bool, list[dict]]:
    matched = match_expected_jobs(jobs)
    results: list[dict] = []
    all_ok = True

    for bench in BENCHMARKS:
        for phase in PHASES:
            job = matched.get((bench, phase))
            if job is None:
                all_ok = False
                results.append(
                    {
                        "bench": bench,
                        "phase": phase,
                        "duration_s": 0.0,
                        "conclusion": "missing",
                        "errors": ["job not found in run"],
                    }
                )
                continue

            conclusion = str(job.get("conclusion") or "unknown")
            duration_s = parse_duration_secs(job.get("started_at"), job.get("completed_at"))
            errors: list[str] = []
            if conclusion != "success":
                errors.append(f"conclusion={conclusion}")
            try:
                log = log_fetcher(int(job["id"]))
                errors.extend(
                    verify_job_log(
                        bench=bench,
                        phase=phase,
                        expected_version=expected_version,
                        run_prefix=run_prefix,
                        log=log,
                    )
                )
            except Exception as exc:
                errors.append(f"log_fetch_failed: {exc}")

            if errors:
                all_ok = False
            results.append(
                {
                    "bench": bench,
                    "phase": phase,
                    "duration_s": duration_s,
                    "conclusion": conclusion,
                    "errors": errors,
                }
            )

    return all_ok, results


def render_summary(expected_version: str, run_prefix: str, all_ok: bool, results: list[dict]) -> str:
    status = "PASS" if all_ok else "FAIL"
    lines = [
        f"## Canary Qualification ({expected_version}) — {status}",
        "",
        f"Run prefix: `{run_prefix}`",
        "",
        "| Ecosystem | Phase | Duration | Conclusion | Checks |",
        "| :--- | :--- | ---: | :--- | :--- |",
    ]
    for row in results:
        checks = "ok" if not row["errors"] else "; ".join(row["errors"])
        lines.append(
            f"| `{row['bench']}` | `{row['phase']}` | {row['duration_s']:.1f}s | `{row['conclusion']}` | {checks} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify canary-qualify workflow run logs.")
    parser.add_argument("--repo", required=True, help="GitHub repository owner/name")
    parser.add_argument("--run-id", required=True, help="Workflow run ID")
    parser.add_argument("--expected-version", required=True, help="Expected warmstashd tag (vX.Y.Z)")
    parser.add_argument("--run-prefix", required=True, help="Cache key prefix for this qualification run")
    parser.add_argument(
        "--summary-file",
        default=os.environ.get("GITHUB_STEP_SUMMARY", ""),
        help="Optional Markdown summary file (defaults to $GITHUB_STEP_SUMMARY)",
    )
    args = parser.parse_args()

    jobs = fetch_run_jobs(args.repo, args.run_id)
    all_ok, results = verify_run(
        jobs=jobs,
        expected_version=args.expected_version,
        run_prefix=args.run_prefix,
        log_fetcher=lambda jid: fetch_job_log(args.repo, jid),
    )
    summary = render_summary(args.expected_version, args.run_prefix, all_ok, results)
    print(summary)
    if args.summary_file:
        with open(args.summary_file, "a", encoding="utf-8") as fh:
            fh.write(summary)

    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
