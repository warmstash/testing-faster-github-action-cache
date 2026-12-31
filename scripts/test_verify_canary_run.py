#!/usr/bin/env python3
"""Unit tests for scripts/verify_canary_run.py."""

from __future__ import annotations

import unittest

import verify_canary_run as vcr


def _sample_log(
    *,
    version: str = "v0.1.47",
    daemon_state: bool = False,
    extra: str = "",
    phase: str = "cold",
    prefix: str = "cq-v0-1-47-123",
    bench: str = "tauri",
    include_post: bool = True,
    restored_key: str | None = None,
) -> str:
    lines = []
    if daemon_state:
        lines.append(f'STATE_WARMSTASH_TELEMETRY: {{"daemonVersion":"{version}"}}')
    else:
        lines.append(f"Installed /opt/hostedtoolcache/warmstashd/{version}/linux-x64/warmstashd")
    if phase == "warm-clean":
        lines.append("warmstash cache-hit=true exact-match=true restored-key=seed")
    elif phase == "warm-incremental":
        rk = restored_key if restored_key is not None else f"{prefix}-{bench}-seed"
        lines.append(f"warmstash cache-hit=false exact-match=false restored-key={rk}")
    if extra:
        lines.append(extra)
    if include_post:
        lines.append("Post phase completed successfully.")
    return "\n".join(lines)


class VerifyCanaryRunTest(unittest.TestCase):
    def test_valid_logs_pass_for_all_phases(self) -> None:
        self.assertEqual(
            vcr.verify_job_log(
                bench="tauri",
                phase="cold",
                expected_version="v0.1.47",
                run_prefix="cq-v0-1-47-123",
                log=_sample_log(phase="cold"),
            ),
            [],
        )
        self.assertEqual(
            vcr.verify_job_log(
                bench="shadcn",
                phase="warm-clean",
                expected_version="v0.1.47",
                run_prefix="cq-v0-1-47-123",
                log=_sample_log(phase="warm-clean", daemon_state=True, bench="shadcn"),
            ),
            [],
        )
        self.assertEqual(
            vcr.verify_job_log(
                bench="shadcn",
                phase="warm-incremental",
                expected_version="v0.1.47",
                run_prefix="cq-v0-1-47-123",
                log=_sample_log(
                    phase="warm-incremental",
                    bench="shadcn",
                    restored_key="deps-cq-v0-1-47-123-shadcn-seed,build-cq-v0-1-47-123-shadcn-seed",
                ),
            ),
            [],
        )

    def test_bare_daemon_version_matches(self) -> None:
        log = (
            'STATE_WARMSTASH_TELEMETRY: {"daemonVersion":"0.1.47"}\n'
            "Post phase completed successfully.\n"
        )
        self.assertEqual(
            vcr.verify_job_log(
                bench="uv",
                phase="cold",
                expected_version="v0.1.47",
                run_prefix="cq-v0-1-47-123",
                log=log,
            ),
            [],
        )

    def test_detects_wrong_version_warning_and_missing_post(self) -> None:
        errs = vcr.verify_job_log(
            bench="tauri",
            phase="cold",
            expected_version="v0.1.47",
            run_prefix="cq-v0-1-47-123",
            log=_sample_log(
                version="v0.1.44",
                extra="##[warning]Commit warning: timeout",
                include_post=False,
            ),
        )
        self.assertTrue(any("missing expected daemon version" in e for e in errs))
        self.assertTrue(any("commit warning:" in e for e in errs))
        self.assertTrue(any("Post phase completed successfully." in e for e in errs))

    def test_detects_missing_job_and_failure_conclusion(self) -> None:
        jobs = []
        logs: dict[int, str] = {}
        jid = 1
        for bench in vcr.BENCHMARKS:
            for phase in vcr.PHASES:
                if bench == "terraform" and phase == "warm-incremental":
                    continue
                conclusion = "failure" if (bench == "gradle" and phase == "warm-clean") else "success"
                jobs.append(
                    {
                        "id": jid,
                        "name": f"{bench}-{phase} / WarmStash (warmstash/cache@v1)",
                        "conclusion": conclusion,
                        "started_at": "2026-12-31T00:00:00Z",
                        "completed_at": "2026-12-31T00:01:00Z",
                    }
                )
                logs[jid] = _sample_log(phase=phase, bench=bench, prefix="cq-v0-1-47-123")
                jid += 1

        all_ok, results = vcr.verify_run(
            jobs=jobs,
            expected_version="v0.1.47",
            run_prefix="cq-v0-1-47-123",
            log_fetcher=lambda job_id: logs[job_id],
        )
        self.assertFalse(all_ok)
        self.assertEqual(len(results), 24)
        missing = [r for r in results if r["bench"] == "terraform" and r["phase"] == "warm-incremental"][0]
        self.assertEqual(missing["conclusion"], "missing")
        failed = [r for r in results if r["bench"] == "gradle" and r["phase"] == "warm-clean"][0]
        self.assertEqual(failed["conclusion"], "failure")
        self.assertTrue(any("conclusion=failure" in e for e in failed["errors"]))


if __name__ == "__main__":
    unittest.main()
