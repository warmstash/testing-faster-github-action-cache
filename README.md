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

Every comparison below pins standard GitHub-hosted `ubuntu-24.04` runners to `Intel(R) Xeon(R) 6975P-C` via `target_cpu`, reports consistent job wall time (`completed_at - started_at`), and lists Non-APT build time (`wall - apt`) where OS `apt-get` setup runs. Click any timing to open its exact GitHub Actions job log. Rust and C++ runs use `warmstash/cache@v1` (`v1.0.0`), `warmstashd v0.1.35`, and `warmstash/server@06b3ba0`; Terraform runs use `warmstash/cache@v1` (`v1.1.0`) and `warmstashd` `latest` (`v0.1.38`); Python (`uv`) runs use `v0.1.41`; TypeScript, Go, and Go (Large Monorepo) runs use `v0.1.45`; and Gradle runs use `v0.1.46` against live `api.warmstash.com`.

### Rust — `tauri-apps/tauri` (`bench-tauri-linux.yml`)

| Phase | WarmStash (Wall / Non-APT) | Tuned `rust-cache` + `mtime` | Stock `rust-cache` | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`95s` / `64s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831317824/job/160240580354) | [`207s` / `170s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072321032/job/154370802514) | [`208s` / `169s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072321032/job/154370801351) | **2.19x wall / 2.64x non-apt vs Stock** (**2.18x / 2.66x vs Tuned**; saves `1m 53s`; `mount 47ms`, `Cargo 43s`, `Post 2s`) |
| **Warm Repeat #2** | [`87s` / `56s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831558048/job/160241340277) | [`196s` / `154s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073246710/job/154374045044) | [`212s` / `169s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073128249/job/154373645838) | **2.44x wall / 3.02x non-apt vs Stock** (**2.25x / 2.75x vs Tuned**; saves `2m 05s`; `mount 42ms`, `Cargo 37s`, `Post 0s`) |
| **Warm Incremental PR** | [`142s` / `108s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831746289/job/160241949820) | [`213s` / `166s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50074074723/job/154376971174) | [`247s` / `205s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50074251247/job/154377592518) | **1.74x wall / 1.90x non-apt vs Stock** (**1.50x / 1.54x vs Tuned**; saves `1m 45s` vs Stock, `71s` vs Tuned; `mount 39ms`, `Post 5s`) |
| **Cold Seed** | [`368s` / `328s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51830555300/job/160238157052) | [`364s` / `335s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070851648/job/154365682623) | [`370s` / `329s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070851648/job/154365681940) | `-7s` non-apt vs Tuned (`Post 9s`, `save_ms 10.4s`, `delta 209.3 MB`, `apt 40s`) |

### TypeScript — `shadcn-ui/ui` (`bench-ts-shadcn.yml`, no OS `apt`)

