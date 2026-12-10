# Queue-mode scaling benchmark

Generated 2026-12-09T19:43:22+00:00 at commit `8abe1f9` on Windows 10, 12 logical CPUs, Python 3.11.9.

16 catalogues × 14 rows on one SQS queue, drained by N workers. Each row waits a **simulated** 0.2 s LLM call; rows inside one catalogue run 4 at a time.

| Workers | Wall time | Jobs / min | Speedup | Efficiency | Jobs per worker |
|---|---|---|---|---|---|
| 1 | 14.11 s | 68.0 | 1.0× | 100% | [16] |
| 2 | 6.95 s | 138.2 | 2.03× | 101% | [8, 8] |
| 4 | 4.28 s | 224.3 | 3.3× | 82% | [4, 4, 4, 4] |
| 8 | 2.6 s | 369.4 | 5.43× | 68% | [2, 2, 2, 2, 2, 2, 2, 2] |

**Caveats:**
- LLM latency is SIMULATED (time.sleep), not measured from Gemini.
- The Gemini request quota is not modelled; on the free tier it caps throughput long before 8 workers.
- moto has no network latency, so real S3/SQS calls would add a little per job.

Re-run: `backend\.venv\Scripts\python.exe scripts\scaling_benchmark.py`
