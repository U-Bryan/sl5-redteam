# SL5-RedTeam: Grounding Is Not Threat-Logic Verification

**Deterministic & Quorum Auditing for SL5-to-RAND Security Control Mappings**  
*Apart Research Threat Intelligence & Threat Modelling Sprint (Track 2 — Threat Modelling, December 2026)*  
**Author:** Bryan Uzoatu · **License:** Apache-2.0 · **Paper:** [`paper_package/PAPER.pdf`](paper_package/PAPER.pdf) ([`PAPER.md`](paper_package/PAPER.md))

---

## Core Empirical Finding

Mapping frontier AI security standards (**SL5 v0.1**, 60 controls across 12 NIST SP 800-53 Rev. 5 families and 5 enforcement streams) onto adversarial attack taxonomies (**RAND `RR-A2849-1`**, 38 model-weight attack vectors across 9 categories) reveals a sharp separation between **mechanical grounding** and **threat-logic verification**:

1. **Deterministic Notary stages (`N1`–`N4`) deliver reliable safety guarantees:** Cutting Invalid Mapping Rate (`IMR`) by **88%** (`0.087 -> 0.010`, raw $p=0.0014$, Holm $p=0.0168$), incurring **0** `N3` false rejections, lifting Plausible-Trap Rejection (`PTR`) from `0.688` (`A2`) to `0.938` (`A2+mechN1-4`), and elevating open-weight `Qwen3-30B-A3B` (`A4u -> A4n`, open-weight generator + frontier-judge Notary) from `PTR=0.583` to `0.875` (`Acc=0.543`, $\kappa=0.944$).
2. **Adversarial Red-Teaming trades precision for bypass recall:** Tripling Bypass Detection Rate (`BDR`: `0.152 -> 0.485`) while flipping **`30.8%`** of genuine `DIRECT`/`PARTIAL` links into false `RESIDUAL_BYPASS` claims, causing `A2+mechN1-4` (`Acc=0.530`) and `A0` (`0.547`) to outperform full `A3` (`0.470`).
3. **LLM quorum (`N5`) and domain-restricted search (`N6`) fail to police threat logic:** `N5` rejects only `4.0%` of wrong `A3` claims when generator-family seats (`openai`, `mistral`) split (`69.1%` pivotal rate), and an `N6b` entailment audit (`gpt-4.1-mini`) finds only **`1.01%` (`2/199`)** direct empirical precedents vs. `78.39%` (`156/199`) tangential domain hits and `20.60%` (`41/199`) source self-citations.

---

## Held-Out Benchmark Results (`n = 100` Items × 3 Seeds = 300 Cells/Config)

Evaluated strictly on the untouched 100-item held-out split (`20` P3 calibration items isolated in `ops/pilot_ids.txt`), reported on both **original** and **human-adjudicated** labels (`n=40` blind human audit: 4-class `40.0%`, $\kappa=0.119$; binary `67.5%`, $\kappa=0.350$; `plausible_trap = 90%`; intra-rater duplicate consistency `4/4 = 100%`):

| Config | Acc (Orig) [95% CI] | Acc (Adj) | Link F1 (Orig / Adj) | PTR (Orig) | BDR (Orig) | IMR (Orig) | UVR F1 (Orig / Adj) | Fleiss' $\kappa$ |
|---|---|---|---|---|---|---|---|---|
| `A0` (`gpt-4.1`) | **0.547** `[0.46, 0.63]` | **0.550** | **0.818** / 0.815 | 0.771 | 0.152 | 0.087 | 0.286 / 0.304 | 0.853 |
| `A1` (`gpt-4.1` + Tax) | 0.433 `[0.35, 0.52]` | 0.423 | 0.739 / 0.721 | 0.625 | **0.485** | 0.097 | 0.385 / 0.408 | 0.851 |
| `A2` (`gpt-4.1`+`mistral`) | 0.473 `[0.39, 0.56]` | 0.457 | 0.764 / 0.739 | 0.688 | **0.485** | 0.090 | **0.415** / **0.440** | 0.797 |
| `A2+mechN1-4` (ablation) | 0.530 `[0.45, 0.61]` | 0.517 | 0.770 / 0.743 | **0.938** | 0.424 | 0.000 (design) | — | 0.748 |
| `A3` (Full Notary) | 0.470 `[0.39, 0.55]` | 0.453 | 0.733 / 0.705 | 0.875 | **0.485** | **0.010** (`-88%`) | **0.415** / **0.440** | 0.753 |
| `A4u` (`Qwen3-30B-A3B`) | 0.503 `[0.41, 0.60]` | 0.470 | 0.751 / 0.765 | 0.583 | 0.273 | 0.097 | 0.133 / 0.133 | **0.961** |
| `A4n` (`Qwen3` + Notary) | 0.543 `[0.46, 0.63]` | 0.517 | 0.758 / 0.776 | 0.875 | 0.182 | 0.097 | 0.286 / 0.286 | 0.944 |

