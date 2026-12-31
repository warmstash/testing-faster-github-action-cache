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
| **Gradle (JVM)** | `mockito/mockito` (Gradle `9.8.2`, Java 17) | [`.github/workflows/bench-jvm-gradle.yml`](.github/workflows/bench-jvm-gradle.yml) | `actions/cache@v4` (`wrapper` + `modules-2`) | `actions/cache@v4` (full `~/.gradle/caches` + `wrapper`) | `warmstash/cache@v1` (`cache: gradle`) |
| **Python (`uv`)** | `prowler-cloud/prowler` (`uv sync` + offline `pytest`, `botocore/cacert.pem`) | [`.github/workflows/bench-python-uv.yml`](.github/workflows/bench-python-uv.yml) | `actions/cache@v4` (`~/.cache/uv`) | `actions/cache@v4` (`~/.cache/uv` + `.venv`) | `warmstash/cache@v1` (`cache: uv`) |
| **Terraform** | `BerriAI/litellm` (AWS + GCP providers, `931 MiB`, `675 MiB` AWS binary) | [`.github/workflows/bench-terraform.yml`](.github/workflows/bench-terraform.yml) | No plugin cache | `actions/cache@v4` (`~/.terraform.d/plugin-cache`) | `warmstash/cache@v1` (`cache: terraform`) |

Each job captures identical runner hardware/SKU metadata (`lscpu`, `free -h`, `df`), network byte counters, disk I/O counters, and per-step wall-clock timings.

## Latest Verified CPU-Matched Results (`Intel(R) Xeon(R) 6975P-C`, `ubuntu-24.04`)

Every comparison below pins standard GitHub-hosted `ubuntu-24.04` runners to `Intel(R) Xeon(R) 6975P-C` via `target_cpu`, reports consistent job wall time (`completed_at - started_at`), and lists Non-APT build time (`wall - apt`) where OS `apt-get` setup runs. Click any timing to open its exact GitHub Actions job log. Rust and C++ runs use `warmstash/cache@v1` (`v1.0.0`), `warmstashd v0.1.35`, and `warmstash/server@06b3ba0`; Terraform runs use `warmstash/cache@v1` (`v1.1.0`) and `warmstashd` `latest` (`v0.1.38`); Python (`uv`) runs use `v0.1.41`; TypeScript runs use `v0.1.42`; and Go and Gradle runs use `v0.1.43` against live `api.warmstash.com`.

### Rust — `tauri-apps/tauri` (`bench-tauri-linux.yml`)

| Phase | WarmStash (Wall / Non-APT) | Tuned `rust-cache` + `mtime` | Stock `rust-cache` | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`95s` / `64s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831317824/job/160240580354) | [`207s` / `170s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072321032/job/154370802514) | [`208s` / `169s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072321032/job/154370801351) | **2.19x wall / 2.64x non-apt vs Stock** (**2.18x / 2.66x vs Tuned**; saves `1m 53s`; `mount 47ms`, `Cargo 43s`, `Post 2s`) |
| **Warm Repeat #2** | [`87s` / `56s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831558048/job/160241340277) | [`196s` / `154s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073246710/job/154374045044) | [`212s` / `169s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073128249/job/154373645838) | **2.44x wall / 3.02x non-apt vs Stock** (**2.25x / 2.75x vs Tuned**; saves `2m 05s`; `mount 42ms`, `Cargo 37s`, `Post 0s`) |
| **Warm Incremental PR** | [`142s` / `108s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831746289/job/160241949820) | [`213s` / `166s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50074074723/job/154376971174) | [`247s` / `205s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50074251247/job/154377592518) | **1.74x wall / 1.90x non-apt vs Stock** (**1.50x / 1.54x vs Tuned**; saves `1m 45s` vs Stock, `71s` vs Tuned; `mount 39ms`, `Post 5s`) |
| **Cold Seed** | [`368s` / `328s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51830555300/job/160238157052) | [`364s` / `335s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070851648/job/154365682623) | [`370s` / `329s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070851648/job/154365681940) | `-7s` non-apt vs Tuned (`Post 9s`, `save_ms 10.4s`, `delta 209.3 MB`, `apt 40s`) |

### TypeScript — `shadcn-ui/ui` (`bench-ts-shadcn.yml`, no OS `apt`)

