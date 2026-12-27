# Phase 11 local performance report

Measured on Intel Core Ultra 5 125H, 16,568,107,008 bytes installed RAM, Windows 11 Home build 26300 and Python 3.11.9. D: had 118,743,707,648 bytes free at preflight. Measurements used existing packages and a single benchmark process. Other regression work was active on the laptop. Reuse the same inputs on an idle host for performance comparisons. No production throughput or service-level guarantee is inferred.

| Lane | p50 ms | p95 ms | Scope |
|---|---:|---:|---|
| asgi_live | 7.5121 | 8.8965 | FastAPI health/live through in-process TestClient, excluding network and authentication |
| sqlite_index_lookup | 0.0063 | 0.0085 | one indexed key in 100-row in-memory SQLite table |
| privacy_to_interrupt_cleanup | 6.8035 | 9.0950 | real graph to review interrupt, state read and cleanup on in-memory saver |
| duplicate_pair | 0.0232 | 0.0382 | one compatible fictional pair with two-dimensional fixture vectors |
| sla_clock | 0.0175 | 0.0278 | individual deterministic deadline arithmetic |

Each lane ran one warmup and 20 timed calls with concurrency one. All assertions passed and measured failures were zero. CPU time for the run was 0.5156 s in 0.5896 s wall time, approximately 87.5% of one core. Windows GetProcessMemoryInfo returned peak working set 187,645,952 bytes for the benchmark process including imports. Sub-millisecond functions can be below the CPU timer's resolution.

| Portal | Built JS + CSS bytes | Gzip bytes |
|---|---:|---:|
| citizen | 509,802 | 157,105 |
| officer | 467,507 | 143,104 |

Build both portals first, then run `python -m services.api.benchmarks.phase11_performance` from the repository root. Gzip totals sum independently compressed emitted JS/CSS assets. HTML, images, HTTP headers, network and browser startup are outside this metric. [Application observations](phase11/application-performance.json)

Previously verified on the same working branch: exact 800-row, 384-dimensional search compared returned IDs to a packed-vector oracle. Ten measured reads after one warmup gave k=1 median/p95 62.22/69.96 ms, k=5 59.51/64.87 ms and k=50 49.83/57.36 ms. Two concurrent readers saw the prior sealed generation during replacement. Trace selection used 128 runs, 32 events/run and 100 timed reads per selector. Case selection median/p95 0.370/0.512 ms, matching correlation 0.462/0.875 ms, miss 0.379/0.492 ms. These are separate historical measurements. Genuine provider latency and model memory are unavailable. [Vector results](phase11/performance.json) and [Trace results](phase11/trace-performance.json)

## Sample contrast checks

Relative luminance from sRGB channels, ratio (lighter + 0.05)/(darker + 0.05). Computed from the declared styles; these do not sample composited screenshots or all interaction states.

- #142f40 on #fafbf8: 13.39:1.
- #172d3d on #f5f6f3: 13.09:1.
- #126f62 on #ffffff: 6.04:1.
- #076d64 on #ffffff: 6.21:1.
