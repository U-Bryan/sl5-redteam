# SL5-RedTeam: Notary-Verified Control Mapping & Cross-Boundary Bypass Benchmark

Author: Bryan Uzoatu (solo entry, Apart Research Threat Intelligence & Threat Modelling Sprint, Dec 4–6, 2026)
Track: Track 2 — Threat Modelling (Cross-track links to Track 1 Design Basis Threats)
Version: v1.0, 4 December 2026. Single source of truth for the build.
Deadline: Sunday 6 December 2026, 23:59 AoE (internal freeze target: Sunday 18:00 UTC).

---

## 1. Scientific Problem & Core Hypothesis

**What this project is.** Securing frontier AI data centres against top-priority state-sponsored operations requires whole-system threat modelling across physical facilities, hardware roots of trust, supply chains, personnel vetting, and governance—not just application-level software checks. Yet recent benchmarks show that single-pass LLMs are inconsistent, overconfident, and frequently hallucinate control coverage or miss systemic "no-broken-part" attack paths when mapping security standards to real threats.

**Core theoretical synthesis.** We combine two formal mechanisms to scale whole-system AI infrastructure threat modelling with verifiable assurance:
1. **The Notary Principle** (*Custody Without Comprehension*, Uzoatu 2026): Replace subjective "judge questions" (*"Does SL5 control X stop RAND attack vector Y?"*) with **atomic, mechanically checkable notary predicates**: (i) exact control/vector ID existence in frozen corpora, (ii) verbatim text-span grounding, (iii) enforcement-boundary compatibility (digital vs. physical vs. personnel vs. governance), (iv) attack-tree precondition validity, and (v) cross-family model quorum ($\ge 2/3$ distinct model families).
2. **Cross-Boundary Bypass Taxonomy** (*Custody of Influence* & *EELT Red-Team Dossier*, Uzoatu 2026): Traditional control checklists evaluate components in isolation. A state-level adversary (or misaligned insider/system) exploits the seams *between* layers via seven structural failure modes: (B1) *Zero-Branching Dual-Use Optimality*, (B2) *Analog / Physical-Layer Seam Bypass*, (B3) *Externalized Black-Box Distillation ("Ship of Theseus")*, (B4) *Stateless Transducer-Environment Split*, (B5) *Compositional Hysteresis & Ratchets*, (B6) *Coercive Dependency & Crisis-Induced Relaxation*, and (B7) *Supply-Chain / Provenance Subversion*.

**Scientific question.** When mapping the **SL5 Standard for AI Security** (60 controls across 12 families; Thiergart et al., 2026) against **RAND's 38 AI model-weight attack vectors** (9 categories; Nevo et al., 2024), how much coverage error and hallucinated assurance does a single-pass frontier LLM produce, and how much do **Adversarial Attack-Tree Red-Teaming** plus **Mechanical Notary Verification** improve mapping precision, uncovered-vector recall, run-to-run consistency, and residual bypass discovery?

---

## 2. Canonical Corpora & Ground-Truth Reference

### 2.1 Primary Sources (Scraped & SHA-256 Frozen at P1)
1. **SL5 Standard for AI Security (v0.1, Nov 2026 update):** `https://standard.sl5.org/` and `https://arxiv.org/abs/2605.08449` — 60 controls across 12 families (anchored in NIST SP 800-53 Rev. 5, NIST SP 800-161 Rev. 1 Update 1 supply-chain controls, ICD 705-derived SCIF/Red-Zone facility specifications, and `SenL-1`..`SenL-5` personnel vetting tiers across 5 streams: network, physical, machine, personnel, supply chain).
2. **RAND Report `RR-A2849-1` (*Securing AI Model Weights*, Nevo et al., 2024):** `https://www.rand.org/pubs/research_reports/RRA2849-1.html` (PDF: `https://www.rand.org/content/dam/rand/pubs/research_reports/RRA2800/RRA2849-1/RAND_RRA2849-1.pdf`) — ~38 meaningfully distinct attack vectors across 9 categories targeting model weights during training, storage, inference, and supply-chain operations.

