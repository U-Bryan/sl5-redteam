# SL5-RedTeam Operations State

- **Current Phase:** P3 Calibration Gate Failed — Stopped before P4 for user review
- **Target Repo:** `U-Bryan/sl5-redteam`
- **Last Updated:** 2026-12-04T13:20:00Z

## Calibrated Pilot Metrics (N=20 Stratified, Temp=0.0)
- **`A0`:** `Acc=0.45`, `link_F1=0.667`, `bypass_F1=0.00`, `IMR=0.05`, `PTR=1.00`, `UVR=0.00`, `BDR=0.00`, Cost `$0.081`.
- **`A2`:** `Acc=0.45`, `link_F1=0.600`, `bypass_F1=0.286`, `IMR=0.15`, `PTR=1.00`, `UVR=0.00`, `BDR=0.25`, Cost `$0.274`.
- **`A3`:** `Acc=0.40`, `link_F1=0.667`, `bypass_F1=0.333`, `IMR=0.10`, `PTR=1.00`, `UVR=0.00`, `BDR=0.25`, `NCR=0.25`, Cost `$0.299` (+N5 quorum).

## Diagnosis (Why Calibration Gate Did Not Pass)
1. **`uncovered_gap` (0/4 across all arms):** Near-miss controls (`SI-7(15)`/`RAND-03`, `CM-7(5)`/`RAND-04`, `PS-3`/`RAND-05`, `IA-3`/`RAND-06`) genuinely *partially* mitigate the vector when evaluated pairwise, so all arms predict `PARTIAL_MITIGATION` instead of `UNRELATED`.
2. **`DIRECT_MITIGATION` -> `PARTIAL_MITIGATION` (4/4 in A3):** Red-Team critique systematically downgrades `DIRECT_MITIGATION` to `PARTIAL_MITIGATION` (`link_F1=0.667`, but 4-class `Acc` penalized).
3. **`A3 IMR=0.10` (> `A0 0.05`):** 2 `RESIDUAL_BYPASS` outputs failed `N1` (`bypass_tree` Pydantic schema errors on `step_index`/`reason` lengths) after 1 repair turn.

## Spend to Date
- Anthropic `$0.0866 / $8.50`, OpenAI `$0.6222 / $25.00`, Mistral `$1.0010 / $25.00`, Nebius `$0.0007 / $20.00`, Tavily `59 / 1,500` credits, Modal `$0.00 / $15.00`.
