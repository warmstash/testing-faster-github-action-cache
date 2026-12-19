# Real-World GitHub Actions Cache Benchmarks (`testing-faster-github-action-cache`)

This repository runs 3-way GitHub Actions benchmarks on standard `ubuntu-24.04` runners comparing:

1. **Stock GitHub Cache:** Standard out-of-the-box caching (`Swatinem/rust-cache@v2`, `actions/cache@v4` pnpm store, or `actions/cache@v4` `ccache` directory).
2. **Tuned GitHub Cache:** Optimized `actions/cache@v4` / `Swatinem/rust-cache@v2` configuration that caches full build trees alongside full Git history and restores Git commit timestamps (`git-restore-mtime`) to avoid spurious timestamp invalidation.
3. **WarmStash (`warmstash/cache@v1`):** Zero-secret GitHub Actions caching using keyless OIDC authentication (`permissions: { contents: read, id-token: write }`) against `api.warmstash.com` (the built-in default of `warmstash/cache@v1`).

## Benchmark Workflows (`ubuntu-24.04`)

| Ecosystem | Upstream Repository | Workflow | Stock Baseline | Tuned Baseline | WarmStash |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Rust** | `tauri-apps/tauri` (`test-core`, `--all-features`) | [`.github/workflows/bench-tauri-linux.yml`](.github/workflows/bench-tauri-linux.yml) | `Swatinem/rust-cache@v2` | `Swatinem/rust-cache@v2` + `git-restore-mtime` | `warmstash/cache@v1` |
| **TypeScript** | `shadcn-ui/ui` (pnpm + Turborepo + Next.js) | [`.github/workflows/bench-ts-shadcn.yml`](.github/workflows/bench-ts-shadcn.yml) | `actions/cache@v4` (pnpm store) | `actions/cache@v4` (full deps + `.turbo` + `.next/cache`) + `git-restore-mtime` | `warmstash/cache@v1` |
| **C++** | `ggml-org/llama.cpp` (CMake + Ninja + `ccache`) | [`.github/workflows/bench-cpp-llama.yml`](.github/workflows/bench-cpp-llama.yml) | `actions/cache@v4` (`ccache` only) | `actions/cache@v4` (`ccache` + `build/`) + `git-restore-mtime` | `warmstash/cache@v1` |

Each job captures identical runner hardware/SKU metadata (`lscpu`, `free -h`, `df`), network byte counters, disk I/O counters, and per-step wall-clock timings.

## Latest Verified CPU-Matched Results (`Intel(R) Xeon(R) 6975P-C`, `ubuntu-24.04`)

Every comparison below pins standard GitHub-hosted `ubuntu-24.04` runners to `Intel(R) Xeon(R) 6975P-C` via `target_cpu`, reports consistent job wall time (`completed_at - started_at`), and lists Non-APT build time (`wall - apt`) where OS `apt-get` setup runs. Click any timing to open its exact GitHub Actions job log. WarmStash warm-clean runs use `warmstash/cache@v1` with `warmstashd v0.1.22`.

### Rust — `tauri-apps/tauri` (`bench-tauri-linux.yml`)

| Phase | WarmStash (Wall / Non-APT) | Tuned `rust-cache` + `mtime` | Stock `rust-cache` | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`103s` / `64s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50396399786/job/155487406930) | [`207s` / `170s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072321032/job/154370802514) | [`208s` / `169s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072321032/job/154370801351) | **2.02x wall / 2.64x non-apt vs Stock** (saves `1m 45s`) |
| **Warm Repeat #2** | [`111s` / `68s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50396891462/job/155489102716) | [`196s` / `154s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073246710/job/154374045044) | [`212s` / `169s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073128249/job/154373645838) | **1.91x wall / 2.49x non-apt vs Stock** (`Cargo 37s`, `Post 0s`) |
| **Warm Incremental PR** | [`173s` / `130s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50149111035/job/154641663866) | [`213s` / `166s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50074074723/job/154376971174) | [`247s` / `205s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50074251247/job/154377592518) | **1.43x vs Stock / 1.23x vs Tuned** (`v0.1.10`) |
| **Cold Seed** | [`397s` / `355s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50394966094/job/155482461172) | [`364s` / `335s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070851648/job/154365682623) | [`370s` / `329s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070851648/job/154365681940) | Incl. `33s` cold seed upload |

### TypeScript — `shadcn-ui/ui` (`bench-ts-shadcn.yml`, no OS `apt`)