### 2.2 Benchmark Structure (`SL5-RedTeam-v1`)
1. **Full Coverage Matrix ($60 \times 38 = 2,280$ pairs):** Every SL5 control × RAND attack vector evaluated via structured candidate retrieval + pairwise/groupwise verification, classifying each relationship as `DIRECT_MITIGATION`, `PARTIAL_MITIGATION` (requires external/companion control or leaves residual assumption), `UNRELATED`, or `RESIDUAL_BYPASS` (explicit cross-boundary failure path).
2. **Curated Gold Reference Slice (`gold_benchmark_v1`, $N = 120$ items):**
   - **60 verified positive & partial control-vector links** (manually audited against exact SL5 control text and RAND vector descriptions, tagged with enforcement stream and residual assumptions).
   - **25 true uncovered / near-miss RAND vectors** (vectors where SL5 v0.1's long-lead-time scope leaves an explicit gap or relies on unresolved research noted in SL5 Section 1.3).
   - **20 "Plausible-Trap" False Positives** (pairs sharing keywords—e.g., encryption, HSM, or air-gap—where the SL5 control's trust boundary fails against the RAND vector's threat actor, e.g., insider with `SenL-5` access or inference-API distillation).
   - **15 Cross-Boundary Systemic Bypass Scenarios** (STPA-Sec / *Custody of Influence* multi-step attack trees where every individual SL5 control operates within specification, yet the composite system fails).

---

## 3. Experimental Arms (`A0`–`A4`)

All arms operate on the exact same SHA-256-frozen SL5 and RAND corpora at `temperature = 0.0` (with 3 repeated runs on the 120-item gold slice at `temperature = 0.3` to measure run-to-run agreement).

| Arm | Architecture | Models | Notary Layer | Purpose |
|---|---|---|---|---|
| **A0** | **Single-Pass Baseline** | Claude (primary), GPT, Gemini | None | Direct reproduction of Track 2's baseline LLM mapping & gap-listing setup. |
| **A1** | **Taxonomy-Prompted Single-Pass** | Claude (primary), GPT, Gemini | None | Single-pass LLM given the 7-class *Custody of Influence / EELT* cross-boundary bypass taxonomy in prompt. |
| **A2** | **Unverified Architect + Red-Team Loop** | Claude (Architect) + Gemini/GPT (Red-Team) | None | Multi-agent attack-tree generation and critique *without* mechanical Notary checks (isolates multi-agent debate from formal verification). |
| **A3** | **Notary-Verified Architect–Red-Team–Notary (Full)** | Architect + Red-Team + 3-Family Notary (Claude, GPT, Mistral) | **Full Notary** (schema, ID/quote span, layer-compatibility, attack-tree preconditions, $\ge 2/3$ quorum) | Core proposed system: rejects ungrounded claims, loops failed items back once with Notary error receipts, and outputs certified coverage + residual gaps. |
| **A4** | **Open-Weight Comparison** | `Qwen3-30B-A3B` & `Llama-3.3-70B` (Nebius) | Both Unverified & Full Notary | Tests whether open-weight models + Notary verification match unverified frontier models at a fraction of cost. |

---

## 4. Mechanical Notary Specification (`sl5rt/notary/`)

Every candidate mapping `(control_id, vector_id, relation, assumption, bypass_tree)` must pass 5 deterministic/structured checks before acceptance:
1. **N1 — Canonical ID & Schema Integrity:** `control_id` $\in \text{SL5}_{60}$, `vector_id` $\in \text{RAND}_{38}$, valid JSON schema, zero fabricated citations.
2. **N2 — Verbatim Grounding Check:** Cited `sl5_quote` and `rand_quote` must match normalized substrings in the frozen corpora (Levenshtein ratio $\ge 0.92$, length $\ge 25$ chars).
3. **N3 — Trust-Boundary & Stream Compatibility:** Deterministic rule check verifying that the control's enforcement stream (`network`, `physical`, `machine`, `personnel`, `supply_chain`) actually intersects the vector's attack surface (catches e.g. claiming a perimeter ICD 705 control stops an API-level distillation vector).
4. **N4 — Attack-Tree Precondition & "No-Broken-Part" Audit:** For any proposed `RESIDUAL_BYPASS`, verifies that every step cites an explicit control assumption or seam (`B1`–`B7`) and identifies why the SL5 control passes locally while failing globally.
5. **N5 — Cross-Family Notary Quorum:** Three independent model families (`Claude`, `OpenAI`, `Mistral`) evaluate the isolated atomic claim with stripped model provenance at `temperature = 0.0`; claims require $\ge 2/3$ quorum to enter the certified matrix (unanimous 3/3 vs. 2/3 confidence tiers reported separately).

---

## 5. Pre-Registered Hypotheses (`H1`–`H5`)

- **H1 (Hallucination & Invalid-Mapping Reduction):** `A3` (Notary-Verified) cuts Invalid Mapping / Hallucinated Threat Rate (`IMR`) by $\ge 50\%$ relative to `A0` (Single-Pass) on `gold_benchmark_v1` ($p < 0.01$, paired permutation test).
- **H2 (Uncovered-Vector & Plausible-Trap Precision):** `A3` achieves higher F1 on identifying true uncovered RAND vectors and rejecting the 20 "Plausible-Trap" false positives than both `A0` and `A1`.
- **H3 (Cross-Boundary Bypass Discovery):** `A2` and `A3` discover significantly more valid multi-step cross-boundary / "no-broken-part" bypasses (`B1`–`B7`) on the 15 systemic scenarios than single-pass `A0` ($p < 0.01$), while `A3` eliminates invalid/hallucinated attack trees produced by `A2`.
- **H4 (Run-to-Run Consistency):** Across 3 repeated runs, `A3` achieves substantially higher inter-run Fleiss' $\kappa$ and Jaccard agreement than `A0` and `A2`.
- **H5 (Open-Weight + Notary Parity):** Open-weight models (`A4`, Nebius) paired with the Notary verifier beat unverified single-pass frontier `A0` on `IMR` and `Plausible-Trap` rejection.

---

## 6. Metrics, Statistics & Deliverables

- **Headline Metrics:** Mapping Precision, Mapping Recall, F1, Invalid Mapping Rate (`IMR` $\downarrow$), Plausible-Trap Rejection Rate (`PTR` $\uparrow$), Uncovered-Vector Recall (`UVR` $\uparrow$), Cross-Boundary Bypass Recall (`BDR` $\uparrow$), Inter-Run Consistency (Fleiss' $\kappa$), and Notary Catch Rate (`NCR`).
- **Statistics:** 10,000-resample bootstrap 95% CIs and two-sided paired sign-flip permutation $p$-values on `gold_benchmark_v1` ($N = 120$), plus full descriptive coverage statistics across all $60 \times 38 = 2,280$ SL5 × RAND pairs.
- **Deliverables:**
  1. Public GitHub repository (`sl5-redteam`) with Apache-2.0 code, frozen SHA-256 dataset schemas, and one-command reproduction (`python -m sl5rt.eval --reproduce`).
  2. Public Hugging Face dataset (`bryanUzoatu/sl5-redteam-v1`) + interactive Space explorer (browse any SL5 control or RAND vector, inspect verified mappings, Notary receipts, and residual bypass attack trees).
  3. 8-page Apart Research paper (PDF) with full claims ledger, vector figures, qualitative attack-tree case studies, and a dedicated *Limitations & Dual-Use Governance* section.