| Phase | WarmStash (`v0.1.45`) | Tuned `actions/cache@v4` | Stock `actions/cache@v4` | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`269s` (`4m 29s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52949734122/job/163936153656) | [`290s` (`4m 50s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52949836529/job/163936485650) | [`510s` (`8m 30s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52949668252/job/163935921123) | **1.90x vs Stock (`-241s`) / 1.08x vs Tuned (`-21s`)** (`exact_match=true`, `Cache 2s` vs `23s` Tuned, `Net RX 1,246.7 MiB` vs `1,334.8 MiB` Tuned, `Peak Shmem 56 MiB`, `balanced_light` vs `memory_psi_pressure` on Tuned) |
| **Warm Repeat #2** | [`267s` (`4m 27s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52951273375/job/163941267089) | [`282s` (`4m 42s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52951141986/job/163940832738) | [`531s` (`8m 51s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52950869475/job/163939933068) | **1.99x vs Stock (`-264s`) / 1.06x vs Tuned (`-15s`)** (`exact_match=true`, `Cache 2s` vs `23s` Tuned, `Net RX 1,246.6 MiB` vs `1,334.7 MiB` Tuned, `Peak Shmem 56 MiB`, `balanced_light` vs `memory_psi_pressure` on Tuned) |
| **Warm Incremental PR** | [`294s` (`4m 54s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52952324028/job/163944811518) | [`322s` (`5m 22s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52952267900/job/163944615512) | [`515s` (`8m 35s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52952129249/job/163944144762) | **1.75x vs Stock (`-221s`) / 1.10x vs Tuned (`-28s`)** (`Cache 13s` vs `33s` Tuned, **2.54x faster cache lifecycle**; `Net TX 861.6 MiB` vs `1,185.4 MiB` Tuned; `Net RX 1,247.9 MiB` vs `1,339.5 MiB` Tuned; `Peak Shmem 56 MiB`) |
| **Cold Seed** | [`560s` (`9m 20s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52948324579/job/163931445985) | [`549s` (`9m 09s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52948254639/job/163931201809) | [`525s` (`8m 45s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52948108878/job/163930701096) | `+11s` vs Tuned (`Cache 15s` vs `25s` Tuned, **`Post 14s` vs `25s` Tuned**; `Net TX 956.9 MiB` vs `1,187.1 MiB` Tuned; cache breakdown: `apps/v4/.next/cache 991–995M`, `.cache/eslint 2.8M`, `.turbo 376–480K`, `.source 112K`) |

### C++ — `ggml-org/llama.cpp` (`bench-cpp-llama.yml`)

| Phase | WarmStash (Wall / Non-APT) | Tuned `ccache` + `build/` + `mtime` | Stock `ccache` | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`40s` / `16s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831508198/job/160241181061) | [`73s` / `36s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072779583/job/154372421097) | [`70s` / `38s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072618024/job/154371847769) | **1.75x wall / 2.38x non-apt vs Stock** (**1.83x / 2.25x vs Tuned**; saves `30s` vs Stock, `33s` vs Tuned; `mount 30ms`, `Ninja 0s`) |
| **Warm Repeat #2** | [`52s` / `20s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831606573/job/160241498313) | [`63s` / `33s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073456274/job/154374781258) | [`71s` / `40s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073404747/job/154374599981) | **1.37x wall / 2.00x non-apt vs Stock** (**1.21x / 1.65x vs Tuned**; `mount 29ms`, `Ninja 0s`, `Post 0s`) |
| **Warm Incremental PR** | [`52s` / `27s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831754519/job/160241976205) | [`93s` / `55s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50074120053/job/154377141077) | [`70s` / `38s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073768325/job/154375885041) | **1.79x wall / 2.04x non-apt vs Tuned** (**1.35x / 1.41x vs Stock**; saves `41s` vs Tuned; `mount 24ms`, `Ninja 8s`) |
| **Cold Seed** | [`342s` / `319s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51830651342/job/160238471667) | [`371s` / `339s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070898603/job/154365842366) | [`356s` / `322s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070952858/job/154366035933) | **`-29s` wall / `-20s` non-apt vs Tuned** (`Post 4s`, `save_ms 2.8s`, `apt 23s`) |

### Go — `caddyserver/caddy` (`bench-go-caddy.yml`, no OS `apt`)

| Phase | WarmStash (`v0.1.45`) | Tuned `actions/cache@v4` (`mod` + `go-build`) | Stock `actions/cache@v4` (`mod` only) | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`36s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52948624341/job/163932411649) | [`40s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52948551153/job/163932161471) | [`109s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52948589548/job/163932294823) | **3.03x vs Stock (`-73s`) / 1.11x vs Tuned (`-4s`)** (`X-Ray 26.4s` vs `30.3s`; `exact_match=true`, `Net RX 333.8 MiB` vs `518.8 MiB`, `dm-0 W 416.9 MiB` vs `1,013.5 MiB`, `Peak Shmem 907 MiB`) |
| **Warm Repeat #2** | [`33s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52948882260/job/163933252737) | [`39s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52948882260/job/163933252203) | [`101s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52948882260/job/163933252880) | **3.06x vs Stock (`-68s`) / 1.18x vs Tuned (`-6s`)** (`X-Ray 23.5s` vs `27.7s`; `exact_match=true`, `Net RX 236.7 MiB` vs `518.8 MiB`, **2.19x less download**; `dm-0 W 17.0 MiB` vs `1,040.1 MiB`, **61.2x less write**; `Peak Shmem 600 MiB`) |
| **Warm Incremental** | [`38s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52950857788/job/163939893784) | [`43s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52949379277/job/163934913451) | [`95s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52949272258/job/163934547592) | **2.50x vs Stock (`-57s`) / 1.13x wall (`1.26x` X-Ray: `26.2s` vs `33.0s`) vs Tuned (`-5s`)** (**`Net TX 2.6 MiB`** vs `524.8 MiB` Tuned, **201.8x less upload**; `Net RX 238.7 MiB` vs `520.8 MiB`; **`dm-0 W 19.7 MiB`** vs `1,183.8 MiB`, **60.1x less write**; `Peak Shmem 601 MiB`) |
| **Cold Seed** | [`108s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52948185581/job/163930965886) | [`102s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52948185581/job/163930965941) | [`104s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52948219680/job/163931082794) | `+6s` vs Tuned (`Post 7s`; `Net TX 86.6 MiB` CAS-deduplicated vs `528.4 MiB` Tuned, **6.1x less upload**) |

> Note: `warmstashd v0.1.43` preserves `go/pkg/mod/cache/download/**/*.{ziphash,mod,info,list,zip}` metadata (pruning only `*.lock`, `*.tmp`, and `*.partial`) while skipping `mod/cache/download/` during cold-seed prewarm. On `bench-go-a2a1-` (`v0.1.42`, before the fix), deleting `cache/download/` forced 151 module re-downloads on every warm run (`194.6 MiB` incremental `Net TX`); on `v0.1.43+` warm phases maintain `2.5–2.6 MiB` incremental `Net TX`.

### Go (Large Monorepo, `4.1 GiB`) — `prometheus/prometheus` (`bench-go-prometheus.yml`, no OS `apt`)

| Phase | WarmStash (`v0.1.45`) | Tuned `actions/cache@v4` (`mod` + `go-build`) | Stock `actions/cache@v4` (`mod` only) | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`37s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52949029451/job/163933741506) | [`43s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52949241762/job/163934443612) | [`176s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52949541858/job/163935476363) | **4.76x vs Stock (`-139s`) / 1.16x vs Tuned (`-6s`)** (`X-Ray 24.4s` vs `34.4s` = `1.41x`; `exact_match=true`, `Net RX 643.1 MiB` vs `876.3 MiB`, `dm-0 W 297.1 MiB` vs `4,166.6 MiB`, **14.0x less write**; `Workspace +Δ 917 MiB` vs `5,360 MiB`; `Peak Shmem 2,194 MiB`) |
| **Warm Repeat #2** | [`32s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52949981121/job/163936968921) | [`52s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52950042083/job/163937172275) | [`187s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52950144288/job/163937511457) | **5.84x vs Stock (`-155s`) / 1.62x vs Tuned (`-20s`)** (`X-Ray 22.0s` vs `41.4s` = `1.88x`; `exact_match=true`, **`Net RX 554.1 MiB`** vs `876.3 MiB` Tuned, **1.58x less download**; `dm-0 W 291.6 MiB` vs `4,315.1 MiB`, **14.8x less write**; `Workspace +Δ 917 MiB` vs `5,396 MiB`; `Peak Shmem 1,764 MiB`) |
| **Warm Incremental** | [`40s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52950597123/job/163939019047) | [`65s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52950597123/job/163939019433) | [`194s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52950688750/job/163939329336) | **4.85x vs Stock (`-154s`) / 1.62x vs Tuned (`-25s`)** (`X-Ray 30.4s` vs `56.2s` = `1.85x`; **`Net TX 4.9 MiB`** vs `821.8 MiB` Tuned, **167.7x less upload**; **`Net RX 556.6 MiB`** vs `878.7 MiB` Tuned, **1.58x less download**; `dm-0 W 468.6 MiB` vs `5,175.1 MiB`, **11.0x less write**; `Workspace +Δ 967 MiB` vs `5,829 MiB`; `Peak Shmem 1,775 MiB`; `balanced_light`) |
| **Cold Seed** | [`204s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52948108363/job/163930701233) | [`203s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52948108363/job/163930700867) | [`187s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52948480174/job/163931929863) | `+1s` vs Tuned (**`Post 9s` vs `11s` Tuned**, down from `20s` on `v0.1.44` via cold build Zstd-3 + parallel SHA-256 + eager `15ms`/`96 MiB` pack batching; **`Net TX 174.4 MiB`** vs `812.0 MiB` Tuned, **4.66x less upload**) |

### Gradle (JVM) — `mockito/mockito` (`bench-jvm-gradle.yml`, no OS `apt`)

| Phase | WarmStash (`v0.1.46`) | Tuned `actions/cache@v4` (full `caches` + `wrapper`) | Stock `actions/cache@v4` (`wrapper` + `modules-2`) | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`37s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52954932659/job/163953430254) | [`44s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52954831353/job/163953085319) | [`199s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52955008745/job/163953692058) | **5.38x vs Stock (`-162s`) / 1.19x vs Tuned (`-7s`)** (`X-Ray 27.0s` vs `34.7s` = `1.29x`; `exact_match=true`, `Run Gradle tests 22s` vs `29s` Tuned; `ublkb0 io_ms 1,148 ms` — recovered from `46,595 ms` / `83s` on `v0.1.45`; **`dm-0 W 17.0 MiB`** vs `850.8 MiB` Tuned, **50.0x less write**; `Peak Shmem 1,138 MiB`, `Net RX 1,186.4 MiB`) |
| **Warm Repeat #2** | [`37s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52955627597/job/163955792124) | [`49s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52955627597/job/163955791694) | [`195s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52955627597/job/163955792152) | **5.27x vs Stock (`-158s`) / 1.32x vs Tuned (`-12s`)** (`X-Ray 27.1s` vs `37.5s` = `1.38x`; `exact_match=true`, `Run Gradle tests 23s` vs `26s` Tuned; **`Net RX 586.9 MiB`** vs `644.5 MiB` Tuned — **less download than Tuned**; **`dm-0 W 16.5 MiB`** vs `1,088.6 MiB` Tuned, **66.0x less write**; `Peak Shmem 499 MiB`; `ublkb0 io_ms 1,504 ms`) |
| **Warm Incremental** | [`112s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52956208255/job/163957737926) | [`128s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52956150388/job/163957528570) | [`204s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52956926655/job/163960102139) | **1.82x vs Stock (`-92s`) / 1.14x vs Tuned (`-16s`)** (`X-Ray 104.7s` vs `115.8s` = `1.11x`; **`Net RX 606.2 MiB`** vs `647.4 MiB` Tuned; **`Net TX 5.2 MiB`** vs `653.1 MiB` Tuned, **125.6x less upload**; **`dm-0 W 79.3 MiB`** vs `1,641.3 MiB` Tuned, **20.7x less write**; `Workspace +Δ 57 MiB`; `Peak Shmem 519 MiB`) |
| **Cold Seed** | [`221s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52954016792/job/163950351569) | [`220s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52954164396/job/163950846407) | [`218s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52954203892/job/163950976593) | `+1s` vs Tuned (`Post 5s` vs `7s` Tuned; `Net TX 61.2 MiB` CAS-deduplicated vs `653.8 MiB` Tuned, **10.7x less upload**) |

> Note: All three Gradle arms invoke `env -u CI ./gradlew --no-daemon -Dorg.gradle.caching=true` because `mockito/mockito/settings.gradle.kts` disables Gradle's local build cache whenever `CI` is set. `warmstashd v0.1.45` briefly regressed Warm Clean #1 (`83s`, `ublkb0 io_ms 46,595 ms`, `Net RX 1,065.3 MiB`) by excluding `.gradle/caches/*` from `synthesize_cold_seed_trace_from_manifest`; `v0.1.46` keeps JVM runtime JARs/transforms in cold-seed prewarm while skipping `-sources.jar`, `-javadoc.jar`, `-groovydoc.jar`, `.pom`, `.module`, checksums, and `caches/journal-`, recovering Warm Clean #1 to `37s` (`-7s` vs Tuned) while keeping Warm Repeat #2 / Incremental down at `586.9–606.2 MiB` `Net RX` and `16.5–79.3 MiB` `dm-0 W`.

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
