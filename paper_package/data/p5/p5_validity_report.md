# P5 validity report

Records: 2160 pair-level, 684 vector-level. Splits: heldout n=100, pilot_dev n=20, all n=120.

## Warnings

- A4n's N5 quorum contains frontier judges: H5 is 'open-weight generator + frontier-judge Notary', not an open-weight system.
- Vector-level gold_uncovered not logged; derived heuristically from the gold file.

## 1. Completeness (all items)

| config | seeds | missing cells | items complete | duplicates | unparseable | valid logged | notary logged |
|---|---|---|---|---|---|---|---|
| A0|gpt-4.1 | 3 | 0 | 120 | 0 | 0 | True | False |
| A1|gpt-4.1 | 3 | 0 | 120 | 0 | 0 | True | False |
| A2|gpt-4.1+mistral-large-latest | 3 | 0 | 120 | 0 | 0 | True | False |
| A3|gpt-4.1+mistral-large-latest+Notary | 3 | 0 | 120 | 0 | 0 | True | True |
| A4n|Qwen/Qwen3-30B-A3B-Instruct-2507 | 3 | 0 | 120 | 0 | 0 | True | True |
| A4u|Qwen/Qwen3-30B-A3B-Instruct-2507 | 3 | 0 | 120 | 0 | 0 | True | False |

## 2. Headline — held-out split (n=100), 95% stratified item-bootstrap CIs

Seeds are pooled within item; items are the resampling unit. `+mechN1-4` and `-norepair` rows are offline ablations rebuilt from logs.

| config | acc | macro_f1 | link_f1 | anyrel_f1 | bypass_p | bdr | bypass_f1 | ptr | gap_acc | imr | fleiss_kappa | raw_agree |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A0|gpt-4.1 | 0.547 [0.46, 0.63] | 0.476 [0.39, 0.56] | 0.818 [0.76, 0.87] | 0.906 [0.86, 0.95] | 0.122 [0.00, 0.29] | 0.152 [0.00, 0.36] | 0.135 [0.00, 0.31] | 0.771 [0.56, 0.94] | 0.667 [0.48, 0.86] | 0.087 [0.04, 0.14] | 0.853 [0.78, 0.92] | 0.903 [0.85, 0.95] |
| A1|gpt-4.1 | 0.433 [0.35, 0.52] | 0.422 [0.34, 0.50] | 0.739 [0.64, 0.82] | 0.857 [0.82, 0.90] | 0.145 [0.07, 0.23] | 0.485 [0.21, 0.76] | 0.224 [0.10, 0.35] | 0.625 [0.40, 0.83] | 0.413 [0.22, 0.62] | 0.097 [0.05, 0.15] | 0.851 [0.78, 0.91] | 0.893 [0.85, 0.94] |
| A2|gpt-4.1+mistral-large-latest | 0.473 [0.39, 0.56] | 0.455 [0.37, 0.53] | 0.764 [0.68, 0.84] | 0.871 [0.83, 0.91] | 0.162 [0.08, 0.25] | 0.485 [0.21, 0.76] | 0.242 [0.11, 0.37] | 0.688 [0.44, 0.88] | 0.476 [0.29, 0.67] | 0.090 [0.04, 0.14] | 0.797 [0.72, 0.86] | 0.853 [0.80, 0.90] |
| A3|gpt-4.1+mistral-large-latest+Notary | 0.470 [0.39, 0.55] | 0.428 [0.35, 0.50] | 0.733 [0.63, 0.82] | 0.882 [0.84, 0.92] | 0.170 [0.09, 0.26] | 0.485 [0.24, 0.73] | 0.252 [0.13, 0.38] | 0.875 [0.71, 1.00] | 0.571 [0.38, 0.75] | 0.010 [0.00, 0.03] | 0.753 [0.67, 0.83] | 0.827 [0.77, 0.88] |
| A4n|Qwen/Qwen3-30B-A3B-Instruct-2507 | 0.543 [0.46, 0.63] | 0.471 [0.38, 0.56] | 0.758 [0.68, 0.83] | 0.887 [0.84, 0.93] | 0.140 [0.00, 0.33] | 0.182 [0.00, 0.45] | 0.158 [0.00, 0.35] | 0.875 [0.69, 1.00] | 0.651 [0.44, 0.84] | 0.097 [0.05, 0.15] | 0.944 [0.90, 0.98] | 0.960 [0.93, 0.99] |
| A4u|Qwen/Qwen3-30B-A3B-Instruct-2507 | 0.503 [0.41, 0.60] | 0.459 [0.37, 0.55] | 0.751 [0.67, 0.82] | 0.877 [0.83, 0.92] | 0.184 [0.00, 0.37] | 0.273 [0.00, 0.55] | 0.220 [0.00, 0.42] | 0.583 [0.33, 0.81] | 0.619 [0.43, 0.81] | 0.097 [0.05, 0.15] | 0.961 [0.92, 0.99] | 0.973 [0.95, 0.99] |
| A2+mechN1-4|gpt-4.1+mistral-large-latest | 0.530 [0.45, 0.61] | 0.485 [0.41, 0.56] | 0.770 [0.68, 0.84] | 0.896 [0.86, 0.93] | 0.171 [0.08, 0.27] | 0.424 [0.18, 0.67] | 0.243 [0.11, 0.38] | 0.938 [0.81, 1.00] | 0.603 [0.43, 0.78] | — | 0.748 [0.67, 0.82] | 0.813 [0.75, 0.87] |

