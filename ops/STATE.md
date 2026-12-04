# SL5-RedTeam Operations State

- **Current Phase:** P5 Complete — Stopped Before P6
- **Target Repo:** `U-Bryan/sl5-redteam`
- **Last Updated:** 2026-12-04T15:59:00Z

## P5 Summary (Held-Out `n=100`, 3 Seeds = 300 Cells/Config)
- **`A0` (`gpt-4.1`):** `Acc=0.547`, `link_F1=0.818`, `PTR=0.771`, `BDR=0.152`, `IMR=0.087`, `κ=0.853`.
- **`A1` (`gpt-4.1`+tax):** `Acc=0.433`, `link_F1=0.739`, `PTR=0.625`, `BDR=0.485`, `IMR=0.097`, `κ=0.851`.
- **`A2` (`gpt-4.1+mistral`):** `Acc=0.473`, `link_F1=0.764`, `PTR=0.688`, `BDR=0.485`, `IMR=0.090`, `κ=0.797`.
- **`A2+mechN1-4` (ablation):** `Acc=0.530`, `link_F1=0.770`, **`PTR=0.938`**, `BDR=0.424`, `κ=0.748`.
- **`A3` (Full Notary):** `Acc=0.470`, `link_F1=0.733`, **`PTR=0.875`**, **`BDR=0.485`**, **`IMR=0.010`** (`-88%` vs `A0`, `p_IUT=0.0015`, `p_Holm=0.015`), `κ=0.753`.
- **`A4u` (`Qwen3-30B-A3B`):** `Acc=0.503`, `PTR=0.583`, `BDR=0.273`, `IMR=0.097`, `κ=0.961`.
- **`A4n` (`Qwen3`+Notary):** `Acc=0.543`, `PTR=0.875`, `BDR=0.182`, `IMR=0.097`, `κ=0.944`.
- **Exploratory `60×38` Top-8 Atlas (`304` pairs, post-quorum):** `DIRECT=21`, `PARTIAL=98`, `RESIDUAL_BYPASS=107` (`B1:1, B2:34, B3:6, B4:1, B5:1, B6:18, B7:46`), `UNRELATED=78`.
- **Audits:** `N6b` (`199` receipts): `2` `DIRECT_PRECEDENT` (`1.01%`), `156` `TANGENTIAL_DOMAIN_HIT`, `41` `SOURCE_SELF_CITATION`; White Circle: `150/150` (`100%`, `150/150` credits).
- **Spend:** Tavily `149/1500` cr, White Circle `150/150` cr, Anthropic `$0.184/$8.50`, OpenAI `$3.393/$25.00`, Mistral `$5.660/$25.00`, Nebius `$0.091/$20.00`.
