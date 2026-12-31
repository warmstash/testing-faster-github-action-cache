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
| **Go** | `caddyserver/caddy` (`go build` + `go test -short`) | [`.github/workflows/bench-go-caddy.yml`](.github/workflows/bench-go-caddy.yml) | `actions/cache@v4` (`~/go/pkg/mod`) | `actions/cache@v4` (`~/go/pkg/mod` + `~/.cache/go-build`) | `warmstash/cache@v1` (`cache: go`) |
| **Go (Large Monorepo)** | `prometheus/prometheus` (`4.1 GiB` cache: `go build` + `go test -short`) | [`.github/workflows/bench-go-prometheus.yml`](.github/workflows/bench-go-prometheus.yml) | `actions/cache@v4` (`~/go/pkg/mod`) | `actions/cache@v4` (`~/go/pkg/mod` + `~/.cache/go-build`) | `warmstash/cache@v1` (`cache: go`) |
| **Gradle (JVM)** | `mockito/mockito` (Gradle `9.8.2`, Java 17) | [`.github/workflows/bench-jvm-gradle.yml`](.github/workflows/bench-jvm-gradle.yml) | `actions/cache@v4` (`wrapper` + `modules-2`) | `actions/cache@v4` (full `~/.gradle/caches` + `wrapper`) | `warmstash/cache@v1` (`cache: gradle`) |
| **Python (`uv`)** | `prowler-cloud/prowler` (`uv sync` + offline `pytest`, `botocore/cacert.pem`) | [`.github/workflows/bench-python-uv.yml`](.github/workflows/bench-python-uv.yml) | `actions/cache@v4` (`~/.cache/uv`) | `actions/cache@v4` (`~/.cache/uv` + `.venv`) | `warmstash/cache@v1` (`cache: uv`) |
| **Terraform** | `BerriAI/litellm` (AWS + GCP providers, `931 MiB`, `675 MiB` AWS binary) | [`.github/workflows/bench-terraform.yml`](.github/workflows/bench-terraform.yml) | No plugin cache | `actions/cache@v4` (`~/.terraform.d/plugin-cache`) | `warmstash/cache@v1` (`cache: terraform`) |

Each job captures identical runner hardware/SKU metadata (`lscpu`, `free -h`, `df`), network byte counters, disk I/O counters, and per-step wall-clock timings.

## Latest Verified CPU-Matched Results (`Intel(R) Xeon(R) 6975P-C`, `ubuntu-24.04`)

Every comparison below pins standard GitHub-hosted `ubuntu-24.04` runners to `Intel(R) Xeon(R) 6975P-C` via `target_cpu`, reports consistent job wall time (`completed_at - started_at`), and lists Non-APT build time (`wall - apt`) where OS `apt-get` setup runs. Click any timing to open its exact GitHub Actions job log. Rust and C++ runs use `warmstash/cache@v1` (`v1.0.0`), `warmstashd v0.1.35`, and `warmstash/server@06b3ba0`; Terraform runs use `warmstash/cache@v1` (`v1.1.0`) and `warmstashd` `latest` (`v0.1.38`); Python (`uv`) runs use `v0.1.41`; and TypeScript, Go, Go (Large Monorepo), and Gradle runs use `v0.1.44` against live `api.warmstash.com`.

### Rust — `tauri-apps/tauri` (`bench-tauri-linux.yml`)

| Phase | WarmStash (Wall / Non-APT) | Tuned `rust-cache` + `mtime` | Stock `rust-cache` | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`95s` / `64s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831317824/job/160240580354) | [`207s` / `170s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072321032/job/154370802514) | [`208s` / `169s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072321032/job/154370801351) | **2.19x wall / 2.64x non-apt vs Stock** (**2.18x / 2.66x vs Tuned**; saves `1m 53s`; `mount 47ms`, `Cargo 43s`, `Post 2s`) |
| **Warm Repeat #2** | [`87s` / `56s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831558048/job/160241340277) | [`196s` / `154s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073246710/job/154374045044) | [`212s` / `169s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073128249/job/154373645838) | **2.44x wall / 3.02x non-apt vs Stock** (**2.25x / 2.75x vs Tuned**; saves `2m 05s`; `mount 42ms`, `Cargo 37s`, `Post 0s`) |
| **Warm Incremental PR** | [`142s` / `108s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831746289/job/160241949820) | [`213s` / `166s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50074074723/job/154376971174) | [`247s` / `205s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50074251247/job/154377592518) | **1.74x wall / 1.90x non-apt vs Stock** (**1.50x / 1.54x vs Tuned**; saves `1m 45s` vs Stock, `71s` vs Tuned; `mount 39ms`, `Post 5s`) |
| **Cold Seed** | [`368s` / `328s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51830555300/job/160238157052) | [`364s` / `335s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070851648/job/154365682623) | [`370s` / `329s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070851648/job/154365681940) | `-7s` non-apt vs Tuned (`Post 9s`, `save_ms 10.4s`, `delta 209.3 MB`, `apt 40s`) |

