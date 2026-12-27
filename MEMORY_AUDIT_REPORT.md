# LogMind AI memory audit

26 December 2026 · Windows x64 · HP 15s-eq2xxx · Ryzen 5 5500U · 8 GiB installed, 7,502 MiB usable. Baseline revision `e5921c7`. All measurements used local synthetic data or read-only system counters.

## Why the earlier runs stopped

The original benchmark calls `scripts.benchmark.guard` in the backend. Windows reported 757 and 756 MiB available at the 200 events/s stops, then 745 and 758 MiB at 40 events/s. All four crossed the 768 MiB physical reserve. Load of at least 90% or disk space below 1 GiB can independently stop a run. No allocation failure was reported. Historical samples cannot identify a specific process at those instants.

During this audit a Windows snapshot with project servers stopped still showed **636 MiB available and 91.5% used**. Other snapshots with the project idle ranged from 1,244.5 to 1,288.9 MiB available. Windows reported memory compression around 1,078 MiB, two editor processes around 226 and 217 MiB, OneDrive around 209 MiB and Defender around 198 MiB. Shared pages and compression prevent adding these figures as independent allocations. The system-managed page file measured 18,432 MiB with 1,080 MiB in use at one check. Commit in the interrupted 50 events/s run reached 13,664 of 25,934 MiB. Increasing the paging file would not raise the physical reserve.

The first stage 5 attempt started at 1,209.8 MiB available and stopped at 738 MiB. From the first sample through the last five-second sample the shared Python process grew 3.13 MiB RSS and 3.22 MiB private. The largest observed individual RSS increase was a Chrome process at 90.36 MiB. This accounts for only part of the system-wide drop. During stage 4 another Chrome process grew 84.63 MiB while available RAM ended higher. The original runner has no Vite server, browser or training job of its own. Its clients run in two extra Windows processes.

**Finding** — limited and variable system-wide physical headroom triggered a deliberate stop. A backend leak, frontend leak, ML allocation failure, SQLite failure or commit exhaustion was not demonstrated. A short run cannot rule out slower retention. See the [measurements](PERFORMANCE_OPTIMIZATION_REPORT.md) and [attempt log](LOAD_TEST_RESULTS.md).

## Sampling boundaries

- `scripts/check_resources.ps1` inspects installed memory, processes, project ports, disk and page file settings without changing them.
- `scripts/resource_monitor.py` records UTC time, elapsed sample interval, available memory, Windows commit, CPU, process and thread counts, RSS and private memory, child totals and GC counters. Stage callbacks supply pool, WebSocket, queue, database, throughput and latency counters. Each sample updates CSV and JSON on disk. Normal sampling is five seconds. System-wide process growth is surveyed roughly every 30 seconds to reduce observer overhead. Peaks are sampled lower bounds. The first CPU reading can be zero.
- The staged HTTP workload shares one PID for Uvicorn, static assets, sampler and HTTPX. Never sum its role columns. Two pooled application connections were available, with a separate read-only observer. No browser or active WebSocket was included in those throughput figures. Browser behavior was tested separately. A standalone production preview peaked at 87.89 MiB and settled around 77.9 MiB. Earlier idle development working sets were 30.05 MiB for the API and 34.23 MiB for Vite, with private sizes 72.86 and 124.12 MiB. Cold working sets vary with Windows paging.
- `scripts/profile_components.py` constructs HTTPX requests without sending them before loading the application. It profiles the application lifespan in that interpreter, without Uvicorn. Selective tracemalloc snapshots bracket only the first model read. The short training subprocess can fall between samples. No training peak is inferred from a zero child sample. No forced per-request GC was used.
- After 300 seconds at 20 events/s, shared RSS was 99.36 MiB at the end of cooldown versus 98.32 at idle and 100.92 peak. Private memory was 86.34 → 90.07 peak → 89.97 MiB. Available RAM was 1,171.7 → 1,051.4 minimum → 1,221.8 MiB. Sampled system CPU peaked at 19.5%. The queue drained. Some allocated pages remain resident after requests finish.

## Local recommendation

The five-minute objective is achievable with 8 GiB. Aim for at least 1.5 GiB available before starting for extra margin, check again after building, and keep training, browser testing and timed loads separate. Close unused applications manually. Keep Windows security and system-managed paging enabled. A supported 16 GiB configuration would provide more margin for simultaneous development, browsers and training. An upgrade is optional for the verified isolated workload. Check the exact device's memory support before buying hardware.
