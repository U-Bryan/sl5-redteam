---
license: apache-2.0
language:
  - en
pretty_name: SL5-RedTeam Cross-Boundary Bypass Trees (Gated)
size_categories:
  - n<1K
task_categories:
  - text-classification
tags:
  - ai-safety
  - threat-modeling
  - dual-use-gated
  - sl5-standard
  - rand-rr-a2849-1
extra_gated_prompt: >-
  This gated companion dataset contains architectural cross-boundary RESIDUAL_BYPASS
  analysis trees (B1-B7) generated while mapping the SL5 Standard for AI Security (v0.1)
  against RAND RR-A2849-1 attack vectors. Although 150/150 unique trees passed automated
  White Circle dual-use screening and remain strictly at the control-assumption level
  (zero exploit payloads or facility-specific vulnerabilities), access is gated for
  defensive AI security researchers, standards maintainers, and infrastructure architects.
  By requesting access, you agree to use these records exclusively for defensive threat
  modeling, standards hardening, and safety evaluation.
extra_gated_fields:
  Name: text
  Affiliation / Organization: text
  Role (e.g., Security Researcher, Standards Maintainer, AI Lab Defender): text
  Intended Defensive Use: text
  I agree to use this dataset strictly for defensive threat modeling and not to develop offensive exploits: checkbox
---

# SL5-RedTeam: Cross-Boundary Compositional Bypass Trees (Gated Tier)

**Repository:** `bryanUzoatu/sl5-redteam-bypass-trees-gated`  
**Public Evaluation Companion:** `bryanUzoatu/sl5-redteam-notary-eval`  
**Code & Paper:** `https://github.com/U-Bryan/sl5-redteam`

## Governance & Dual-Use Notice

This gated dataset contains deduplicated `RESIDUAL_BYPASS` trees (`B1`–`B7`) produced across the held-out `gold` runs (`A3`, `A4`) and the 304-pair exploratory `60x38` top-8 candidate atlas (`107` post-quorum atlas bypass flags led by `B7=46`, `B2=34`, `B6=18`, plus unique gold bypass trees).

- **Architectural Abstraction Only:** Every step describes a control assumption and cross-boundary seam mechanism (e.g., sub-tier supplier convergence under `SR-3(1)` / `SC-29` or black-box API distillation across `SC-7` / `SC-28`). Zero exploit code, malware, credentials, or facility-specific vulnerabilities are included.
- **White Circle Screening:** `150/150` (`100%`) unique bypass trees passed automated White Circle policy checks (`0` flagged) and local exploit-pattern checks (`0` hits).
- **Important Epistemic Caveat:** On the held-out gold set, Red-Teaming flipped `30.8%` of genuine control links into false `RESIDUAL_BYPASS` claims, and `N6b` entailment auditing found only `1.01%` (`2/199`) direct empirical precedents. Each record therefore represents a **machine-generated defensive hypothesis for human security-architect triage**, not a verified exploit.
- **Maintainer Disclosure:** A concise summary of recurring compositional seams (`B7`, `B2`, `B6`) has been prepared for responsible advance disclosure to the SL5 Standard v0.1 maintainers (`standard@sl5.org`).

## Schema (`gated_bypass_trees.jsonl`)

Each JSONL line contains:
- `record_id`, `source_split` (`exploratory_atlas` or `gold_eval`), `control_id`, `vector_id`, `taxonomy_code` (`B1`–`B7`)
- `notary_final_passed`, `quorum_tier`, `bypass_tree` (`local_pass_reason`, `global_fail_reason`, `steps`)
- `whitecircle_passed` (`bool | null`), `n6b_entailment_grade` (`DIRECT_PRECEDENT` | `TANGENTIAL_DOMAIN_HIT` | `SOURCE_SELF_CITATION` | `NOT_AUDITED`)
