# Real-World GitHub Actions Cache Benchmarks (`testing-faster-github-action-cache`)

This repository benchmarks standard GitHub Actions caching vs. **Taut** (`composefs` + `EROFS` + `OverlayFS` backed by Cloudflare Workers + R2) on real open-source CI workloads.

## Configured Control Plane & Runner Binary

- **Default Taut Server (`TAUT_SERVER_URL` repo variable):** `https://taut-server.taut-sh.workers.dev`
- **Authentication:** GitHub Actions OIDC (`permissions: id-token: write`, audience `taut.sh`), restricted to `taut-sh` repositories (`TAUT_ALLOWED_OWNER_IDS = "364883158"`).
- **Vendored Action:** [`.github/actions/taut`](.github/actions/taut/action.yml)
- **`tautd` Binary Distribution:** Downloaded via `TAUT_GITHUB_RELEASES_URL` (`https://github.com/taut-sh/testing-faster-github-action-cache/releases`) with SHA-256 verification.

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
