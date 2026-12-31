#!/usr/bin/env python3
"""Orchestrate 3-way apples-to-apples GitHub Actions benchmarks pinned to a single CPU SKU."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime

from xray_artifacts import extract_hw_summary, fetch_xray_report


DEFAULT_REPO = "warmstash/testing-faster-github-action-cache"
ROLES = ("stock", "tuned", "warmstash")
ROLE_FLAGS = {
    "stock": "run_baseline_stock",
    "tuned": "run_baseline_tuned",
    "warmstash": "run_warmstash",
}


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


def dur_secs(started: str | None, completed: str | None) -> float:
    if not started or not completed:
        return 0.0
    st = datetime.fromisoformat(started.replace("Z", "+00:00"))
    co = datetime.fromisoformat(completed.replace("Z", "+00:00"))
    return max(0.0, (co - st).total_seconds())


def run_gh(args: list[str], retries: int = 3) -> str:
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            return subprocess.check_output(["gh", *args], text=True, stderr=subprocess.STDOUT)
        except subprocess.CalledProcessError as exc:
            last_err = exc
            if attempt + 1 < retries:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"gh {' '.join(args)} failed: {last_err}")


def list_workflow_run_ids(repo: str, workflow: str) -> set[int]:
    out = run_gh([
        "run",
        "list",
        "-R",
        repo,
        "--workflow",
        workflow,
        "--limit",
        "20",
        "--json",
        "databaseId",
    ])
    return {int(row["databaseId"]) for row in json.loads(out)}


def dispatch_arms(
    repo: str,
    workflow: str,
    arms: list[str],
    wf_phase: str,
    cache_key: str,
    restore_prefix: str,
    target_cpu: str,
    extra_inputs: list[str] | None = None,
) -> int:
    before_ids = list_workflow_run_ids(repo, workflow)
    cmd = [
        "workflow",
        "run",
        workflow,
        "-R",
        repo,
        "-f",
        f"phase={wf_phase}",
        "-f",
        f"cache_key={cache_key}",
        "-f",
        f"restore_prefix={restore_prefix}",
        "-f",
        f"target_cpu={target_cpu}",
    ]
    for kv in extra_inputs or []:
        cmd.extend(["-f", kv])
    arm_set = set(arms)
    for role, flag in ROLE_FLAGS.items():
        cmd.extend(["-f", f"{flag}={'true' if role in arm_set else 'false'}"])
    run_gh(cmd)

    deadline = time.time() + 60.0
    while time.time() < deadline:
        after_ids = list_workflow_run_ids(repo, workflow)
        diff = sorted(after_ids - before_ids)
        if diff:
            return diff[-1]
        time.sleep(2.0)
    raise RuntimeError(f"Timed out waiting for newly dispatched run ID on {workflow}")


def fetch_run_jobs(repo: str, run_id: int) -> list[dict]:
    raw = run_gh(["api", f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=30"])
    return json.loads(raw).get("jobs", [])


def fetch_job_log(repo: str, job_id: int) -> str:
    raw = subprocess.check_output(
        ["gh", "api", f"repos/{repo}/actions/jobs/{job_id}/logs"],
        text=True,
        errors="ignore",
    )
    return raw


def parse_hw(log: str) -> tuple[str, str]:
    cpu = "unknown"
    disk = "unknown"
    for line in log.splitlines():
        body = line.split(" ", 1)[-1] if " " in line else line
        if body.startswith("BENCH_CPU_MODEL=") and "${" not in body:
            cpu = body.split("=", 1)[1].strip()
        elif body.startswith("BENCH_ROOT_DISK=") and "${" not in body:
            disk = body.split("=", 1)[1].strip()
        elif body.startswith("xray: ") and " vCPU," in body and "· / on " in body:
            m_xr = re.match(
                r"^xray:\s+(.+?)\s+\(\d+\s+vCPU,\s+[^)]+\)\s+·\s+/\s+on\s+(\S+)",
                body,
            )
            if m_xr:
                if cpu == "unknown":
                    cpu = m_xr.group(1).strip()
                if disk == "unknown":
                    disk = m_xr.group(2).strip()
        elif "CPU SKU mismatch: got '" in body and cpu == "unknown":
            m_mis = re.search(r"CPU SKU mismatch: got '([^']+)'", body)
            if m_mis:
                cpu = m_mis.group(1).strip()
    if cpu == "unknown":
        m = re.search(r"Model name:\s+(.+)", log)
        if m:
            cpu = m.group(1).strip()
    if disk == "unknown":
        d2 = re.search(r"DISK 0->1 [^\[]+\[([^\]]+)\]", log)
        if d2:
            disk = d2.group(1).strip()
    return cpu, disk


def validate_matched_job(
    repo: str,
    run_id: int,
    arm: str,
    phase: str,
    prefix: str,
    target_cpu: str,
    log: str,
) -> tuple[str, str]:
    xray_report = fetch_xray_report(repo, run_id, arm)
    if xray_report:
        hw = extract_hw_summary(xray_report)
        cpu, disk = hw["cpu"], hw["disk"]
        annotations = xray_report.get("annotations") or {}
    else:
        cpu, disk = parse_hw(log)
        annotations = {}

    if target_cpu not in cpu:
        raise RuntimeError(f"Expected CPU '{target_cpu}' in {arm}/{phase}, got '{cpu}'")

    if arm == "warmstash":
        for line in log.splitlines():
            low = line.lower()
            if "commit warning:" in low or "##[warning]commit warning" in low:
                raise RuntimeError(f"WarmStash commit warning in {phase}: {line.strip()}")
        if annotations and "cache_hit" in annotations:
            cache_hit = str(annotations.get("cache_hit", "")).lower()
            exact_match = str(annotations.get("exact_match", "")).lower()
            restored_key = str(annotations.get("restored_key", ""))
            if phase in ("warm-clean", "warm-repeat"):
                if cache_hit != "true" or exact_match != "true":
                    raise RuntimeError(
                        f"WarmStash {phase} missing cache_hit=true/exact_match=true in xray annotations (got {annotations})"
                    )
            elif phase == "warm-incremental":
                expected = f"{prefix}seed"
                parts = [k.strip() for k in restored_key.split(",") if k.strip()]
                if expected not in parts and f"build-{expected}" not in parts:
                    raise RuntimeError(
                        f"WarmStash {phase} expected restored_key containing '{expected}' or 'build-{expected}', got '{restored_key}'"
                    )
        else:
            if phase in ("warm-clean", "warm-repeat"):
                if "cache-hit=true" not in log or "exact-match=true" not in log:
                    raise RuntimeError(
                        f"WarmStash {phase} missing cache-hit=true/exact-match=true for prefix {prefix}"
                    )
            elif phase == "warm-incremental":
                expected = f"restored-key={prefix}seed"
                if expected not in log and f"build-{prefix}seed" not in log:
                    raise RuntimeError(f"WarmStash {phase} missing '{expected}' or 'build-{prefix}seed'")
        if phase in ("cold", "warm-incremental"):
            if "Post phase completed successfully." not in log:
                raise RuntimeError(f"WarmStash {phase} did not confirm post phase commit completion")

    return cpu, disk


def run_phase(
    repo: str,
    workflow: str,
    phase: str,
    prefix: str,
    target_cpu: str,
    max_attempts: int,
    arms: list[str] | None = None,
    adopted_runs: list[int] | None = None,
    extra_inputs: list[str] | None = None,
) -> dict[str, dict]:
    active_arms = list(arms) if arms else list(ROLES)
    wf_phase = "warm-clean" if phase == "warm-repeat" else phase
    cache_key = f"{prefix}inc1" if phase == "warm-incremental" else f"{prefix}seed"

    matched_done: dict[str, dict] = {}
    in_flight: dict[str, int] = {}
    attempts = {role: 0 for role in active_arms}

    print(f"[{workflow}] === Phase {phase} (key={cache_key}, arms={active_arms}, target='{target_cpu}') ===", flush=True)
    for rid in adopted_runs or []:
        for job in fetch_run_jobs(repo, rid):
            arm = classify_job(job.get("name", ""))
            if not arm or arm not in active_arms or arm in matched_done:
                continue
            status = job.get("status")
            conclusion = job.get("conclusion")
            if status != "completed" or conclusion == "success":
                in_flight[arm] = rid
                attempts[arm] = max(attempts[arm], 1)
                print(
                    f"[{workflow}] Adopted {phase}/{arm} from run {rid} (status={status}, conclusion={conclusion})",
                    flush=True,
                )

    while len(matched_done) < len(active_arms):
        needed = [r for r in active_arms if r not in matched_done and r not in in_flight]
        if needed:
            for r in needed:
                attempts[r] += 1
                if attempts[r] > max_attempts:
                    raise RuntimeError(
                        f"[{workflow}] Phase {phase} exceeded max_attempts={max_attempts} for arm '{r}'"
                    )
            run_id = dispatch_arms(
                repo, workflow, needed, wf_phase, cache_key, prefix, target_cpu, extra_inputs
            )
            print(
                f"[{workflow}] Dispatched {phase} run {run_id} for {needed} (attempts={ {r: attempts[r] for r in needed} })",
                flush=True,
            )
            for r in needed:
                in_flight[r] = run_id

        time.sleep(10.0)
        active_run_ids = sorted(set(in_flight.values()))
        jobs_by_run = {rid: fetch_run_jobs(repo, rid) for rid in active_run_ids}

        for arm in list(in_flight.keys()):
            rid = in_flight[arm]
            arm_jobs = [j for j in jobs_by_run[rid] if classify_job(j.get("name", "")) == arm]
            if not arm_jobs:
                continue
            job = arm_jobs[0]
            if job.get("status") != "completed":
                continue

            in_flight.pop(arm)
            jid = int(job["id"])
            steps = job.get("steps", [])
            gate_step = next((s for s in steps if s.get("name") == "CPU SKU Gate"), None)
            if gate_step and gate_step.get("conclusion") == "failure":
                log = fetch_job_log(repo, jid)
                cpu, _ = parse_hw(log)
                print(
                    f"[{workflow}] {phase}/{arm} run {rid} CPU mismatch ('{cpu}'); re-queuing arm.",
                    flush=True,
                )
                continue

            if job.get("conclusion") != "success":
                failed = [s.get("name") for s in steps if s.get("conclusion") == "failure"]
                raise RuntimeError(
                    f"[{workflow}] {phase}/{arm} failed (run {rid}, job {jid}, steps={failed}): {job.get('html_url')}"
                )

            log = fetch_job_log(repo, jid)
            cpu, disk = validate_matched_job(repo, rid, arm, phase, prefix, target_cpu, log)
            duration_s = dur_secs(job.get("started_at"), job.get("completed_at"))
            matched_done[arm] = {
                "run_id": rid,
                "job_id": jid,
                "cpu": cpu,
                "disk": disk,
                "duration_s": duration_s,
            }
            print(
                f"[{workflow}] {phase}/{arm} MATCHED {cpu} (disk={disk}) in {duration_s:.1f}s (run {rid}, job {jid})",
                flush=True,
            )

    return matched_done


def save_manifest(path: str, data: dict) -> None:
    if not path:
        return
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run 3-way GitHub Actions benchmarks on identical CPU SKUs."
    )
    parser.add_argument("--repo", default=DEFAULT_REPO, help="GitHub repository owner/name")
    parser.add_argument("--workflow", required=True, help="Workflow filename under .github/workflows/")
    parser.add_argument(
        "--target-cpu",
        default="Intel(R) Xeon(R) 6975P-C",
        help="Required substring of `lscpu` Model name",
    )
    parser.add_argument("--prefix", required=True, help="Cache key & restore prefix (e.g. bench-cpp-a2a1-)")
    parser.add_argument(
        "--phases",
        nargs="+",
        default=["cold", "warm-clean", "warm-repeat", "warm-incremental"],
        choices=["cold", "warm-clean", "warm-repeat", "warm-incremental"],
        help="Ordered phases to run",
    )
    parser.add_argument(
        "--arms",
        nargs="+",
        default=list(ROLES),
        choices=list(ROLES),
        help="Benchmark arms to run (default: stock tuned warmstash)",
    )
    parser.add_argument(
        "--skip-compare",
        action="store_true",
        help="Skip invoking compare_runs.py after phases finish",
    )
    parser.add_argument("--max-attempts", type=int, default=12, help="Max dispatch attempts per arm per phase")
    parser.add_argument(
        "--adopt",
        action="append",
        default=[],
        help="Optional phase=id1,id2,... list of in-flight/completed runs to adopt",
    )
    parser.add_argument(
        "--extra-input",
        action="append",
        default=[],
        help="Optional KEY=VALUE workflow input forwarded via -f KEY=VALUE",
    )
    parser.add_argument("--title", default="", help="Optional compare_runs.py report title")
    parser.add_argument("--out", default="", help="Optional markdown report path")
    parser.add_argument("--manifest", default="", help="Optional JSON manifest output path")
    args = parser.parse_args()
    active_arms = list(dict.fromkeys(args.arms))

    adopt_map: dict[str, list[int]] = {}
    for item in args.adopt:
        if "=" in item:
            p, rids = item.split("=", 1)
            adopt_map[p.strip()] = [int(x.strip()) for x in rids.split(",") if x.strip()]

    manifest: dict = {
        "repo": args.repo,
        "workflow": args.workflow,
        "target_cpu": args.target_cpu,
        "prefix": args.prefix,
        "arms": active_arms,
        "phases": {},
    }

    for phase in args.phases:
        matched = run_phase(
            args.repo,
            args.workflow,
            phase,
            args.prefix,
            args.target_cpu,
            args.max_attempts,
            active_arms,
            adopt_map.get(phase),
            args.extra_input,
        )
        manifest["phases"][phase] = matched
        save_manifest(args.manifest, manifest)

    if args.skip_compare:
        return 0

    phase_flag_map = {
        "cold": "--cold",
        "warm-clean": "--warm-clean",
        "warm-repeat": "--warm-repeat",
        "warm-incremental": "--warm-incremental",
    }
    compare_cmd = [
        sys.executable,
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "compare_runs.py"),
        "--repo",
        args.repo,
    ]
    for phase in args.phases:
        spec = ",".join(
            f"{role}={manifest['phases'][phase][role]['run_id']}" for role in active_arms
        )
        compare_cmd.extend([phase_flag_map[phase], spec])
    if args.title:
        compare_cmd.extend(["--title", args.title])
    if args.out:
        compare_cmd.extend(["--out", args.out])

    subprocess.check_call(compare_cmd)
    return 0


if __name__ == "__main__":
    sys.exit(main())
