#!/usr/bin/env python3
"""Unit tests for scripts/verify_canary_run.py."""

from __future__ import annotations

import email.message
import io
import unittest
import urllib.error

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

    def test_parse_next_link_validation(self) -> None:
        self.assertEqual(
            vcr.parse_next_link(
                '<https://api.github.com/repos/o/r/actions/runs/1/jobs?per_page=100&page=2>; rel="next", '
                '<https://api.github.com/repos/o/r/actions/runs/1/jobs?per_page=100&page=3>; rel="last"'
            ),
            "https://api.github.com/repos/o/r/actions/runs/1/jobs?per_page=100&page=2",
        )
        self.assertIsNone(
            vcr.parse_next_link(
                '<https://api.github.com/repos/o/r/actions/runs/1/jobs?per_page=100&page=3>; rel="last"'
            )
        )
        self.assertIsNone(
            vcr.parse_next_link('<https://evil.example/repos/o/r/jobs?page=2>; rel="next"')
        )
        self.assertIsNone(vcr.parse_next_link(None))

    def test_fetch_job_log_redirect_strips_auth_header(self) -> None:
        seen_api_reqs = []
        seen_blob_reqs = []
        blob_url = "https://productionresultssa4.blob.core.windows.net/actions-results/log.txt?sig=secret"

        class FakeApiOpener:
            def open(self, req, timeout=30):  # noqa: ARG002
                seen_api_reqs.append(req)
                headers = email.message.Message()
                headers["Location"] = blob_url
                raise urllib.error.HTTPError(
                    req.full_url, 302, "Found", headers, io.BytesIO(b"")
                )

        class FakeBlobResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b"Post phase completed successfully.\n"

        def fake_blob_urlopen(req, timeout=60):  # noqa: ARG002
            seen_blob_reqs.append(req)
            return FakeBlobResponse()

        log = vcr.fetch_job_log(
            "warmstash/testing-faster-github-action-cache",
            12345,
            token="ghs_supersecret",
            sleep_secs=0,
            api_opener=FakeApiOpener(),
            blob_urlopen=fake_blob_urlopen,
        )
        self.assertEqual(log, "Post phase completed successfully.\n")
        self.assertEqual(len(seen_api_reqs), 1)
        self.assertEqual(seen_api_reqs[0].get_header("Authorization"), "Bearer ghs_supersecret")
        self.assertEqual(len(seen_blob_reqs), 1)
        self.assertEqual(seen_blob_reqs[0].full_url, blob_url)
        self.assertFalse(seen_blob_reqs[0].has_header("Authorization"))
        self.assertFalse(seen_blob_reqs[0].has_header("X-github-api-version"))

    def test_fetch_job_log_403_fails_fast_without_leaking_token(self) -> None:
        attempts = 0
        token = "ghs_do_not_leak"

        class FakeApiOpener:
            def open(self, req, timeout=30):  # noqa: ARG002
                nonlocal attempts
                attempts += 1
                raise urllib.error.HTTPError(
                    req.full_url,
                    403,
                    "Forbidden",
                    email.message.Message(),
                    io.BytesIO(b'{"message":"Resource not accessible by integration"}'),
                )

        with self.assertRaises(RuntimeError) as ctx:
            vcr.fetch_job_log(
                "warmstash/testing-faster-github-action-cache",
                99,
                token=token,
                retries=5,
                sleep_secs=0,
                api_opener=FakeApiOpener(),
            )
        self.assertEqual(attempts, 1)
        msg = str(ctx.exception)
        self.assertIn("HTTP 403 from github-api", msg)
        self.assertIn("Resource not accessible by integration", msg)
        self.assertNotIn(token, msg)

    def test_fetch_job_log_retries_transient_404(self) -> None:
        attempts = 0
        blob_url = "https://productionresultssa4.blob.core.windows.net/actions-results/log.txt"

        class FakeApiOpener:
            def open(self, req, timeout=30):  # noqa: ARG002
                nonlocal attempts
                attempts += 1
                if attempts == 1:
                    raise urllib.error.HTTPError(
                        req.full_url,
                        404,
                        "Not Found",
                        email.message.Message(),
                        io.BytesIO(b"BlobNotFound"),
                    )
                headers = email.message.Message()
                headers["Location"] = blob_url
                raise urllib.error.HTTPError(
                    req.full_url, 302, "Found", headers, io.BytesIO(b"")
                )

        class FakeBlobResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b"ok-on-retry"

        log = vcr.fetch_job_log(
            "warmstash/testing-faster-github-action-cache",
            77,
            token="ghs_tok",
            retries=3,
            sleep_secs=0,
            api_opener=FakeApiOpener(),
            blob_urlopen=lambda req, timeout=60: FakeBlobResponse(),
        )
        self.assertEqual(attempts, 2)
        self.assertEqual(log, "ok-on-retry")


if __name__ == "__main__":
    unittest.main()
