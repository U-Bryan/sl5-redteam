---
license: apache-2.0
language:
  - en
pretty_name: SL5-RedTeam Notary Evaluation & Coverage Atlas (Public)
size_categories:
  - n<1K
task_categories:
  - text-classification
tags:
  - ai-safety
  - threat-modeling
  - sl5-standard
  - rand-rr-a2849-1
  - nist-800-53
  - mechanical-notary
---

# SL5-RedTeam: Notary-Verified Control Mapping & Coverage Atlas (Public Tier)

**Repository:** `bryanUzoatu/sl5-redteam-notary-eval`  
**Code & Paper:** `https://github.com/U-Bryan/sl5-redteam`  
**Gated Companion Dataset (Step-by-Step Bypass Trees):** `bryanUzoatu/sl5-redteam-bypass-trees-gated`

## Dataset Summary

This public tier contains the benchmark metadata, evaluation metrics, human blind-audit artifacts, precedent-entailment audit, White Circle dual-use audit summary, and **step-stripped** exploratory $60 \times 38$ top-8 coverage labels from *Grounding Is Not Threat-Logic Verification: Deterministic and Quorum Auditing for SL5-to-RAND Security Control Mappings* (Uzoatu, 2026).

To uphold responsible dual-use governance, all step-by-step compositional `RESIDUAL_BYPASS` trees (`B1`–`B7`) have been stripped from this public dataset and placed in the gated companion repository (`bryanUzoatu/sl5-redteam-bypass-trees-gated`).

## Included Files

| File | Description |
|---|---|
| `gold_benchmark_splits.json` | Split manifest separating the 20 P3 calibration items (`pilot_dev`) from the 100 untouched held-out test items (`heldout`), plus frozen SHA-256 corpus digests. |
| `gold_duplicate_audit.json` | Full audit of the 17 cross-stratum duplicate `(control_id, vector_id)` pair groups (`102` unique pairs across `120` rows). |
| `gold_adjudicated.json` | Sensitivity-analysis reference set applying the 40 blind human-audited labels (`4-class kappa=0.119`, `binary kappa=0.350`, `plausible_trap=90%`, intra-rater duplicate consistency `4/4=100%`). |
| `stage1_ranking.json` | Deterministic Stage-1 lexical+stream rankings of all 60 SL5 controls per RAND vector (`Recall@8 = 0.5067`). |
| `paper_metrics.json` | Complete held-out (`n=100 × 3` seeds) bootstrap CIs, permutation tests (`H1`–`H5`), Notary audits, `N5` quorum audits, and adjudicated sensitivity metrics. |
| `claims_ledger.csv` | 172 indexed empirical claims mapping each manuscript number to its exact JSON source path. |
| `n6_entailment_audit.json` | `N6b` entailment grades across 199 cached Tavily receipts (`1.01%` direct precedent, `78.39%` tangential domain hit, `20.60%` source self-citation). |
| `whitecircle_audit_summary.json` | Summary metadata from White Circle dual-use screening (`150/150` unique bypass trees passed, `0` flagged, `0` exploit payloads). |
| `exploratory_atlas_coverage_labels.json` | High-level coverage labels for the 304 evaluated top-8 SL5 × RAND pairs (`21 DIRECT`, `98 PARTIAL`, `107 RESIDUAL_BYPASS` seam class codes only, `78 UNRELATED`), with step-by-step trees stripped. |

## Headline Held-Out Numbers (`n=100`, 3 Seeds)

- **`A0` (`gpt-4.1`):** `Acc=0.547` (`0.550` adj), `Link F1=0.818`, `PTR=0.771`, `BDR=0.152`, `IMR=0.087`, `kappa=0.853`.
- **`A2+mechN1-4` (ablation):** `Acc=0.530` (`0.517` adj), `PTR=0.938`, `BDR=0.424`, `0` `N3` false rejections.
- **`A3` (Full Notary):** `Acc=0.470` (`0.453` adj), `IMR=0.010` (`-88%`, `p_IUT=0.0014`, `p_Holm=0.0168`), `PTR=0.875`, `BDR=0.485`, `UVR F1=0.415`.
- **`A4n` (`Qwen3-30B-A3B` + frontier Notary):** `Acc=0.543` (`0.517` adj), `PTR=0.875` (up from `0.583` in `A4u`), `kappa=0.944`.

## Limitations

1. All five pre-registered hypotheses (`H1`–`H5`) are `NOT SUPPORTED` or `UNTESTABLE AT alpha=0.05` after strict Holm correction; `IMR` and `PTR` improvements act as deterministic design guarantees enforced by `N1`–`N4`.
2. The exploratory 304-pair atlas covers top-8 lexical+stream candidates (`Recall@8 = 0.5067`) under an `O+M+Q` quorum containing two generator-family seats and should be read as *"no certified mitigation found among top-8 candidates."*

## Citation

```bibtex
@misc{uzoatu2026sl5redteam,
  author       = {Uzoatu, Bryan},
  title        = {Grounding Is Not Threat-Logic Verification: Deterministic and Quorum Auditing for SL5-to-RAND Security Control Mappings},
  year         = {2026},
  howpublished = {Apart Research Threat Intelligence \& Threat Modelling Sprint},
  url          = {https://github.com/U-Bryan/sl5-redteam}
}
```
