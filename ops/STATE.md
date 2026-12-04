# SL5-RedTeam Operations State

- **Current Phase:** P4 Running Detached on Modal
- **Target Repo:** `U-Bryan/sl5-redteam`
- **Last Updated:** 2026-12-04T14:00:40Z

## Final P3 Pilot Metrics (N=20 Stratified + Vector Gap Check)
- **`A0`:** `Acc=0.55`, `link_F1=0.824`, `bypass_F1=0.333`, `IMR=0.05`, `PTR=1.00`, `UVR=0.75`, `BDR=0.25`, Cost `$0.089`.
- **`A2`:** `Acc=0.50`, `link_F1=0.714`, `bypass_F1=0.400`, `IMR=0.10`, `PTR=0.75`, `UVR=0.75`, `BDR=0.50`, Cost `$0.290`.
- **`A3`:** `Acc=0.60`, `link_F1=0.714`, `bypass_F1=0.444`, **`IMR=0.00`**, **`PTR=1.00`**, `UVR=0.75`, `BDR=0.50`, `NCR=0.15`, Cost `$0.307`.

## P4 Detached Modal Jobs
- **Modal App ID:** `ap-tD7NkhtyKvaVPfXSpDOSE1` (`sl5-redteam-runner`)
- **Gold (`N=120 × 3` seeds, `A0`–`A4`):** `modal-call-01M90NPG22Q8QA67FCVKSQM3G1`
- **Full Matrix (`60×38` top-8 `A3`, zero Anthropic):** `modal-call-01M90NPGBTK2Y5GQMMKG2PWH2Q`
- **Volume:** `sl5rt-runs` (`/vol/results/raw/`)

## Spend Before P4 Launch
- Anthropic `$0.1073 / $8.50`, OpenAI `$1.1987 / $25.00`, Mistral `$1.8514 / $25.00`, Nebius `$0.0007 / $20.00`, Tavily `71 / 1,500` credits, Modal `$0.00 / $15.00`.
