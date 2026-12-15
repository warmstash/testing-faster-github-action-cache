# Real-World GitHub Actions Cache Benchmarks (`testing-faster-github-action-cache`)

This repository benchmarks standard GitHub Actions caching vs. **Taut** (`composefs` + `EROFS` + `OverlayFS` backed by Cloudflare Workers + R2) on real open-source CI workloads.

## Configured Control Plane & Runner Binary

- **Default Taut Server (`TAUT_SERVER_URL` repo variable):** `https://taut-server.taut-sh.workers.dev`
- **Authentication:** GitHub Actions OIDC (`permissions: id-token: write`, audience `taut.sh`), restricted to `taut-sh` repositories (`TAUT_ALLOWED_OWNER_IDS = "364883158"`).
- **Vendored Action:** [`.github/actions/taut`](.github/actions/taut/action.yml)
- **`tautd` Binary Distribution:** Primary download from `taut-server`'s R2-backed `/v1/binaries/tautd/...` endpoint (`TAUT_PREFER_SERVER_BINARY=1` automatically when `vars.TAUT_BINARY_CDN_URL` is unset), with `TAUT_GITHUB_RELEASES_URL` (`https://github.com/taut-sh/testing-faster-github-action-cache/releases`) as a public fallback, and strict SHA-256 verification.

## Migrating to a Custom Domain (Later)

Once you acquire a custom domain and add it to Cloudflare DNS:

1. Attach custom domain `cache.<domain>` to the `taut-server` Worker (this activates the Cloudflare Workers Cache API automatically) and update the `TAUT_SERVER_URL` repository/organization Actions variable from `https://taut-server.taut-sh.workers.dev` to `https://cache.<domain>` (and optionally update the hardcoded fallback URL in the three workflow files).
2. Attach custom domain `releases.<domain>` to the `taut-binaries` R2 bucket (keep `r2.dev` disabled) and add repository/organization Actions variable `TAUT_BINARY_CDN_URL=https://releases.<domain>`. All three workflows automatically switch `TAUT_PREFER_SERVER_BINARY` from `1` to `0`, routing runners directly to Cloudflare's edge CDN with zero Worker invocations.
3. Verify both endpoints with `GET` requests (not `HEAD`):
   ```bash
   curl -fsS -D - -o /dev/null https://cache.<domain>/v1/health
   curl -fsS -D - -o /dev/null https://releases.<domain>/latest/tautd-linux-x64.zst
   ```
   Confirm `HTTP/2 200` on both and `cf-cache-status: HIT` on the second fetch to `releases.<domain>`.
4. See [`docs/specs/cloudflare-workers-builds.md`](https://github.com/taut-sh/monorepo/blob/main/docs/specs/cloudflare-workers-builds.md) in `taut-sh/monorepo` for the full Cloudflare + `build-tautd.yml` migration runbook.

## Benchmark Workflows (`ubuntu-24.04`)

1. **Rust (`tauri-apps/tauri`, `test-core`, `--all-features`):**
   - **Workflow:** [`.github/workflows/bench-tauri-linux.yml`](.github/workflows/bench-tauri-linux.yml)
   - **Baselines:** `Swatinem/rust-cache@v2` (stock + `git-restore-mtime`) vs. **Taut** (`backend-mode: composefs`)
2. **C++ (`ggml-org/llama.cpp`, CMake + Ninja + ccache):**
   - **Workflow:** [`.github/workflows/bench-cpp-llama.yml`](.github/workflows/bench-cpp-llama.yml)
   - **Baselines:** `actions/cache@v4` (`ccache` stock + `git-restore-mtime` tuned) vs. **Taut** (`backend-mode: composefs`)
3. **TypeScript (`shadcn-ui/ui`, pnpm + Turborepo + Next.js):**
   - **Workflow:** [`.github/workflows/bench-ts-shadcn.yml`](.github/workflows/bench-ts-shadcn.yml)
   - **Baselines:** `actions/cache@v4` (pnpm store stock + `git-restore-mtime` tuned) vs. **Taut** (`backend-mode: composefs`)

- **Step-by-step comparison tool:** [`scripts/compare_runs.py`](scripts/compare_runs.py)
