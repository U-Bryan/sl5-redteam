# SL5-RedTeam: Submission Portal Kit

Prepared for Apart Research Threat Intelligence & Threat Modelling Sprint (Track 2 — Threat Modelling, December 4–6, 2026).

---

## 1. Ready-to-Paste 150-Word Portal Abstract

Frontier AI labs defending model weights against state-level adversaries (`OC5`) must map whole-system security standards like **SL5 v0.1** (60 controls across 12 NIST SP 800-53 families) onto concrete attack taxonomies like **RAND `RR-A2849-1`** (38 vectors across 9 categories). We introduce **SL5-RedTeam**, a SHA-256-frozen benchmark ($N=120$; $n=100$ untouched held-out split $\times$ 3 seeds) evaluating five architectures (`A0`–`A4`) and an offline ablation (`A2+mechN1-4`) under a 6-stage **Mechanical Notary** (`N1`–`N6`). Our core finding is that *grounding is not threat-logic verification*: deterministic checks (`N1`–`N4`) cut Invalid Mapping Rate by 88% (`0.087 -> 0.010`), achieve zero `N3` false rejections, and lift Plausible-Trap Rejection to `0.938` (`A2+mechN1-4`) and `0.875` (`A4n`, `Qwen3-30B-A3B` + Notary). Yet Red-Teaming triples bypass recall (`0.152 -> 0.485`) by over-flipping `30.8%` of valid links, while LLM quorum judging (`N5`, `4.0%` wrong-claim rejection) and web precedent search (`N6b`, `1.01%` direct precedents) fail to police causal threat logic. All `150/150` unique bypass trees pass White Circle dual-use screening (`$9.33` total LLM spend).

---

## 2. Ready-to-Paste 300-Word Portal Abstract

Securing frontier AI datacenters against top-priority state-sponsored operations requires mapping whole-system security requirements—spanning ICD 705 facilities, hardware roots of trust, air-gapped networks, personnel vetting (`SenL`), and NIST SP 800-161 supply chains—onto empirical threat taxonomies. Single-pass LLMs routinely hallucinate control citations, confuse keyword overlap with real trust-boundary coverage, and miss compositional "no-broken-part" bypasses where individual controls operate within specification while failing across layer seams (`B1`–`B7`).

We construct **SL5-RedTeam**, a frozen corpus pairing all **60 SL5 Standard v0.1 controls** against all **38 RAND `RR-A2849-1` model-weight attack vectors**, alongside a 120-item stratified benchmark (`20` calibration items isolated in `ops/pilot_ids.txt`; `100` untouched held-out test items evaluated across 3 seeds = 1,800 gold evaluations) and an exploratory 304-pair top-8 candidate atlas. We evaluate single-pass baselines (`A0`, `A1`), adversarial Red-Teaming (`A2`), a 6-stage **Mechanical Notary** (`A3`: schema `N1`, per-control quote grounding `N2`, stream-boundary physics `N3`, DAG tree structure `N4`, 3-family quorum `N5`, cached external precedent `N6` + `N6b` entailment), an offline deterministic ablation (`A2+mechN1-4`), and open-weight `Qwen3-30B-A3B` (`A4u`/`A4n`).

Our headline result is a sharp separation between mechanical grounding and threat-logic verification. Deterministic stages (`N1`–`N4`) cut Invalid Mapping Rate (`IMR`) by 88% (`0.087 -> 0.010`, raw $p=0.0014$, Holm $p=0.0168$), achieve zero `N3` false rejections, boost Plausible-Trap Rejection (`PTR`) to `0.938` (`A2+mechN1-4`), and lift open-weight `A4n` to `Acc=0.543`, `PTR=0.875`, $\kappa=0.944$. Conversely, Red-Teaming triples bypass recall (`0.152 -> 0.485`) at the cost of flipping `30.8%` of valid links into false bypasses. Post-hoc audits explain why: `N5` rejects only `4.0%` of wrong `A3` claims when generator-family seats split (`69.1%`), `N6b` shows `99.0%` of web receipts are tangential (`78.39%`) or self-citations (`20.60%`) with only `1.01%` (`2/199`) direct precedents, and a 40-item blind human audit yields `90%` agreement on traps but $\kappa=0.119$ 4-class agreement (`0.350` binary) due to `PARTIAL`/`BYPASS` ambiguity and 17 duplicate cross-stratum pairs. Every trend replicates on human-adjudicated labels, `150/150` unique bypass trees pass White Circle dual-use checks, and total LLM spend is `$9.33`.

---

## 3. Quantitative Highlights for Submission Form