## 3. Where the errors go (held-out)

`flip_link_to_bypass`: gold D/P predicted RESIDUAL_BYPASS (Red-Team over-flip). `drop_link_to_unrelated`: gold D/P predicted UNRELATED (includes Notary collapse). High `pred_U_share` with high PTR/UVR means abstention, not discrimination.

| config | flip_link_to_bypass | drop_link_to_unrelated | strength_acc | pred_U_share | pred_B_share |
|---|---|---|---|---|---|
| A0|gpt-4.1 | 0.115 [0.04, 0.19] | 0.019 [0.00, 0.06] | 0.593 [0.46, 0.73] | 0.283 [0.22, 0.34] | 0.137 [0.08, 0.20] |
| A1|gpt-4.1 | 0.308 [0.19, 0.43] | 0.019 [0.00, 0.06] | 0.552 [0.41, 0.70] | 0.207 [0.14, 0.27] | 0.367 [0.28, 0.46] |
| A2|gpt-4.1+mistral-large-latest | 0.276 [0.17, 0.38] | 0.019 [0.00, 0.06] | 0.573 [0.43, 0.72] | 0.230 [0.17, 0.29] | 0.330 [0.25, 0.41] |
| A3|gpt-4.1+mistral-large-latest+Notary | 0.308 [0.19, 0.43] | 0.058 [0.01, 0.12] | 0.475 [0.33, 0.62] | 0.307 [0.25, 0.36] | 0.313 [0.24, 0.39] |
| A4n|Qwen/Qwen3-30B-A3B-Instruct-2507 | 0.154 [0.06, 0.27] | 0.083 [0.02, 0.16] | 0.622 [0.47, 0.77] | 0.330 [0.27, 0.39] | 0.143 [0.08, 0.21] |
| A4u|Qwen/Qwen3-30B-A3B-Instruct-2507 | 0.154 [0.06, 0.27] | 0.045 [0.00, 0.10] | 0.600 [0.45, 0.75] | 0.247 [0.18, 0.31] | 0.163 [0.09, 0.24] |
| A2+mechN1-4|gpt-4.1+mistral-large-latest | 0.276 [0.17, 0.38] | 0.038 [0.01, 0.08] | 0.579 [0.43, 0.72] | 0.320 [0.27, 0.37] | 0.273 [0.20, 0.35] |

## 4. Pre-registered tests

Paired item-level randomisation test (two-sided; exact when <=12 items differ). Against both A0 models the p-value is the intersection-union max. Holm across all rows. `d` = items where the two arms differ; with d items the smallest attainable p is 2^(1-d).

