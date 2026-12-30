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

Every comparison below pins standard GitHub-hosted `ubuntu-24.04` runners to `Intel(R) Xeon(R) 6975P-C` via `target_cpu`, reports consistent job wall time (`completed_at - started_at`), and lists Non-APT build time (`wall - apt`) where OS `apt-get` setup runs. Click any timing to open its exact GitHub Actions job log. Rust, TypeScript, and C++ runs use `warmstash/cache@v1` (`v1.0.0`), `warmstashd v0.1.35`, and `warmstash/server@06b3ba0`; Terraform runs use `warmstash/cache@v1` (`v1.1.0`) and `warmstashd` `latest` (`v0.1.38`), and Python (`uv`) runs use `warmstash/cache@v1` (`v1.1.0`) and `warmstashd` `latest` (`v0.1.41`) against live `api.warmstash.com`.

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

### Python (`uv` + `botocore`) — `prowler-cloud/prowler` (`bench-python-uv.yml`, no OS `apt`)

| Phase | WarmStash (`v0.1.41`) | Tuned `actions/cache@v4` (`uv` + `.venv`) | Stock `actions/cache@v4` (`uv` only) | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`45s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52843666739/job/163583423602) | [`56s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52844084518/job/163584831325) | [`63s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52843734717/job/163583661028) | **1.24x vs Tuned (`-11s`) / 1.40x vs Stock (`-18s`)** (`exact_match=true`, `ublk+EROFS`, `Checkout 7s`, `dm-0 W 669.8 MiB` vs `3,722.7 MiB` Tuned, `Workspace +Δ 677 MiB` vs `3,856 MiB`, `Peak Shmem 417 MiB`, `Net TX 1.2 MiB`) |
| **Warm Repeat #2** | [`44s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52844435851/job/163586022577) | [`50s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52844824185/job/163587327150) | [`64s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52844508406/job/163586264323) | **1.14x vs Tuned (`-6s`) / 1.45x vs Stock (`-20s`)** (`exact_match=true`, `dm-0 W 253.6 MiB` vs `3,637.8 MiB` Tuned, **14.3x less write**; `Peak Shmem 183 MiB`; `Net RX 329.8 MiB` vs `571.2 MiB` Tuned) |
| **Warm Incremental** | [`52s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52845260109/job/163588837833) | [`69s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52845309426/job/163589008959) | [`62s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52845095268/job/163588254020) | **1.33x vs Tuned (`-17s`) / 1.19x vs Stock (`-10s`)** (`X-Ray 39.7s` vs `58.0s` Tuned; `Net TX 4.5 MiB` vs `389.1 MiB` Tuned, **86.5x less upload**, vs `185.5 MiB` Stock, **41.2x less**; `dm-0 W 274.4 MiB` vs `4,275.6 MiB` Tuned, **15.6x less write**; `Peak Shmem 183 MiB`) |
| **Cold Seed** | [`78s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52842998151/job/163581130868) | [`77s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52843427132/job/163582591612) | [`69s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52842998151/job/163581130765) | Virtual tie with Tuned (`+1s`); cached `1.5G ~/.cache/uv` + `1.4G .venv` (incl. `botocore/cacert.pem` + `certifi/cacert.pem`) in `Post 9s` with **`Net TX 120.0 MiB`** vs `391.9 MiB` Tuned (**3.27x less upload**) / `187.0 MiB` Stock (**1.56x less upload**) |

> Note: All three Python arms explicitly pin `UV_CACHE_DIR=/home/runner/.cache/uv` after `astral-sh/setup-uv@v6` (which otherwise overrides `UV_CACHE_DIR` to `/home/runner/work/_temp/setup-uv-cache`) so Stock caches `~/.cache/uv` and Tuned caches `~/.cache/uv` + `prowler/.venv`. `warmstashd v0.1.41` keeps Python caches on lazy `ublk + EROFS` (direct NVMe hydration stays scoped to `node_modules/`), deduplicates identical files across `~/.cache/uv` and `.venv` at commit time, skips prewarming co-cached global stores when `.venv` is present, and drops synthetic cold-seed trace guesses once real `ublk` reads are recorded.

### Terraform (AWS + GCP, `931 MiB`) — `BerriAI/litellm` (`bench-terraform.yml`, no OS `apt`)

| Phase | WarmStash | Tuned `actions/cache@v4` | Stock (no cache) | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`20s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52804760645/job/163451062245) | [`19s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52804760645/job/163451062190) | [`30s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52805046750/job/163452028359) | **1.50x vs Stock (`-10s`)**, `+1s` vs Tuned (`Post 1s`, `Net TX 1.1 MiB`) |
| **Warm Repeat #2** | [`18s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52805186300/job/163452500097) | [`23s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52805316673/job/163452941228) | [`23s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52805272547/job/163452791725) | **1.28x vs Stock (`-5s`) / 1.28x vs Tuned (`-5s`)** (`Post 0s`, `Net TX 0.8 MiB`) |
| **Warm Incremental** | [`24s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52806064507/job/163455504185) | [`23s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52805585608/job/163453863607) | [`25s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52805530807/job/163453686877) | **1.04x vs Stock (`-1s`)**, `+1s` vs Tuned (`Net TX 1.2 MiB` vs `185.8 MiB` Tuned, **155x less upload**; `Disk W 8.3 MiB` vs `531.0 MiB` Tuned, **64x less write**) |
| **Cold Seed** | [`31s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52804543810/job/163450323481) | [`33s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52804543810/job/163450323812) | [`28s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52804629420/job/163450622928) | **`-2s` vs Tuned** (`Post 3s`; `Net TX 2.1 MiB` deduplicated vs `180.2 MiB` Tuned; auto-created `TF_PLUGIN_CACHE_DIR`) |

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