- **Frozen Corpora & Held-Out Scale:** 60 SL5 v0.1 controls (12 families, 5 streams) × 38 RAND `RR-A2849-1` vectors (9 categories); `1,800` gold evaluations (`0` missing cells) + `304`-pair exploratory atlas.
- **Deterministic Guarantees (`N1`–`N4`):** `IMR` cut **-88%** (`0.087 -> 0.010`, raw $p=0.0014$, Holm $p=0.0168$); **`0` `N3` false rejections**; `PTR` lifted from `0.688` (`A2`) to **`0.938`** (`A2+mechN1-4`) and from `0.583` (`A4u`) to **`0.875`** (`A4n`, `Acc=0.543`, $\kappa=0.944$).
- **Candid Negative & Diagnostic Results:** All five pre-registered hypotheses (`H1`–`H5`) are `NOT SUPPORTED` or `UNTESTABLE` (`H2 uvr_f1`, $d=4, p_{\min}=0.125$) after Holm correction; Red-Team over-flipping hits `30.8%`; `N5` wrong-claim rejection is `4.0%`; `N6b` direct precedent rate is `1.01%` (`2/199`).
- **Blind Audit & Dual-Label Robustness:** `n=40` blind human audit (`90%` on plausible traps, $\kappa=0.119$ 4-class, $\kappa=0.350$ binary, `4/4` intra-rater duplicate consistency); all headline trends hold on human-adjudicated labels (`A0 0.550`, `A2+mechN1-4 0.517`, `A3 0.453`, `A4n 0.517`).
- **Exploratory Top-8 Atlas (`Recall@8=0.5067`):** `21 DIRECT`, `98 PARTIAL`, `107 RESIDUAL_BYPASS` (`B7=46`, `B2=34`, `B6=18`, `B3=6`, `B1/B4/B5=1` each), `78 UNRELATED`.
- **Dual-Use Safety & Efficiency:** **`150/150` (`100%`)** White Circle dual-use pass rate; **`$9.33`** total LLM spend (`OpenAI $3.39`, `Mistral $5.66`, `Anthropic $0.18`, `Nebius $0.09`).

---

## 4. Two-Minute Demo Walkthrough Script

- **0:00–0:25 (Hook & Architecture):** Show `paper_package/figures/fig1_notary_architecture.png`. State the core finding: *"When mapping SL5 controls to RAND weight-theft vectors, deterministic grounding catches structural and trust-boundary hallucinations—but grounding alone does not verify threat logic."*
- **0:25–0:55 (Live Terminal Verification):** Run `pytest -q` (`10/10` passing in `<0.3s`) and `python3 paper_package/verify_paper.py` (`30/30` verified numbers, `4/4` figures, `0` secrets). Show `paper_package/data/claims_ledger.csv` linking all 172 paper claims to `paper_metrics.json`.
- **0:55–1:30 (Held-Out Results & Audits):** Show `fig2_heldout_arms.png` and `fig3_notary_funnel_and_audits.png`. Highlight `IMR -88%`, `A2+mechN1-4` (`Acc=0.530, PTR=0.938`) beating full `A3` (`0.470`), open-weight `A4n` (`0.543, PTR=0.875`), and why `N5` (`4.0%` wrong catch) and `N6b` (`1.01%` direct precedent) expose the limits of semantic LLM judges and web search.
- **1:30–2:00 (Exploratory Atlas & Responsible Release):** Show `fig4_exploratory_atlas.png` (`B7=46, B2=34, B6=18` with `Recall@8=0.5067` caveat) and run `python3 scripts/publish_hf.py --dry-run` showing the tiered public (`sl5-redteam-notary-eval`) vs. gated (`sl5-redteam-bypass-trees-gated`) Hugging Face bundles with `150/150` White Circle compliance.

---

## 5. Responsible Disclosure Note to SL5 v0.1 Maintainers

> **Subject:** Exploratory Cross-Boundary Threat-Model Findings on SL5 Standard v0.1.4 (SL5-RedTeam Sprint)  
> **To:** SL5 Standard Maintainers (`standard@sl5.org`)  
>
> Hello SL5 Standard Team,  
>
> As part of the Apart Research Threat Intelligence & Threat Modelling Sprint (Dec 4–6, 2026), we mapped the 60 controls of SL5 Standard v0.1.4 against RAND's 38 model-weight attack vectors (`RR-A2849-1`) using an automated Architect–Red-Team–Notary pipeline (`U-Bryan/sl5-redteam`). We are sharing a brief advance summary of recurring architectural seam hypotheses surfaced in our exploratory 304-pair top-8 candidate atlas (`Stage-1 Recall@8 = 0.5067`, framed as *"no certified mitigation among top-8 candidates"*):  
>
> 1. **Supply-Chain / Provenance Subversion (`B7`, 46 candidate flags):** Repeated assumptions that prime-vendor diversity (`SR-3(1)`, `SC-29` "Rule of Two") implies sub-tier independence (shared silicon/IP cores or firmware toolchains) and that signed code provenance (`SR-11`, `SI-7(15)`) precludes upstream build-pipeline compromise.  
> 2. **Analog / Physical-Layer Seams (`B2`, 34 candidate flags):** Seams between digital egress/bandwidth bounds (`SC-7(10)`) and physical/maintenance channels (`PE-3`, `SC-8(5)`, `PE-19(1)`), particularly low-frequency power/thermal coupling and maintenance peripheral inspection.  
> 3. **Coercive Dependency & Crisis-Induced Relaxation (`B6`, 18 candidate flags):** Tension between dual-authorization / insider-threat rules (`AC-3(2)`, `PM-12`, `PS-3`) and emergency break-glass overrides or organizational/jurisdictional leverage (`RAND-35`, `RAND-37`, `RAND-38`), echoing SL5 Section 1.3 open questions on private-sector vetting limits.  
>
> All generated trees remain strictly at the control-assumption level (150/150 passed automated dual-use screening; zero exploit payloads). Public benchmarks strip step-by-step trees, and detailed trees are staged in a gated repository (`bryanUzoatu/sl5-redteam-bypass-trees-gated`) to which we would be glad to grant the SL5 team direct access.  
>
> Best regards,  
> Bryan Uzoatu (`U-Bryan/sl5-redteam`)
