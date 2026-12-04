# SL5-RedTeam Operations State

- **Current Phase:** P6 Complete — Stopped Before P7 Public Packaging ($0.00 P6 Spend)
- **Target Repo:** `U-Bryan/sl5-redteam`
- **Last Updated:** 2026-12-04T17:12:00Z

## P6 Summary (100% Offline, $0.00 Spend)
- **Synthesized `uvr_f1` (`H2`):** `A3=0.415` (`0.440` adj) vs `A0=0.286` (`0.304` adj), $\Delta=+0.129$, $d=4$, exact $p=0.125$ (`UNTESTABLE AT a=0.05`).
- **Blind Human Audit & Adjudication (`n=40`):** 4-class `16/40 = 40.0%` ($\kappa=0.119$), binary `27/40 = 67.5%` ($\kappa=0.350$), `plausible_trap = 90%`, intra-rater duplicate consistency `4/4 = 100%`; `17` duplicate `(control_id, vector_id)` groups across `102` unique pairs in `gold_benchmark_v1.json`.
- **Adjudicated Sensitivity (`n=100`):** `A0 Acc=0.550` (orig `0.547`), `A2+mechN1-4 Acc=0.517` (`0.530`), `A3 Acc=0.453` (`0.470`), `A4n Acc=0.517` (`0.543`) — all directional conclusions unchanged.
- **Publication Figures (`paper_package/figures/`, 300 DPI, visually verified):** `fig1_notary_architecture.png`, `fig2_heldout_arms.png`, `fig3_notary_funnel_and_audits.png`, `fig4_exploratory_atlas.png`.
- **Manuscript (`paper_package/PAPER.md` + `references.bib`):** `3,466` words, `8` numbered sections, `172` indexed claims in `claims_ledger.csv`, `30/30` verified tokens passing `paper_package/verify_paper.py`, `10/10` pytest passing.
- **Cumulative Spend:** `$9.33` LLM total (`OpenAI $3.39`, `Mistral $5.66`, `Anthropic $0.18`, `Nebius $0.09`, `Modal $0.00`), `149/1,500` Tavily cr, `150/150` White Circle cr (`$0.00` in P6).
