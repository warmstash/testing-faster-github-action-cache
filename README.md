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

Every comparison below pins standard GitHub-hosted `ubuntu-24.04` runners to `Intel(R) Xeon(R) 6975P-C` via `target_cpu`, reports consistent job wall time (`completed_at - started_at`), and lists Non-APT build time (`wall - apt`) where OS `apt-get` setup runs. Click any timing to open its exact GitHub Actions job log. All WarmStash runs below use `warmstash/cache@v1` (`v0.3.1`), `warmstashd v0.1.24`, and `warmstash/xray@v1` (`v0.4.0`) against live `api.warmstash.com`.

### Rust — `tauri-apps/tauri` (`bench-tauri-linux.yml`)

| Phase | WarmStash (Wall / Non-APT) | Tuned `rust-cache` + `mtime` | Stock `rust-cache` | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`114s` / `73s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51654759733/job/159669285215) | [`207s` / `170s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072321032/job/154370802514) | [`208s` / `169s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072321032/job/154370801351) | **1.82x wall / 2.32x non-apt vs Stock** (`Cargo 45s`, `Cache 1s`) |
| **Warm Repeat #2** | [`105s` / `70s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51655204016/job/159670756710) | [`196s` / `154s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073246710/job/154374045044) | [`212s` / `169s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073128249/job/154373645838) | **2.02x wall / 2.41x non-apt vs Stock** (saves `1m 47s`; `Cargo 38s`, `Cache 2s`) |
| **Warm Incremental PR** | [`151s` / `119s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51655669777/job/159672308220) | [`213s` / `166s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50074074723/job/154376971174) | [`247s` / `205s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50074251247/job/154377592518) | **1.64x wall / 1.72x non-apt vs Stock** (`1.41x` / `1.39x` vs Tuned) |
| **Cold Seed** | [`372s` / `331s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51653613461/job/159665446793) | [`364s` / `335s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070851648/job/154365682623) | [`370s` / `329s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070851648/job/154365681940) | `-4s` non-apt vs Tuned (`Post 13s`, `Cache 15s`) |

### TypeScript — `shadcn-ui/ui` (`bench-ts-shadcn.yml`, no OS `apt`)

| Phase | WarmStash | Tuned `actions/cache@v4` | Stock `actions/cache@v4` | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`286s` (`4m 46s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51655249913/job/159670909537) | [`296s` (`4m 56s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50178973167/job/154746547022) | [`516s` (`8m 36s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073595605/job/154375275043) | **1.80x vs Stock / 1.03x (`-10s`) vs Tuned** (`Cache 3s`) |
| **Warm Repeat #2** | [`267s` (`4m 27s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51656229599/job/159674168604) | [`296s` (`4m 56s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50178973167/job/154746547022) | [`533s` (`8m 53s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50075430946/job/154381734177) | **2.00x vs Stock (`-266s`) / 1.11x (`-29s`) vs Tuned** (`Cache 2s`) |
| **Warm Incremental PR** | [`288s` (`4m 48s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51657218631/job/159677475040) | [`294s` (`4m 54s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50179977067/job/154750002444) | [`508s` (`8m 28s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50077359970/job/154388511380) | **1.76x vs Stock (`-220s`) / 1.02x (`-6s`) vs Tuned** (`Cache 13s`) |
| **Cold Seed** | [`551s` (`9m 11s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51653829202/job/159666163923) | [`521s` (`8m 41s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070915684/job/154365904290) | [`511s` (`8m 31s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070799582/job/154365494569) | `Post 20s`, `tx 933.8 MiB` (`Cache 20s`) |

### C++ — `ggml-org/llama.cpp` (`bench-cpp-llama.yml`)

| Phase | WarmStash (Wall / Non-APT) | Tuned `ccache` + `build/` + `mtime` | Stock `ccache` | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`42s` / `21s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51655051320/job/159670253335) | [`73s` / `36s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072779583/job/154372421097) | [`70s` / `38s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072618024/job/154371847769) | **1.67x wall / 1.81x non-apt vs Stock** (`1.74x` / `1.71x` vs Tuned; `Ninja 0s`) |
| **Warm Repeat #2** | [`42s` / `17s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51655527742/job/159671825470) | [`63s` / `33s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073456274/job/154374781258) | [`71s` / `40s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073404747/job/154374599981) | **1.69x wall / 2.35x non-apt vs Stock** (saves `29s`; `1.50x` / `1.94x` vs Tuned) |
| **Warm Incremental PR** | [`59s` / `33s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51655700515/job/159672412014) | [`93s` / `55s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50074120053/job/154377141077) | [`70s` / `38s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073768325/job/154375885041) | **1.58x wall / 1.67x non-apt vs Tuned** (`1.19x` / `1.15x` vs Stock) |
| **Cold Seed** | [`355s` / `328s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51653613576/job/159665445798) | [`371s` / `339s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070898603/job/154365842366) | [`356s` / `322s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070952858/job/154366035933) | `-16s` vs Tuned (`apt 27s`, `Post 6s`, `Cache 7s`) |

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
