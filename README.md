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
| **Python (`uv`)** | `prowler-cloud/prowler` (`uv sync` + offline `pytest`, `botocore/cacert.pem`) | [`.github/workflows/bench-python-uv.yml`](.github/workflows/bench-python-uv.yml) | `actions/cache@v4` (`~/.cache/uv`) | `actions/cache@v4` (`~/.cache/uv` + `.venv`) | `warmstash/cache@v1` (`cache: uv`) |
| **Terraform** | `BerriAI/litellm` (AWS + GCP providers, `931 MiB`, `675 MiB` AWS binary) | [`.github/workflows/bench-terraform.yml`](.github/workflows/bench-terraform.yml) | No plugin cache | `actions/cache@v4` (`~/.terraform.d/plugin-cache`) | `warmstash/cache@v1` (`cache: terraform`) |

Each job captures identical runner hardware/SKU metadata (`lscpu`, `free -h`, `df`), network byte counters, disk I/O counters, and per-step wall-clock timings.

## Latest Verified CPU-Matched Results (`Intel(R) Xeon(R) 6975P-C`, `ubuntu-24.04`)

Every comparison below pins standard GitHub-hosted `ubuntu-24.04` runners to `Intel(R) Xeon(R) 6975P-C` via `target_cpu`, reports consistent job wall time (`completed_at - started_at`), and lists Non-APT build time (`wall - apt`) where OS `apt-get` setup runs. Click any timing to open its exact GitHub Actions job log. All WarmStash runs below use `warmstash/cache@v1` (`v1.0.0`), `warmstashd v0.1.35`, and `warmstash/server@06b3ba0` against live `api.warmstash.com`.

### Rust — `tauri-apps/tauri` (`bench-tauri-linux.yml`)

| Phase | WarmStash (Wall / Non-APT) | Tuned `rust-cache` + `mtime` | Stock `rust-cache` | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`95s` / `64s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831317824/job/160240580354) | [`207s` / `170s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072321032/job/154370802514) | [`208s` / `169s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072321032/job/154370801351) | **2.19x wall / 2.64x non-apt vs Stock** (**2.18x / 2.66x vs Tuned**; saves `1m 53s`; `mount 47ms`, `Cargo 43s`, `Post 2s`) |
| **Warm Repeat #2** | [`87s` / `56s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831558048/job/160241340277) | [`196s` / `154s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073246710/job/154374045044) | [`212s` / `169s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073128249/job/154373645838) | **2.44x wall / 3.02x non-apt vs Stock** (**2.25x / 2.75x vs Tuned**; saves `2m 05s`; `mount 42ms`, `Cargo 37s`, `Post 0s`) |
| **Warm Incremental PR** | [`142s` / `108s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831746289/job/160241949820) | [`213s` / `166s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50074074723/job/154376971174) | [`247s` / `205s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50074251247/job/154377592518) | **1.74x wall / 1.90x non-apt vs Stock** (**1.50x / 1.54x vs Tuned**; saves `1m 45s` vs Stock, `71s` vs Tuned; `mount 39ms`, `Post 5s`) |
| **Cold Seed** | [`368s` / `328s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51830555300/job/160238157052) | [`364s` / `335s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070851648/job/154365682623) | [`370s` / `329s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070851648/job/154365681940) | `-7s` non-apt vs Tuned (`Post 9s`, `save_ms 10.4s`, `delta 209.3 MB`, `apt 40s`) |

### TypeScript — `shadcn-ui/ui` (`bench-ts-shadcn.yml`, no OS `apt`)

