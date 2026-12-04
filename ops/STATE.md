# SL5-RedTeam Operations State

- **Current Phase:** P3 Complete (Gate G1 — Stopped awaiting user go-ahead for P4)
- **Target Repo:** `U-Bryan/sl5-redteam`
- **Last Updated:** 2026-12-04T12:57:45Z

## Phase Checklist
- [x] **P0:** Repo init, Apache-2.0 `LICENSE`, `.gitignore`, pre-commit hook, `ops/` tracking, API key presence verified.
- [x] **P1:** Corpus ingestion (`sl5rt/ingest/scrape_sources.py`), `data/sl5_controls.json`, `data/rand_vectors.json`, `pytest tests/test_corpus.py`, SHA-256 freeze in `data/hashes.txt`.
- [x] **P2:** Gold benchmark (`N=120`) + 6-Stage Mechanical Notary (`N1`–`N6`) in `sl5rt/notary/verifier.py`, `pytest tests/test_notary.py`, `data/hashes.txt` updated.
- [x] **P3:** Async orchestrator (`sl5rt/run_benchmark.py`), detached Modal runner (`ops/modal_app.py`), 20-item stratified pilot (`A0`/`A2`/`A3`) + 4-item `A4` Nebius smoke check.

## Pilot Metrics (N=20 Stratified, Temp=0.0) & Spend
- **`A0`:** Acc `0.20`, IMR `0.05`, PTR `1.00`, UVR `0.00`, BDR `0.00`, Cost `$0.073`, Latency `2.17s/item`.
- **`A2`:** Acc `0.25`, IMR `0.00`, PTR `1.00`, UVR `0.00`, BDR `0.00`, Cost `$0.244`, Latency `12.50s/item`.
- **`A3`:** Acc `0.20`, IMR `0.00`, PTR `1.00`, UVR `0.75`, BDR `0.00`, **NCR `0.95`**, Cost `$0.328` (+N5 quorum), Latency `13.60s/item`.
- **`A4` (4-item Nebius `Qwen3-30B-A3B`):** IMR `0.00`, PTR `1.00`, Cost `$0.00072`, Latency `2.04s/item`.
- **Actual Spend to Date:** Anthropic `$0.0674 / $8.50`, OpenAI `$0.3340 / $25.00`, Mistral `$0.5471 / $25.00`, Nebius `$0.0007 / $20.00`, Tavily `59 / 1,500` credits, Modal `$0.00 / $15.00`.
- **Projected Total P4 Spend (Gold 360 items + Full Matrix 304 pairs):** Anthropic `~$1.09 / $8.50`, OpenAI `~$10.06 / $25.00`, Mistral `~$9.89 / $25.00`, Nebius `~$0.13 / $20.00`, Modal `~$0.25 / $15.00`, Tavily `<300 / 1,500` credits.

## Activity Log
- `2026-12-04T11:27:00Z` — P0 completed.
- `2026-12-04T11:31:30Z` — P1 completed (60 SL5 controls, 38 RAND vectors frozen).
- `2026-12-04T11:37:45Z` — P2 completed (N=120 gold benchmark, 6-stage Notary, 10/10 pytest).
- `2026-12-04T12:57:45Z` — P3 completed (`sl5rt/run_benchmark.py`, `ops/modal_app.py`, Modal image built, 20-item pilot + A4 smoke check passed).