| Phase | WarmStash (`v0.1.42`) | Tuned `actions/cache@v4` | Stock `actions/cache@v4` | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`281s` (`4m 41s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52852342190/job/163612868960) | [`282s` (`4m 42s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52852410525/job/163613096419) | [`525s` (`8m 45s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52852342190/job/163612868866) | **1.87x vs Stock (`-244s`) / 1.00x (`-1s`) vs Tuned** (`exact_match=true`, `Peak Shmem 56 MiB`, `Net RX 1,245.6 MiB` vs `1,333.8 MiB` Tuned, `Cache 1s` vs `22s`) |
| **Warm Repeat #2** | [`275s` (`4m 35s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52853893863/job/163618122137) | [`296s` (`4m 56s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52853754126/job/163617659292) | [`523s` (`8m 43s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52853824819/job/163617891172) | **1.90x vs Stock (`-248s`) / 1.08x (`-21s`) vs Tuned** (`exact_match=true`, `Peak Shmem 56 MiB`, `Net RX 1,245.6 MiB` vs `1,334.0 MiB` Tuned, `Cache 2s` vs `20s`) |
| **Warm Incremental PR** | [`292s` (`4m 52s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52855186574/job/163622523670) | [`315s` (`5m 15s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52855186574/job/163622524510) | [`498s` (`8m 18s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52855286841/job/163622868488) | **1.71x vs Stock (`-206s`) / 1.08x (`-23s`) vs Tuned** (`Net TX 861.9 MiB` vs `1,186.1 MiB` Tuned, `Peak Shmem 56 MiB`, `Cache 11s` vs `27s`) |
| **Cold Seed** | [`513s` (`8m 33s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52850838518/job/163607791264) | [`561s` (`9m 21s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52850704084/job/163607346658) | [`532s` (`8m 52s`)](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52850748433/job/163607490276) | **1.09x vs Tuned (`-48s`) / 1.04x vs Stock (`-19s`)** (`Net TX 1,157.2 MiB` vs `1,185.9 MiB` Tuned, `Cache 17s` vs `26s`) |

### C++ — `ggml-org/llama.cpp` (`bench-cpp-llama.yml`)

| Phase | WarmStash (Wall / Non-APT) | Tuned `ccache` + `build/` + `mtime` | Stock `ccache` | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`40s` / `16s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831508198/job/160241181061) | [`73s` / `36s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072779583/job/154372421097) | [`70s` / `38s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50072618024/job/154371847769) | **1.75x wall / 2.38x non-apt vs Stock** (**1.83x / 2.25x vs Tuned**; saves `30s` vs Stock, `33s` vs Tuned; `mount 30ms`, `Ninja 0s`) |
| **Warm Repeat #2** | [`52s` / `20s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831606573/job/160241498313) | [`63s` / `33s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073456274/job/154374781258) | [`71s` / `40s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073404747/job/154374599981) | **1.37x wall / 2.00x non-apt vs Stock** (**1.21x / 1.65x vs Tuned**; `mount 29ms`, `Ninja 0s`, `Post 0s`) |
| **Warm Incremental PR** | [`52s` / `27s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51831754519/job/160241976205) | [`93s` / `55s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50074120053/job/154377141077) | [`70s` / `38s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50073768325/job/154375885041) | **1.79x wall / 2.04x non-apt vs Tuned** (**1.35x / 1.41x vs Stock**; saves `41s` vs Tuned; `mount 24ms`, `Ninja 8s`) |
| **Cold Seed** | [`342s` / `319s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/51830651342/job/160238471667) | [`371s` / `339s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070898603/job/154365842366) | [`356s` / `322s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/50070952858/job/154366035933) | **`-29s` wall / `-20s` non-apt vs Tuned** (`Post 4s`, `save_ms 2.8s`, `apt 23s`) |

### Go — `caddyserver/caddy` (`bench-go-caddy.yml`, no OS `apt`)

| Phase | WarmStash (`v0.1.43`) | Tuned `actions/cache@v4` (`mod` + `go-build`) | Stock `actions/cache@v4` (`mod` only) | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`30s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52917011679/job/163827869202) | [`34s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52916896433/job/163827485032) | [`101s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52917237504/job/163828599293) | **3.37x vs Stock (`-71s`) / 1.13x vs Tuned (`-4s`)** (`exact_match=true`, `0` module re-downloads, `Net RX 333.9 MiB` vs `518.8 MiB` Tuned, `dm-0 W 16.2 MiB`, `Peak Shmem 906 MiB`) |
| **Warm Repeat #2** | [`32s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52917486529/job/163829419285) | [`33s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52917663360/job/163829991613) | [`92s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52917663360/job/163829991845) | **2.88x vs Stock (`-60s`) / 1.03x vs Tuned (`-1s`)** (`exact_match=true`, `0` re-downloads, **`Net RX 236.7 MiB`** vs `519.3 MiB` Tuned, **2.19x less download**; `Peak Shmem 600 MiB`; `dm-0 W 18.3 MiB`) |
| **Warm Incremental** | [`35s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52918034262/job/163831210311) | [`49s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52917876023/job/163830688710) | [`104s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52917908526/job/163830797042) | **2.97x vs Stock (`-69s`) / 1.40x vs Tuned (`-14s`)** (`X-Ray 23.9s` vs `37.9s` Tuned; `0` re-downloads; **`Net TX 2.5 MiB`** vs `524.5 MiB` Tuned, **209.8x less upload**; **`Net RX 236.8 MiB`** vs `520.2 MiB`; **`dm-0 W 17.7 MiB`** vs `1,186.2 MiB`, **67.0x less write**) |
| **Cold Seed** | [`109s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52915642567/job/163823377365) | [`107s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52915817699/job/163823955873) | [`99s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52916643247/job/163826677199) | `+2s` vs Tuned; cached `947M ~/go/pkg/mod` + `878M ~/.cache/go-build` (`Net TX 144.1 MiB`, aided by CAS dedup vs prior `a2a1` run, vs `523.8 MiB` Tuned / `333.0 MiB` Stock) |

> Note: `warmstashd v0.1.43` preserves `go/pkg/mod/cache/download/**/*.{ziphash,mod,info,list,zip}` metadata (pruning only `*.lock`, `*.tmp`, and `*.partial`) while skipping `mod/cache/download/` during cold-seed prewarm. On `bench-go-a2a1-` (`v0.1.42`, before the fix), deleting `cache/download/` forced 151 module re-downloads on every warm run (`194.6 MiB` incremental `Net TX`); on `v0.1.43` all warm phases report `0` re-downloads and `2.5 MiB` incremental `Net TX`.

### Gradle (JVM) — `mockito/mockito` (`bench-jvm-gradle.yml`, no OS `apt`)

| Phase | WarmStash (`v0.1.43`) | Tuned `actions/cache@v4` (full `caches` + `wrapper`) | Stock `actions/cache@v4` (`wrapper` + `modules-2`) | Speedup |
| :--- | :---: | :---: | :---: | :--- |
| **Warm Clean #1** | [`35s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52916355780/job/163825705772) | [`42s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52916711658/job/163826874500) | [`194s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52916317274/job/163825590685) | **5.54x vs Stock (`-159s`) / 1.20x vs Tuned (`-7s`)** (`exact_match=true`, `FROM-CACHE=15`, `BUILD SUCCESSFUL in 19s`, `dm-0 W 18.2 MiB`, `Peak Shmem 1,138 MiB`, `Net RX 1,180.1 MiB`) |
| **Warm Repeat #2** | [`42s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52916886905/job/163827449188) | [`44s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52917166334/job/163828363603) | [`190s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52916886905/job/163827449205) | **4.52x vs Stock (`-148s`) / 1.05x vs Tuned (`-2s`)** (`exact_match=true`, `FROM-CACHE=15`, `BUILD SUCCESSFUL in 25s`, `Peak Shmem 620 MiB` down from `990 MiB` on `v0.1.42`, `Net RX 1,003.1 MiB` vs `644.5 MiB` Tuned, `dm-0 W 375.7 MiB`) |
| **Warm Incremental** | [`116s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52917609252/job/163829818028) | [`130s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52917379266/job/163829101335) | [`195s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52917348223/job/163828962801) | **1.68x vs Stock (`-79s`) / 1.12x vs Tuned (`-14s`)** (`FROM-CACHE=13`, **`Net TX 6.2 MiB`** vs `652.5 MiB` Tuned, **105x less upload**; `dm-0 W 409.0 MiB` vs `1,708.7 MiB` Tuned, **4.2x less write**; `Net RX 1,019.3 MiB` vs `646.9 MiB` Tuned; `Peak Shmem 637 MiB`) |
| **Cold Seed** | [`221s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52915642697/job/163823376756) | [`204s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52915833054/job/163824006619) | [`224s`](https://github.com/warmstash/testing-faster-github-action-cache/actions/runs/52915642697/job/163823377076) | `-3s` vs Stock, `+17s` vs Tuned; cached `1.4G ~/.gradle/caches` + `165M ~/.gradle/wrapper` (`Net TX 90.9 MiB`, aided by CAS dedup vs prior `a2a1` run, vs `662.0 MiB` Tuned / `431.9 MiB` Stock) |

> Note: All three Gradle arms invoke `env -u CI ./gradlew --no-daemon -Dorg.gradle.caching=true` because `mockito/mockito/settings.gradle.kts` disables Gradle's local build cache whenever `CI` is set. `warmstashd v0.1.43` probes ZIP/JAR compressibility (`is_strictly_precompressed` + 3-slice Zstd-1 probe) and records `ublk` `ChunkList` reads per chunk rather than per whole JAR, cutting Warm Repeat #2 `Peak Shmem` from `990 MiB` (`v0.1.42`) to `620 MiB` and `Net RX` from `1,216.8 MiB` to `1,003.1 MiB` (still higher than Tuned's `644.5 MiB` compressed tarball because pack-level range fetches still pull neighboring frames in `48 MiB` packs).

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