| Phase | WarmStash | Tuned `actions/cache@v4` | Stock `actions/cache@v4` | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`268s` (`4m 28s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831695062/job/160241783326) | [`296s` (`4m 56s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50178973167/job/154746547022) | [`516s` (`8m 36s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073595605/job/154375275043) | **1.93x vs Stock (`-248s`) / 1.10x (`-28s`) vs Tuned** (`mount 29ms`, `Post 0s`) |
| **Warm Repeat #2** | [`273s` (`4m 33s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51832272169/job/160243610031) | [`296s` (`4m 56s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50178973167/job/154746547022) | [`533s` (`8m 53s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50075430946/job/154381734177) | **1.95x vs Stock (`-260s`) / 1.08x (`-23s`) vs Tuned** (`mount 30ms`, `Post 0s`) |
| **Warm Incremental PR** | [`296s` (`4m 56s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51832912395/job/160245675965) | [`294s` (`4m 54s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50179977067/job/154750002444) | [`508s` (`8m 28s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50077359970/job/154388511380) | **1.72x vs Stock (`-212s`) / parity (`+2s`) vs Tuned** (`mount 29ms`, `Post 10s`, `delta 857 MB`) |
| **Cold Seed** | [`521s` (`8m 41s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51830555043/job/160238156273) | [`521s` (`8m 41s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070915684/job/154365904290) | [`511s` (`8m 31s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070799582/job/154365494569) | Exact tie with Tuned (`Post 14s`, `save_ms 23.6s`) |

### C++ — `ggml-org/llama.cpp` (`bench-cpp-llama.yml`)

| Phase | WarmStash (Wall / Non-APT) | Tuned `ccache` + `build/` + `mtime` | Stock `ccache` | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`40s` / `16s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831508198/job/160241181061) | [`73s` / `36s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072779583/job/154372421097) | [`70s` / `38s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072618024/job/154371847769) | **1.75x wall / 2.38x non-apt vs Stock** (**1.83x / 2.25x vs Tuned**; saves `30s` vs Stock, `33s` vs Tuned; `mount 30ms`, `Ninja 0s`) |
| **Warm Repeat #2** | [`52s` / `20s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831606573/job/160241498313) | [`63s` / `33s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073456274/job/154374781258) | [`71s` / `40s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073404747/job/154374599981) | **1.37x wall / 2.00x non-apt vs Stock** (**1.21x / 1.65x vs Tuned**; `mount 29ms`, `Ninja 0s`, `Post 0s`) |
| **Warm Incremental PR** | [`52s` / `27s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831754519/job/160241976205) | [`93s` / `55s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50074120053/job/154377141077) | [`70s` / `38s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073768325/job/154375885041) | **1.79x wall / 2.04x non-apt vs Tuned** (**1.35x / 1.41x vs Stock**; saves `41s` vs Tuned; `mount 24ms`, `Ninja 8s`) |
| **Cold Seed** | [`342s` / `319s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51830651342/job/160238471667) | [`371s` / `339s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070898603/job/154365842366) | [`356s` / `322s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070952858/job/154366035933) | **`-29s` wall / `-20s` non-apt vs Tuned** (`Post 4s`, `save_ms 2.8s`, `apt 23s`) |

## Latest Verified Results — Python (`uv`) & Terraform (`ubuntu-24.04`, Unpinned CPUs)

All WarmStash runs below use `warmstash/cache@v1` (`v1.1.0`) with `warmstashd` `latest` (`v0.1.38`) against live `api.warmstash.com`, zero manual `path:` overrides (preset-driven `cache: uv` and `cache: terraform`), and zero WarmStash commit warnings (`24/24` jobs succeeded). Because `target_cpu` was left empty, runner CPU SKUs are noted per cell where relevant.

### Python (`uv` + `botocore`) — `prowler-cloud/prowler` (`bench-python-uv.yml`)

| Phase | WarmStash | Tuned `actions/cache@v4` (`uv` + `.venv`) | Stock `actions/cache@v4` (`uv` only) | Notes |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`52s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52801938009/job/163441361947) | [`46s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52801938009/job/163441362503) | [`80s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52801938009/job/163441362672) | **1.54x vs Stock (`-28s`)**, `+6s` vs Tuned (WS & Tuned on Xeon 6975P-C; Stock on EPYC 9V74); `644 passed` |
| **Warm Repeat #2** | [`52s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52802439718/job/163443107944) | [`49s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52802439718/job/163443108166) | [`65s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52802439718/job/163443107513) | **1.25x vs Stock (`-13s`)**, `+3s` vs Tuned (WS on EPYC 7763; Tuned & Stock on Xeon 6975P-C) |
| **Warm Incremental** | [`49s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52802917968/job/163444787160) | [`70s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52802917968/job/163444786617) | [`66s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52802917968/job/163444787297) | **1.43x vs Tuned (`-21s`, same EPYC 9V74 CPU)** / **1.35x vs Stock (`-17s`)**; prefix hit `r1-seed`, `645 passed` |
| **Cold Seed** | [`97s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52801313546/job/163439232727) | [`93s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52801313546/job/163439233165) | [`64s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52801313546/job/163439233175) | Cached `botocore/cacert.pem` + `certifi/cacert.pem` + `.venv` with zero warnings (WS & Tuned on EPYC 9V74; Stock on EPYC 9V45) |

### Terraform (AWS + GCP, `931 MiB`) — `BerriAI/litellm` (`bench-terraform.yml`)

| Phase | WarmStash | Tuned `actions/cache@v4` | Stock (no cache) | Notes |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`25s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52801943025/job/163441380316) | [`23s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52801943025/job/163441380296) | [`27s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52801943025/job/163441379869) | Exact hit, `931 MiB` (`675 MiB` AWS, `123 MiB` GCP-beta, `117 MiB` GCP) mounted in `~23ms` (WS Xeon 6975P-C; Tuned Xeon 8370C; Stock EPYC 9V74) |
| **Warm Repeat #2** | [`18s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52802444794/job/163443125173) | [`18s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52802444794/job/163443125585) | [`29s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52802444794/job/163443125778) | **1.61x vs Stock (`-11s`)**, tie vs Tuned (both Xeon 6975P-C; Stock EPYC 9V74) |
| **Warm Incremental** | [`22s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52802926702/job/163444813876) | [`32s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52802926702/job/163444814325) | [`27s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52802926702/job/163444815734) | **1.45x vs Tuned (`-10s`, same Xeon 6975P-C CPU; Net TX `8.2 MiB` vs `185.7 MiB`, 22.6x less upload)** / **1.23x vs Stock (`-5s`)**; prefix hit `r1-seed` |
| **Cold Seed** | [`34s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52801319476/job/163439254787) | [`35s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52801319476/job/163439253929) | [`25s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52801319476/job/163439254356) | `-1s` vs Tuned; auto-created `TF_PLUGIN_CACHE_DIR`, streamed `675 MiB` AWS + GCP providers with zero warnings (WS EPYC 9V74; Tuned Xeon 6975P-C; Stock EPYC 9V45) |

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
