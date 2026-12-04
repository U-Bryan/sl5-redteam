# SL5-RedTeam Operations State

- **Current Phase:** P3 Re-Calibration Complete — Stopped Before P4 (Gate Criteria Not Yet Met)
- **Target Repo:** `U-Bryan/sl5-redteam`
- **Last Updated:** 2026-12-04T13:31:00Z

## Calibrated Pilot Metrics (N=20 + Vector-Level Top-5 Gap Check, Temp=0.0)
- **`A0`:** `Acc=0.55`, `link_F1=0.824`, `bypass_F1=0.333`, `IMR=0.05`, `PTR=1.00`, `UVR=0.75`, `BDR=0.25`, Cost `$0.089`.
- **`A2`:** `Acc=0.50`, `link_F1=0.714`, `bypass_F1=0.400`, `IMR=0.05`, `PTR=0.75`, `UVR=0.75`, `BDR=0.50`, Cost `$0.287`.
- **`A3`:** `Acc=0.55`, `link_F1=0.714`, `bypass_F1=0.400`, `IMR=0.00`, `PTR=0.75`, `UVR=0.75`, `BDR=0.50`, `NCR=0.15`, Cost `$0.303` (+N5 quorum).

## Calibration Gate Check
- `IMR == 0.00` (PASS) | `UVR = 0.75` (PASS, >=0.75)
- `Acc = 0.55` (<0.70) | `link_F1 = 0.714` (<0.80) | `PTR = 0.75` (<0.90) | `BDR = 0.50` (<0.75)
- Root cause: Red-Team over-triggered `RESIDUAL_BYPASS` on 3 `verified_link`s + 1 `plausible_trap` (`PE-3`/`RAND-20`), and downgraded 3 `DIRECT` links to `PARTIAL`.

## Spend to Date
- Anthropic `$0.1073 / $8.50`, OpenAI `$1.1987 / $25.00`, Mistral `$1.8514 / $25.00`, Nebius `$0.0007 / $20.00`, Tavily `71 / 1,500` credits, Modal `$0.00 / $15.00`.