### TypeScript — `shadcn-ui/ui` (`bench-ts-shadcn.yml`, no OS `apt`)

| Phase | WarmStash (`v0.1.44`) | Tuned `actions/cache@v4` | Stock `actions/cache@v4` | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`273s` (`4m 33s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52933684006/job/163882457991) | [`286s` (`4m 46s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52933590258/job/163882139450) | [`510s` (`8m 30s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52933493164/job/163881812716) | **1.87x vs Stock (`-237s`) / 1.05x vs Tuned (`-13s`)** (`exact_match=true`, `Cache 1s` vs `14s` Tuned, `Net RX 1,245.1 MiB` vs `1,335.2 MiB` Tuned, `Peak Shmem 56 MiB`) |
| **Warm Repeat #2** | [`272s` (`4m 32s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52934677412/job/163885768927) | [`284s` (`4m 44s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52934677412/job/163885768825) | [`497s` (`8m 17s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52934792051/job/163886154210) | **1.83x vs Stock (`-225s`) / 1.04x vs Tuned (`-12s`)** (`exact_match=true`, `Cache 1s` vs `20s` Tuned, `Net RX 1,254.0 MiB` vs `1,334.8 MiB` Tuned, `Peak Shmem 56 MiB`) |
| **Warm Incremental PR** | [`306s` (`5m 06s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52935926820/job/163889961850) | [`313s` (`5m 13s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52936454700/job/163891725501) | [`505s` (`8m 25s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52935926820/job/163889961362) | **1.65x vs Stock (`-199s`) / 1.02x vs Tuned (`-7s`)** (`Cache 12s` vs `40s` Tuned, **3.33x faster cache lifecycle**; `Net TX 862.7 MiB` vs `1,186.9 MiB` Tuned; `Net RX 1,245.7 MiB` vs `1,337.7 MiB` Tuned; `Peak Shmem 56 MiB`; `balanced_light` vs `memory_psi_pressure` on Tuned) |
| **Cold Seed** | [`526s` (`8m 46s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52932005559/job/163876903680) | [`565s` (`9m 25s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52931943387/job/163876698358) | [`507s` (`8m 27s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52932295570/job/163877842724) | **1.07x vs Tuned (`-39s`)** (`Cache 14s` vs `29s` Tuned, `Post 13s` vs `28s` Tuned; `Net TX 956.3 MiB` vs `1,184.5 MiB` Tuned) |

### C++ — `ggml-org/llama.cpp` (`bench-cpp-llama.yml`)

| Phase | WarmStash (Wall / Non-APT) | Tuned `ccache` + `build/` + `mtime` | Stock `ccache` | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`40s` / `16s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831508198/job/160241181061) | [`73s` / `36s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072779583/job/154372421097) | [`70s` / `38s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072618024/job/154371847769) | **1.75x wall / 2.38x non-apt vs Stock** (**1.83x / 2.25x vs Tuned**; saves `30s` vs Stock, `33s` vs Tuned; `mount 30ms`, `Ninja 0s`) |
| **Warm Repeat #2** | [`52s` / `20s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831606573/job/160241498313) | [`63s` / `33s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073456274/job/154374781258) | [`71s` / `40s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073404747/job/154374599981) | **1.37x wall / 2.00x non-apt vs Stock** (**1.21x / 1.65x vs Tuned**; `mount 29ms`, `Ninja 0s`, `Post 0s`) |
| **Warm Incremental PR** | [`52s` / `27s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831754519/job/160241976205) | [`93s` / `55s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50074120053/job/154377141077) | [`70s` / `38s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073768325/job/154375885041) | **1.79x wall / 2.04x non-apt vs Tuned** (**1.35x / 1.41x vs Stock**; saves `41s` vs Tuned; `mount 24ms`, `Ninja 8s`) |
| **Cold Seed** | [`342s` / `319s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51830651342/job/160238471667) | [`371s` / `339s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070898603/job/154365842366) | [`356s` / `322s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070952858/job/154366035933) | **`-29s` wall / `-20s` non-apt vs Tuned** (`Post 4s`, `save_ms 2.8s`, `apt 23s`) |

### Go — `caddyserver/caddy` (`bench-go-caddy.yml`, no OS `apt`)

| Phase | WarmStash (`v0.1.44`) | Tuned `actions/cache@v4` (`mod` + `go-build`) | Stock `actions/cache@v4` (`mod` only) | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`32s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52933212302/job/163880878273) | [`43s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52932684726/job/163879110864) | [`94s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52932777702/job/163879421708) | **2.94x vs Stock (`-62s`) / 1.34x vs Tuned (`-11s`)** (`X-Ray 22.6s` vs `30.8s`; `exact_match=true`, `0` re-downloads, `Net RX 333.9 MiB` vs `518.8 MiB`, `dm-0 W 16.4 MiB` vs `1,028.2 MiB`, `Peak Shmem 907 MiB`) |
| **Warm Repeat #2** | [`33s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52933690587/job/163882478357) | [`44s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52933428938/job/163881596686) | [`104s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52933576920/job/163882092972) | **3.15x vs Stock (`-71s`) / 1.33x vs Tuned (`-11s`)** (`X-Ray 22.7s` vs `32.0s`; `exact_match=true`, `0` re-downloads, `Net RX 236.7 MiB` vs `518.8 MiB`, **2.19x less download**; `dm-0 W 22.5 MiB` vs `1,361.2 MiB`, **60.5x less write**; `Peak Shmem 600 MiB`) |
| **Warm Incremental** | [`38s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52933873138/job/163883074213) | [`39s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52933945110/job/163883315111) | [`104s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52933910590/job/163883199131) | **2.74x vs Stock (`-66s`) / 1.03x wall (`1.14x` X-Ray: `26.6s` vs `30.2s`) vs Tuned** (`0` re-downloads; **`Net TX 2.5 MiB`** vs `524.5 MiB` Tuned, **209.8x less upload**; `Net RX 236.8 MiB` vs `521.5 MiB`; **`dm-0 W 21.6 MiB`** vs `1,167.2 MiB`, **54.0x less write**) |
| **Cold Seed** | [`108s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52932069101/job/163877110227) | [`109s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52931943440/job/163876698249) | [`106s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52932404488/job/163878207954) | `-1s` vs Tuned; cached `947M ~/go/pkg/mod` + `879M ~/.cache/go-build` (`Net TX 64.8 MiB` CAS-deduplicated vs `524.1 MiB` Tuned) |

> Note: `warmstashd v0.1.43` preserves `go/pkg/mod/cache/download/**/*.{ziphash,mod,info,list,zip}` metadata (pruning only `*.lock`, `*.tmp`, and `*.partial`) while skipping `mod/cache/download/` during cold-seed prewarm. On `bench-go-a2a1-` (`v0.1.42`, before the fix), deleting `cache/download/` forced 151 module re-downloads on every warm run (`194.6 MiB` incremental `Net TX`); on `v0.1.43` all warm phases report `0` re-downloads and `2.5 MiB` incremental `Net TX`.

### Go (Large Monorepo, `4.1 GiB`) — `prometheus/prometheus` (`bench-go-prometheus.yml`, no OS `apt`)

| Phase | WarmStash (`v0.1.44`) | Tuned `actions/cache@v4` (`mod` + `go-build`) | Stock `actions/cache@v4` (`mod` only) | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`33s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52932803169/job/163879506072) | [`44s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52932766852/job/163879385562) | [`192s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52932973521/job/163880077393) | **5.82x vs Stock (`-159s`) / 1.33x vs Tuned (`-11s`)** (`X-Ray 23.0s` vs `34.4s` = `1.50x`; `exact_match=true`, `0` re-downloads, `Net RX 639.2 MiB` vs `876.2 MiB`, `dm-0 W 344.2 MiB` vs `4,289.0 MiB`, **12.5x less write**; `Workspace +Δ 917 MiB` vs `5,476 MiB`; `Peak Shmem 2,195 MiB`) |
| **Warm Repeat #2** | [`31s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52933503626/job/163881846636) | [`52s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52934418612/job/163884912518) | [`184s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52933651245/job/163882346289) | **5.94x vs Stock (`-153s`) / 1.68x vs Tuned (`-21s`)** (`X-Ray 21.9s` vs `40.7s` = `1.86x`; `exact_match=true`, `0` re-downloads, **`Net RX 554.6 MiB`** vs `876.2 MiB` Tuned, **1.58x less download**; `dm-0 W 640.8 MiB` vs `4,288.9 MiB`, **6.7x less write**; `Workspace +Δ 917 MiB` vs `5,393 MiB`; `Peak Shmem 1,764 MiB`) |
| **Warm Incremental** | [`39s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52934650211/job/163885674644) | [`68s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52934931453/job/163886625538) | [`189s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52934899848/job/163886515954) | **4.85x vs Stock (`-150s`) / 1.74x vs Tuned (`-29s`)** (`X-Ray 30.3s` vs `57.0s` = `1.88x`; `0` re-downloads; **`Net TX 5.2 MiB`** vs `827.4 MiB` Tuned, **159.1x less upload**; **`Net RX 556.2 MiB`** vs `879.4 MiB` Tuned, **1.58x less download**; `dm-0 W 2,208.5 MiB` vs `5,245.1 MiB`; `Workspace +Δ 967 MiB` vs `5,829 MiB`; `Peak Shmem 1,772 MiB`) |
| **Cold Seed** | [`214s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52932197791/job/163877526253) | [`198s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52932231924/job/163877636091) | [`203s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52932197791/job/163877526148) | `+16s` vs Tuned (`Post 20s` vs `11s`); cached `1.9G ~/go/pkg/mod` + `2.2G ~/.cache/go-build` (`4.1 GiB` total, `247` modules; `Net TX 769.2 MiB` vs `822.6 MiB` Tuned) |

### Gradle (JVM) — `mockito/mockito` (`bench-jvm-gradle.yml`, no OS `apt`)

| Phase | WarmStash (`v0.1.44`) | Tuned `actions/cache@v4` (full `caches` + `wrapper`) | Stock `actions/cache@v4` (`wrapper` + `modules-2`) | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`43s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52932922293/job/163879904507) | [`39s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52932990356/job/163880134922) | [`193s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52932890122/job/163879796714) | **4.49x vs Stock (`-150s`)**, `+4s` (`0.91x`) vs Tuned (`exact_match=true`, `FROM-CACHE=15`, `BUILD SUCCESSFUL in 24s`, `dm-0 W 18.4 MiB` vs `799.7 MiB`, `Peak Shmem 1,138 MiB`, `Net RX 1,200.3 MiB`; runs on synthetic Cold Seed trace before the first real `ublk` trace is recorded) |
| **Warm Repeat #2** | [`38s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52933383769/job/163881449328) | [`41s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52933418342/job/163881562107) | [`193s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52933349461/job/163881334320) | **5.08x vs Stock (`-155s`) / 1.08x vs Tuned (`-3s`)** (`X-Ray 26.5s` vs `30.5s` = `1.15x`; `exact_match=true`, `FROM-CACHE=15`, `BUILD SUCCESSFUL in 20s`, **`Net RX 584.8 MiB`** vs `644.5 MiB` Tuned — **less download than Tuned**, down from `1,003.1 MiB` on `v0.1.43`; **`dm-0 W 13.0 MiB`** vs `765.8 MiB` Tuned, **58.9x less write**, down from `375.7 MiB` on `v0.1.43`; `Peak Shmem 498 MiB`) |
| **Warm Incremental** | [`107s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52935110170/job/163887227132) | [`116s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52933828749/job/163882921394) | [`188s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52933828749/job/163882921481) | **1.76x vs Stock (`-81s`) / 1.08x vs Tuned (`-9s`)** (`X-Ray 95.2s` vs `107.6s` = `1.13x`; `FROM-CACHE=13`, **`Run Gradle tests 90.0s`** vs `96.5s` Tuned, **-6.5s faster**; **`Net RX 606.2 MiB`** vs `647.7 MiB` Tuned — **less download than Tuned**, down from `1,019.3 MiB`; **`Net TX 4.9 MiB`** vs `653.1 MiB` Tuned, **133x less upload**; **`dm-0 W 82.1 MiB`** vs `1,688.2 MiB` Tuned, **20.6x less write**, down from `409.0 MiB`; `Workspace +Δ 57 MiB`; `Peak Shmem 520 MiB`) |
| **Cold Seed** | [`216s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52932359647/job/163878058745) | [`211s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52931942862/job/163876697787) | [`212s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52931978489/job/163876816488) | `+5s` vs Tuned; cached `1.4G ~/.gradle/caches` + `165M ~/.gradle/wrapper` (`Net TX 61.2 MiB` CAS-deduplicated vs `659.3 MiB` Tuned) |

> Note: All three Gradle arms invoke `env -u CI ./gradlew --no-daemon -Dorg.gradle.caching=true` because `mockito/mockito/settings.gradle.kts` disables Gradle's local build cache whenever `CI` is set. `warmstashd v0.1.44` builds on `v0.1.43`'s ZIP/JAR compressibility probe and per-chunk `ublk` recording by excluding Gradle versioned caches from the cold-seed floor, keeping Tier-1 chunks in `/dev/shm` on `>= 2 GiB` hosts, deferring Tier-1 prewarm on repeat exact hits, scaling prewarm concurrency with host RAM, adding `ChunkList` lookahead, and tightening pack-upgrade thresholds — cutting `Net RX` below Tuned's compressed tarball (`584.8–606.2 MiB` vs `644.5–647.7 MiB`), reducing `dm-0 W` `5x–29x` vs `v0.1.43` (`375.7 → 13.0 MiB` repeat, `409.0 → 82.1 MiB` incremental), and flipping incremental `Run Gradle tests` from `network_mirror_bound` (`+8.8s` slower) to `balanced_light` (`-6.5s` faster).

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