| H | metric | treatment | vs control(s) | p (IUT) | p (Holm) | verdict |
|---|---|---|---|---|---|---|
| H1 | imr | A3|gpt-4.1+mistral-large-latest+Notary | A0|gpt-4.1: Δ=-0.077  [-0.12, -0.04] d=55 p=0.0014 (MC 10000) rel=0.88 | 0.0014 | 0.0168 | NOT SUPPORTED (Holm p=0.0168 >= 0.01) |
| H2 | ptr | A3|gpt-4.1+mistral-large-latest+Notary | A0|gpt-4.1: Δ=0.104  [-0.08, 0.31] d=55 p=0.5019 (MC 10000) | 0.5019 | 1.0000 | NOT SUPPORTED (Holm p=1 >= 0.05) |
| H2 | ptr | A3|gpt-4.1+mistral-large-latest+Notary | A1|gpt-4.1: Δ=0.250  [0.02, 0.50] d=44 p=0.0846 (MC 10000) | 0.0846 | 0.7613 | NOT SUPPORTED (Holm p=0.761 >= 0.05) |
| H2 | uvr_f1 | A3|gpt-4.1+mistral-large-latest+Notary | A0|gpt-4.1: Δ=0.129  [0.04, 0.22] d=4 p=0.1250 (exact 2^4) | 0.1250 | 0.8750 | UNTESTABLE AT a=0.05 (only 4 items differ; min p=0.125) |
| H2 | uvr_f1 | A3|gpt-4.1+mistral-large-latest+Notary | A1|gpt-4.1: Δ=0.030  [0.00, 0.11] d=1 p=1.0000 (exact 2^1) | 1.0000 | 1.0000 | UNTESTABLE AT a=0.05 (only 1 items differ; min p=1) |
| H3 | bdr | A2|gpt-4.1+mistral-large-latest | A0|gpt-4.1: Δ=0.333  [0.12, 0.58] d=45 p=0.0650 (MC 10000) | 0.0650 | 0.7149 | NOT SUPPORTED (Holm p=0.715 >= 0.01) |
| H3 | bdr | A3|gpt-4.1+mistral-large-latest+Notary | A0|gpt-4.1: Δ=0.333  [0.06, 0.61] d=55 p=0.0956 (MC 10000) | 0.0956 | 0.7647 | NOT SUPPORTED (Holm p=0.765 >= 0.01) |
| H3 | bypass_p | A3|gpt-4.1+mistral-large-latest+Notary | A2|gpt-4.1+mistral-large-latest: Δ=0.009  [-0.04, 0.06] d=50 p=0.7936 (MC 10000) | 0.7936 | 1.0000 | NOT SUPPORTED (Holm p=1 >= 0.01) |
| H4 | fleiss_kappa | A3|gpt-4.1+mistral-large-latest+Notary | A0|gpt-4.1: Δ=-0.101  [-0.21, 0.00] d=55 p=0.0665 (MC 10000) | 0.0665 | 0.7149 | NOT SUPPORTED (wrong direction vs >=1 control) |
| H4 | fleiss_kappa | A3|gpt-4.1+mistral-large-latest+Notary | A2|gpt-4.1+mistral-large-latest: Δ=-0.044  [-0.13, 0.04] d=50 p=0.2782 (MC 10000) | 0.2782 | 1.0000 | NOT SUPPORTED (wrong direction vs >=1 control) |
| H5 | imr | A4n|Qwen/Qwen3-30B-A3B-Instruct-2507 | A0|gpt-4.1: Δ=0.010  [-0.05, 0.07] d=57 p=0.8387 (MC 10000) | 0.8387 | 1.0000 | NOT SUPPORTED (wrong direction vs >=1 control) |
| H5 | ptr | A4n|Qwen/Qwen3-30B-A3B-Instruct-2507 | A0|gpt-4.1: Δ=0.104  [-0.12, 0.33] d=57 p=0.6237 (MC 10000) | 0.6237 | 1.0000 | NOT SUPPORTED (Holm p=1 >= 0.05) |

## 5. UVR at vector level

Vectors: 13 gold-uncovered, 5 gold-covered (gold derived heuristically from the gold file).

