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
import urllib.error
import urllib.request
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
NEXT_LINK_RE = re.compile(r'<([^>]+)>;\s*rel="next"')
GITHUB_API_PREFIX = "https://api.github.com/"
USER_AGENT = "warmstash-canary-verifier"


def resolve_github_token() -> str:
    token = (os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or "").strip()
    if token:
        return token
    try:
        token = subprocess.check_output(["gh", "auth", "token"], text=True).strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise RuntimeError(
            "No GitHub token available in GH_TOKEN, GITHUB_TOKEN, or 'gh auth token'"
        ) from exc
    if not token:
        raise RuntimeError(
            "No GitHub token available in GH_TOKEN, GITHUB_TOKEN, or 'gh auth token'"
        )
    return token


def _github_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": USER_AGENT,
    }


def parse_next_link(link_header: str | None) -> str | None:
    if not link_header:
        return None
    m = NEXT_LINK_RE.search(link_header)
    if not m:
        return None
    url = m.group(1)
    if not url.startswith(GITHUB_API_PREFIX):
        return None
    return url


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ARG002
        return None


def _format_http_error(stage: str, exc: urllib.error.HTTPError) -> str:
    snippet = ""
    try:
        raw = exc.read(400)
        if isinstance(raw, bytes):
            snippet = raw.decode("utf-8", errors="replace")
        elif raw:
            snippet = str(raw)
    except Exception:
        snippet = ""
    finally:
        try:
            exc.close()
        except Exception:
            pass
    snippet = " ".join(snippet.split()).replace("|", "/")
    if snippet:
        return f"HTTP {exc.code} from {stage}: {snippet}"
    return f"HTTP {exc.code} from {stage}"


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


def fetch_run_jobs(
    repo: str,
    run_id: str,
    token: str | None = None,
    urlopen=urllib.request.urlopen,
) -> list[dict]:
    auth_token = token or resolve_github_token()
    url: str | None = f"{GITHUB_API_PREFIX}repos/{repo}/actions/runs/{run_id}/jobs?per_page=100"
    jobs: list[dict] = []
    while url is not None:
        req = urllib.request.Request(url, headers=_github_headers(auth_token))
        try:
            with urlopen(req, timeout=30) as resp:
                page = json.loads(resp.read().decode("utf-8", errors="replace"))
                link_header = resp.headers.get("Link") if resp.headers else None
        except urllib.error.HTTPError as exc:
            raise RuntimeError(_format_http_error("github-api-jobs", exc)) from exc
        if isinstance(page, dict):
            jobs.extend(page.get("jobs") or [])
        url = parse_next_link(link_header)
    return jobs


def fetch_job_log(
    repo: str,
    job_id: int,
    token: str | None = None,
    retries: int = 5,
    sleep_secs: float = 3.0,
    api_opener=None,
    blob_urlopen=urllib.request.urlopen,
) -> str:
    auth_token = token or resolve_github_token()
    opener = api_opener or urllib.request.build_opener(_NoRedirect())
    api_url = f"{GITHUB_API_PREFIX}repos/{repo}/actions/jobs/{job_id}/logs"
    last_err = "unknown error"

    for attempt in range(retries):
        location: str | None = None
        req = urllib.request.Request(api_url, headers=_github_headers(auth_token))
        try:
            with opener.open(req, timeout=30) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            if exc.code in (301, 302, 303, 307, 308):
                location = exc.headers.get("Location") if exc.headers else None
                try:
                    exc.close()
                except Exception:
                    pass
                if not location:
                    raise RuntimeError(
                        f"HTTP {exc.code} from github-api without Location header"
                    ) from exc
            elif exc.code in (401, 403):
                raise RuntimeError(
                    f"Failed to fetch log for job {job_id}: {_format_http_error('github-api', exc)}"
                ) from exc
            else:
                last_err = _format_http_error("github-api", exc)
                if attempt + 1 < retries and sleep_secs > 0:
                    time.sleep(sleep_secs)
                continue
        except urllib.error.URLError as exc:
            last_err = f"network error from github-api: {exc.reason}"
            if attempt + 1 < retries and sleep_secs > 0:
                time.sleep(sleep_secs)
            continue

        # Redirected blob download — never forward GitHub Authorization headers.
        blob_req = urllib.request.Request(location, headers={"User-Agent": USER_AGENT})
        try:
            with blob_urlopen(blob_req, timeout=60) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise RuntimeError(
                    f"Failed to fetch log for job {job_id}: {_format_http_error('log-blob', exc)}"
                ) from exc
            last_err = _format_http_error("log-blob", exc)
            if attempt + 1 < retries and sleep_secs > 0:
                time.sleep(sleep_secs)
        except urllib.error.URLError as exc:
            last_err = f"network error from log-blob: {exc.reason}"
            if attempt + 1 < retries and sleep_secs > 0:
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

    token = resolve_github_token()
    jobs = fetch_run_jobs(args.repo, args.run_id, token=token)
    all_ok, results = verify_run(
        jobs=jobs,
        expected_version=args.expected_version,
        run_prefix=args.run_prefix,
        log_fetcher=lambda jid: fetch_job_log(args.repo, jid, token=token),
    )
    summary = render_summary(args.expected_version, args.run_prefix, all_ok, results)
    print(summary)
    if args.summary_file:
        with open(args.summary_file, "a", encoding="utf-8") as fh:
            fh.write(summary)

    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