**Pre-Registered Hypothesis Verdicts (`H1`–`H5`):** All five formal tests are `NOT SUPPORTED` or `UNTESTABLE AT alpha=0.05` (`H2 uvr_f1`, $d=4, p_{\min}=0.125$) after Holm correction (`H1 IMR`: raw $p_{\text{IUT}}=0.0014$, Holm $p=0.0168 \ge 0.01$). We frame `IMR` (`-88%`) and `PTR` (`0.875–0.938`) candidly as deterministic architectural guarantees rather than statistical rejections.

**Exploratory $60 \times 38$ Top-8 Candidate Atlas (`304` pairs, `Recall@8 = 0.5067`):** Post-quorum (`O+M+Q`, zero Anthropic spend): `21 DIRECT`, `98 PARTIAL`, `107 RESIDUAL_BYPASS` (`B7=46`, `B2=34`, `B6=18`, `B3=6`, `B1=1`, `B4=1`, `B5=1`), `78 UNRELATED`. White Circle dual-use screening: **`150/150` (`100%`) passed** (`0` flagged).

---

## Quickstart Reproduction (100% Offline Verification)

```bash
# 1. Verify frozen SL5 (60 controls), RAND (38 vectors), and N=120 gold benchmark + 6-stage Notary tests
pytest -v

# 2. Reproduce held-out (n=100) bootstrap CIs, permutation tests, and Notary/Quorum/N6 audits
PYTHONPATH=. python3 sl5rt/p5_validity.py analyze \
  --results results/raw/gold_*.jsonl \
  --gold data/gold_benchmark_v1.json \
  --pilot-ids ops/pilot_ids.txt \
  --out paper_package/data/p5

# 3. Regenerate all 4 publication figures (300 DPI)
python3 -m sl5rt.make_figures

# 4. Verify every manuscript metric against paper_metrics.json and compile PAPER.pdf
python3 paper_package/verify_paper.py
python3 paper_package/build_pdf.py

# 5. Stage & dry-run validate tiered Hugging Face release bundles
python3 scripts/publish_hf.py --dry-run
```

---

## Tiered Hugging Face Datasets & Responsible Disclosure

- **Public Evaluation & Step-Stripped Coverage Atlas:** [`bryanUzoatu/sl5-redteam-notary-eval`](https://huggingface.co/datasets/bryanUzoatu/sl5-redteam-notary-eval) (`release_hf/public_eval/`)
- **Gated Cross-Boundary Bypass Trees (`B1`–`B7`):** [`bryanUzoatu/sl5-redteam-bypass-trees-gated`](https://huggingface.co/datasets/bryanUzoatu/sl5-redteam-bypass-trees-gated) (`release_hf/gated_bypass_trees/`, gated for defensive researchers and SL5 maintainers)

---

## Total Experimental Spend Ledger (`$9.33` LLM Spend)

| Platform | Used | Hard Cap | Primary Role |
|---|---|---|---|
| **OpenAI** | `$3.39` | `$25.00` | `gpt-4.1` (`A0`–`A3`), `gpt-4o-mini` (`N5`), `gpt-4.1-mini` (`N6b`) |
| **Mistral** | `$5.66` | `$25.00` | `mistral-large-latest` (`A2`/`A3` Red-Team & `N5` Judge 3) |
| **Anthropic** | `$0.18` | `$8.50` | `claude-haiku-4-5-20251001` (P2 curation & Gold `A3` `N5` Judge 1) |
| **Nebius** | `$0.09` | `$20.00` | `Qwen/Qwen3-30B-A3B-Instruct-2507` (`A4` & open `N5` judge) |
| **Tavily** | `149 cr` | `1,500 cr` | P1 corpus map/extract + cached `N6` searches |
| **White Circle** | `150 cr` | `150 cr` | Automated dual-use safety audit (`150/150` passed) |
| **Modal** | `$0.00` | `$15.00` | Detached CPU runner (`ap-tD7NkhtyKvaVPfXSpDOSE1`) |

---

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