| config | uvr_f1 | uvr_recall | uvr_precision | covered_spec |
|---|---|---|---|---|
| A0|gpt-4.1 | 0.286 [0.00, 0.53] | 0.179 [0.00, 0.38] | 0.700 [0.18, 1.00] | 0.800 [0.40, 1.00] |
| A1|gpt-4.1 | 0.385 [0.09, 0.63] | 0.256 [0.05, 0.49] | 0.769 [0.33, 1.00] | 0.800 [0.40, 1.00] |
| A2|gpt-4.1+mistral-large-latest | 0.415 [0.12, 0.67] | 0.282 [0.08, 0.54] | 0.786 [0.40, 1.00] | 0.800 [0.40, 1.00] |
| A3|gpt-4.1+mistral-large-latest+Notary | 0.415 [0.13, 0.66] | 0.282 [0.08, 0.51] | 0.786 [0.40, 1.00] | 0.800 [0.40, 1.00] |
| A4n|Qwen/Qwen3-30B-A3B-Instruct-2507 | 0.286 [0.00, 0.55] | 0.179 [0.00, 0.38] | 0.700 [0.10, 1.00] | 0.800 [0.40, 1.00] |
| A4u|Qwen/Qwen3-30B-A3B-Instruct-2507 | 0.133 [0.00, 0.38] | 0.077 [0.00, 0.23] | 0.500 [0.00, 1.00] | 0.800 [0.40, 1.00] |

## 6. The Notary as a certifier

Rejected claims are abstentions, not evidence of UNRELATED. Compare certified accuracy with A0 answering only the items its own runs agree on most, at the same coverage (free: uses the A0 runs you already have).

| certifier | coverage | certified acc | acc (abstain→U) | A0 acc at same coverage | Δ [95% CI] |
|---|---|---|---|---|---|
| A3|gpt-4.1+mistral-large-latest+Notary | 0.943 | 0.466 | 0.470 | 0.564 | -0.097 [-0.18, 0.00] |
| A4n|Qwen/Qwen3-30B-A3B-Instruct-2507 | 0.880 | 0.515 | 0.543 | 0.568 | -0.053 [-0.18, 0.06] |
| A2+mechN1-4|gpt-4.1+mistral-large-latest | 0.910 | 0.509 | 0.530 | 0.571 | -0.062 [-0.14, 0.02] |

## 7. Notary audit (claim level)

A claim is the relation the generator asserted before the Notary ruled. Catch rate = wrong claims rejected; false-reject rate = right claims rejected (that cost lands in `drop_link_to_unrelated` and BDR).

### A3|gpt-4.1+mistral-large-latest+Notary

| claim type | right | wrong | catch rate (wrong→rejected) | false-reject rate (right→rejected) | precision before | precision after |
|---|---|---|---|---|---|---|
| link claims (D/P) | 79 | 67 | 0.000 | 0.000 | 0.541 | 0.541 |
| bypass claims (B) | 18 | 85 | 0.082 | 0.111 | 0.175 | 0.170 |
| all claims | 97 | 152 | 0.046 | 0.021 | 0.390 | 0.396 |

| first failing stage | rejected RIGHT claims | rejected wrong claims |
|---|---|---|
| N2 | 2 | 1 |
| N5 | 0 | 6 |

| stage | only this stage rejects | of which right claims |
|---|---|---|
| N1 | 0 | 0 |
| N2 | 3 | 2 |
| N3 | 0 | 0 |
| N4 | 0 | 0 |
| N5 | 6 | 0 |
| N6 | 0 | 0 |

N3 false rejections: 0. Wrong claims certified: 145 (of which bypass claims on gold links: 48). Item lists are in the JSON.

### A4n|Qwen/Qwen3-30B-A3B-Instruct-2507

| claim type | right | wrong | catch rate (wrong→rejected) | false-reject rate (right→rejected) | precision before | precision after |
|---|---|---|---|---|---|---|
| link claims (D/P) | 111 | 102 | 0.176 | 0.045 | 0.521 | 0.558 |
| bypass claims (B) | 9 | 40 | 0.075 | 0.333 | 0.184 | 0.140 |
| all claims | 120 | 142 | 0.148 | 0.067 | 0.458 | 0.481 |

| first failing stage | rejected RIGHT claims | rejected wrong claims |
|---|---|---|
| N1 | 0 | 1 |
| N2 | 7 | 5 |
| N3 | 0 | 15 |
| N5 | 1 | 0 |

| stage | only this stage rejects | of which right claims |
|---|---|---|
| N1 | 1 | 0 |
| N2 | 12 | 7 |
| N3 | 15 | 0 |
| N4 | 0 | 0 |
| N5 | 1 | 1 |
| N6 | 0 | 0 |