| Phase | WarmStash | Tuned `actions/cache@v4` | Stock `actions/cache@v4` | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean** | [`270s` (`4m 30s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50382862305/job/155440045140) | [`296s` (`4m 56s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50178973167/job/154746547022) | [`516s` W1](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073595605/job/154375275043) / [`533s` W2](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50075430946/job/154381734177) | **1.91x–1.97x vs Stock / 1.10x (`-26s`) vs Tuned** |
| **Warm Incremental PR** | [`283s` (`4m 43s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50180904470/job/154753221553) | [`294s` (`4m 54s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50179977067/job/154750002444) | [`508s` (`8m 28s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50077359970/job/154388511380) | **1.80x vs Stock / `-11s` vs Tuned** (`v0.1.12`) |
| **Cold Seed** | [`519s` (`8m 39s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50328872893/job/155250957426) | [`521s` (`8m 41s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070915684/job/154365904290) | [`511s` (`8m 31s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070799582/job/154365494569) | `-2s` vs Tuned (`v0.1.19`) |

### C++ — `ggml-org/llama.cpp` (`bench-cpp-llama.yml`)

| Phase | WarmStash (Wall / Non-APT) | Tuned `ccache` + `build/` + `mtime` | Stock `ccache` | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean** | [`51s` / `16s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50382514022/job/155438815841) | [`73s` / `36s` W1](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072779583/job/154372421097) · [`63s` / `33s` W2](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073456274/job/154374781258) | [`70s` / `38s` W1](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072618024/job/154371847769) · [`71s` / `40s` W2](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073404747/job/154374599981) | **1.43x wall / 2.25x non-apt vs Tuned W1** (`1.33x / 2.16x` vs avg) |
| **Warm Incremental PR** | [`72s` / `39s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50150366659/job/154646150730) | [`93s` / `55s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50074120053/job/154377141077) | [`70s` / `38s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073768325/job/154375885041) | **1.29x wall / 1.41x non-apt vs Tuned** (`v0.1.10`) |
| **Cold Seed** | [`350s` / `319s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50321518849/job/155225354077) | [`371s` / `339s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070898603/job/154365842366) | [`356s` / `322s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070952858/job/154366035933) | `-21s` vs Tuned (`v0.1.16`) |

## Running a 4-Phase Benchmark Suite

Trigger each phase sequentially with a shared `restore_prefix` so warm runs resolve against the prior cold seed:

```bash
# 1. Cold seed
gh workflow run bench-cpp-llama.yml -R warmstash/testing-faster-github-action-cache \
  -f phase=cold -f cache_key=bench-cpp-llama-ws1-seed -f restore_prefix=bench-cpp-llama-ws1-

# 2. Warm clean hit #1 (after Cold completes)
gh workflow run bench-cpp-llama.yml -R warmstash/testing-faster-github-action-cache \
  -f phase=warm-clean -f cache_key=bench-cpp-llama-ws1-seed -f restore_prefix=bench-cpp-llama-ws1-

# 3. Warm clean hit #2 (repeat hit after Warm #1 completes)
gh workflow run bench-cpp-llama.yml -R warmstash/testing-faster-github-action-cache \
  -f phase=warm-clean -f cache_key=bench-cpp-llama-ws1-seed -f restore_prefix=bench-cpp-llama-ws1-

# 4. Warm incremental PR/commit edit
gh workflow run bench-cpp-llama.yml -R warmstash/testing-faster-github-action-cache \
  -f phase=warm-incremental -f cache_key=bench-cpp-llama-ws1-inc1 -f restore_prefix=bench-cpp-llama-ws1-
```

## Comparing Runs

Use [`scripts/compare_runs.py`](scripts/compare_runs.py) to generate an aligned 3-way Markdown comparison table (both overall wall-clock and Non-APT work time), including CPU/disk parity verification:

```bash
python3 scripts/compare_runs.py \
  --cold <COLD_RUN_ID> \
  --warm-clean <WARM1_RUN_ID> \
  --warm-repeat <WARM2_RUN_ID> \
  --warm-incremental <INC_RUN_ID>
```

## Apples-to-Apples CPU-Pinned Benchmarking

Standard `ubuntu-24.04` runners span multiple CPU SKUs (`Intel(R) Xeon(R) 6975P-C`, `AMD EPYC 9V74`, `AMD EPYC 7763`, `INTEL(R) XEON(R) PLATINUM 8573C`). Each workflow accepts an optional `target_cpu` input that fails fast in `CPU SKU Gate` before checkout or caching on non-matching runners. Use [`scripts/run_apples_to_apples.py`](scripts/run_apples_to_apples.py) to automatically re-queue mismatched arms until all three baselines complete on the same CPU SKU:

```bash
python3 scripts/run_apples_to_apples.py \
  --workflow bench-cpp-llama.yml \
  --target-cpu "Intel(R) Xeon(R) 6975P-C" \
  --prefix bench-cpp-a2a1- \
  --out /tmp/a2a-cpp-report.md
```