N3 false rejections: 0. Wrong claims certified: 121 (of which bypass claims on gold links: 24). Item lists are in the JSON.

## 8. N5 quorum audit

With 2-of-3 and two generator-family seats, the third judge decides only when the generator families split (pivotal rate).

### A3|gpt-4.1+mistral-large-latest+Notary

Pivotal rate of the independent judge (generator families split): 0.691

| N5 rule | n | pass rate on right claims | reject rate on wrong claims | agreement w/ as-run | κ w/ as-run |
|---|---|---|---|---|---|
| as run: majority(claude,openai,mistral) | 246 | 1.000 | 0.040 | — | — |
| generators only: unanimous(openai,mistral) | 246 | 0.516 | 0.821 | 0.333 | 0.022 |
| leave-self-out: majority(claude,qwen) | 246 | 0.989 | 0.040 | 0.996 | 0.921 |
| full-matrix quorum: majority(openai,mistral,qwen) | 246 | 1.000 | 0.000 | 0.976 | 0.000 |

### A4n|Qwen/Qwen3-30B-A3B-Instruct-2507

No judge in this quorum is also a generator for this arm.

| N5 rule | n | pass rate on right claims | reject rate on wrong claims | agreement w/ as-run | κ w/ as-run |
|---|---|---|---|---|---|
| as run: majority(openai,mistral) | 234 | 0.221 | 0.826 | — | — |
| full-matrix quorum: majority(openai,mistral,qwen) | 234 | 0.991 | 0.000 | 0.201 | 0.002 |

## 9. N6 receipts

### A3|gpt-4.1+mistral-large-latest+Notary

Bypass claims reaching N6: 94. N6 pass rate on right claims 1.000 vs wrong claims 1.000 (similar rates = N6 does not discriminate). Receipts citing the benchmark's own sources: 0.181 (among passes 0.181).

### A4n|Qwen/Qwen3-30B-A3B-Instruct-2507

Bypass claims reaching N6: 43. N6 pass rate on right claims 1.000 vs wrong claims 1.000 (similar rates = N6 does not discriminate). Receipts citing the benchmark's own sources: — (among passes —).

## 10. Pilot / dev split (n=20) — calibration set, not evidence

| config | acc | macro_f1 | link_f1 | anyrel_f1 | bypass_p | bdr | bypass_f1 | ptr | gap_acc | imr | fleiss_kappa | raw_agree |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A0|gpt-4.1 | 0.533 | 0.411 | 0.764 | 0.904 | 0.500 | 0.250 | 0.333 | 1.000 | 0.667 | 0.033 | 0.943 | 0.967 |
| A1|gpt-4.1 | 0.500 | 0.400 | 0.667 | 0.880 | 0.333 | 0.500 | 0.400 | 0.750 | 0.750 | 0.100 | 1.000 | 1.000 |
| A2|gpt-4.1+mistral-large-latest | 0.467 | 0.380 | 0.667 | 0.857 | 0.300 | 0.500 | 0.375 | 0.583 | 0.750 | 0.100 | 0.949 | 0.967 |
| A3|gpt-4.1+mistral-large-latest+Notary | 0.533 | 0.407 | 0.682 | 0.901 | 0.333 | 0.417 | 0.370 | 0.917 | 0.833 | 0.000 | 0.849 | 0.900 |
| A4n|Qwen/Qwen3-30B-A3B-Instruct-2507 | 0.517 | 0.429 | 0.565 | 0.800 | 0.000 | 0.000 | 0.000 | 0.750 | 1.000 | 0.050 | 0.825 | 0.883 |
| A4u|Qwen/Qwen3-30B-A3B-Instruct-2507 | 0.483 | 0.429 | 0.596 | 0.783 | 0.000 | 0.000 | 0.000 | 0.500 | 1.000 | 0.050 | 0.878 | 0.917 |
| A2+mechN1-4|gpt-4.1+mistral-large-latest | 0.467 | 0.353 | 0.571 | 0.845 | 0.353 | 0.500 | 0.414 | 0.833 | 0.750 | — | 0.951 | 0.967 |
