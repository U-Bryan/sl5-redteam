"""Build and verify the N=120 stratified gold benchmark (data/gold_benchmark_v1.json)."""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sl5rt.notary.verifier import (
    BYPASS_TAXONOMY,
    MechanicalNotary,
    _check_and_record_llm_budget,
    _record_llm_spend,
)

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"


def _pick_sentence(text: str, keyword: str = "", min_len: int = 45, max_len: int = 240) -> str:
    """Return a clean verbatim substring from text (>= min_len chars) matching keyword if possible."""
    clean = re.sub(r"\s+", " ", text.strip())
    # Split on sentence boundaries
    parts = re.split(r"(?<=[.;])\s+", clean)
    if keyword:
        kw = keyword.lower()
        for p in parts:
            if kw in p.lower() and len(p) >= min_len:
                return p[:max_len].strip()
    for p in parts:
        if len(p) >= min_len:
            return p[:max_len].strip()
    return clean[:max_len].strip()


# 60 Verified Positive & Partial Links (30 DIRECT_MITIGATION, 30 PARTIAL_MITIGATION)
# Stratified across all 12 SL5 families (AC, CM, IA, IR, PE, PM, PS, RA, SA, SR, SC, SI)
# and all 9 RAND categories.
VERIFIED_LINKS: list[tuple[str, str, str, str, str, str]] = [
    # (control_id, vector_id, relation, sl5_kw, rand_kw, assumption)
    # --- AC (Access Control) ---
    ("AC-2", "RAND-07", "DIRECT_MITIGATION", "accounts", "exposed", "Requires timely automated revocation and credential hygiene."),
    ("AC-2", "RAND-15", "PARTIAL_MITIGATION", "account", "authentication", "Reduces shadow accounts; still requires eliminating legacy fallback auth paths."),
    ("AC-2(13)", "RAND-34", "PARTIAL_MITIGATION", "high-risk", "bribe", "Disables accounts once insider risk is detected, but cannot prevent pre-detection compromise."),
    ("AC-3", "RAND-08", "DIRECT_MITIGATION", "logical access", "escalat", "Requires correct RBAC/MAC policy configuration with no privilege escalation flaws."),
    ("AC-3(2)", "RAND-38", "PARTIAL_MITIGATION", "dual authorization", "approved", "Forces two-person integrity on privileged actions; fails only under multi-insider collusion."),
    ("AC-4", "RAND-21", "DIRECT_MITIGATION", "information", "air-gap", "Enforces strict unidirectional or allow-listed cross-domain boundary flows."),
    ("AC-4(9)", "RAND-17", "PARTIAL_MITIGATION", "human reviews", "supply chain", "Quarantines external data/artifacts pending human review; limited by reviewer discernment."),
    ("AC-4(15)", "RAND-21", "PARTIAL_MITIGATION", "unsanctioned", "air-gap", "Detects covert/steganographic channels across domains; incomplete against novel encodings."),
    # --- CM (Configuration Management) ---
    ("CM-7", "RAND-01", "DIRECT_MITIGATION", "mission", "patch", "Minimizes attack surface by disabling unnecessary services and unpatched utilities."),
    ("CM-7", "RAND-13", "PARTIAL_MITIGATION", "configure", "configuration", "Reduces surface area; requires continuous drift auditing to catch misconfigurations."),
    ("CM-7(5)", "RAND-16", "DIRECT_MITIGATION", "permit-by-exception", "ML", "Blocks unauthorized binaries and unsigned ML scripts inside Weight Enclaves."),
    ("CM-7(5)", "RAND-18", "PARTIAL_MITIGATION", "deny-all", "prompt", "Restricts executable interpreters on host, though sandboxed tool execution still needs isolation."),
    # --- IA (Identification and Authentication) ---
    ("IA-3", "RAND-25", "DIRECT_MITIGATION", "authenticate", "portable", "Blocks unauthorized USB/PCIe devices from authenticating to enclave hosts."),
    ("IA-3", "RAND-26", "PARTIAL_MITIGATION", "devices", "other locations", "Prevents rogue device attachment; requires hardware attestation keys remain uncompromised."),
    # --- IR (Incident Response) ---
    ("IR-4", "RAND-02", "PARTIAL_MITIGATION", "incident", "patched", "Contains active exploitation after detection; cannot prevent initial 1-day entry alone."),
    ("IR-4", "RAND-14", "PARTIAL_MITIGATION", "incident", "copies", "Supports tracking and containment of leaked weight copies post-incident."),
    # --- PE (Physical and Environmental Protection) ---
    ("PE-2", "RAND-24", "DIRECT_MITIGATION", "authorized access", "physical access", "Restricts Red Zone physical entry rosters to vetted personnel."),
    ("PE-2(3)", "RAND-24", "DIRECT_MITIGATION", "unescorted", "physical", "Enforces two-person/escorted access inside Weight Enclave rooms."),
    ("PE-3", "RAND-27", "PARTIAL_MITIGATION", "entry and exit", "evasion", "Controls physical ingress/egress; assumes physical access control electronics are not subverted."),
    ("PE-3", "RAND-29", "PARTIAL_MITIGATION", "physical access", "armed", "Delays physical intrusion via hardened doors and guards; extreme armed force requires response support."),
    ("PE-3(8)", "RAND-27", "DIRECT_MITIGATION", "vestibules", "evasion", "Mantrap vestibules defeat tailgating and single-badge physical bypass."),
    ("PE-19", "RAND-22", "DIRECT_MITIGATION", "emanations", "TEMPEST", "Mitigates electromagnetic side-channel leakage from compute hardware."),
    ("PE-19(1)", "RAND-22", "DIRECT_MITIGATION", "emissions", "emanations", "Applies NSA 94-106 / national TEMPEST shielding to rack enclosures."),
    # --- PM (Program Management) ---
    ("PM-12", "RAND-34", "PARTIAL_MITIGATION", "insider threat", "bribe", "Establishes cross-discipline insider detection; cannot guarantee preemption of covert recruitment."),
    ("PM-12", "RAND-35", "PARTIAL_MITIGATION", "insider", "extortion", "Monitors anomalous insider behavior triggered by coercion or extortion."),
    # --- PS (Personnel Security) ---
    ("PS-2", "RAND-36", "PARTIAL_MITIGATION", "risk designation", "placement", "Maps sensitive roles to SenL vetting tiers; limited by depth of private background checks."),
    ("PS-3", "RAND-36", "PARTIAL_MITIGATION", "screen", "placement", "Screens candidates prior to access; SL5 Section 1.3 notes private vetting limits vs state placement."),
    ("PS-6", "RAND-35", "PARTIAL_MITIGATION", "agreements", "extortion", "Establishes legal/reporting obligations; deterrence weakens under severe state coercion."),
    # --- RA (Risk Assessment) ---
    ("RA-3", "RAND-13", "PARTIAL_MITIGATION", "risk assessment", "configuration", "Identifies architectural misconfigurations and threat paths periodically."),
    ("RA-3", "RAND-16", "PARTIAL_MITIGATION", "threats", "vulnerabilities", "Tracks emerging ML stack vulnerabilities; relies on timely remediation pipelines."),
    # --- SA (System and Services Acquisition) ---
    ("SA-4", "RAND-31", "DIRECT_MITIGATION", "acquisition", "equipment", "Embeds hardware attestation and tamper-protection requirements into procurement."),
    ("SA-11", "RAND-11", "DIRECT_MITIGATION", "testing", "vulnerabilities", "Requires post-design developer security testing of access control components."),
    ("SA-17", "RAND-11", "DIRECT_MITIGATION", "architecture", "access control", "Mandates security architecture specifications for critical control systems."),
    ("SA-20", "RAND-10", "PARTIAL_MITIGATION", "custom", "backdoors", "Custom reimplementation reduces off-the-shelf backdoor risk; relies on trusted developer team."),
    ("SA-21", "RAND-33", "PARTIAL_MITIGATION", "developer", "vendors", "Requires screening of external developers with access to critical components."),
    # --- SR (Supply Chain Risk Management) ---
    ("SR-3", "RAND-31", "DIRECT_MITIGATION", "supply chain", "equipment", "Establishes end-to-end supply chain controls for datacenter hardware and services."),
    ("SR-3(1)", "RAND-10", "PARTIAL_MITIGATION", "diverse", "backdoor", "Supply base diversity (Rule of Two) prevents single-vendor backdoor monopoly."),
    ("SR-3(3)", "RAND-33", "PARTIAL_MITIGATION", "sub-tier", "vendors", "Flows security requirements down to sub-tier contractors; enforcement depends on auditability."),
    ("SR-5", "RAND-31", "DIRECT_MITIGATION", "acquisition", "hardware", "Uses vetted acquisition strategies to guard against compromised GPU/server procurement."),
    ("SR-5(2)", "RAND-17", "PARTIAL_MITIGATION", "prior to selection", "supply chain", "Evaluates ML dependencies/suppliers prior to acceptance into the enclave."),
    ("SR-6", "RAND-33", "DIRECT_MITIGATION", "assessments", "vendors", "Conducts continuous supplier security reviews for vendors with system access."),
    ("SR-9", "RAND-28", "DIRECT_MITIGATION", "tamper", "hardware", "Applies tamper-evident seals and physical anti-tamper protections on hardware."),
    ("SR-9(1)", "RAND-31", "DIRECT_MITIGATION", "life cycle", "equipment", "Maintains tamper resistance across manufacturing, transit, and installation."),
    ("SR-10", "RAND-28", "DIRECT_MITIGATION", "inspection", "hardware", "Inspects critical hardware components for physical implants or modification."),
    ("SR-11", "RAND-32", "DIRECT_MITIGATION", "authenticity", "code", "Detects counterfeit or substituted components and verifies provenance."),
    ("SR-13", "RAND-31", "PARTIAL_MITIGATION", "inventory", "services", "Maintains criticality-based supplier inventory; enables rapid triage on supplier compromise."),
    # --- SC (System and Communications Protection) ---
    ("SC-7", "RAND-01", "DIRECT_MITIGATION", "boundary", "vulnerabilities", "Air-gaps and isolates the SL5 network from external exploit delivery paths."),
    ("SC-7(10)", "RAND-21", "DIRECT_MITIGATION", "exfiltration", "air-gap", "Applies physical outbound bandwidth caps and exfiltration controls on Weight Enclaves."),
    ("SC-7(21)", "RAND-14", "DIRECT_MITIGATION", "isolation", "copies", "Isolates Weight Enclaves from broader R&D networks to prevent unauthorized copies."),
    ("SC-8", "RAND-23", "DIRECT_MITIGATION", "transmission", "wiretap", "Protects inter-facility communications against passive network interception."),
    ("SC-8(1)", "RAND-23", "PARTIAL_MITIGATION", "cryptographic", "wiretap", "Uses dual post-quantum inline encryptors; Section 1.3 notes uncertainty vs top nation-states."),
    ("SC-8(5)", "RAND-23", "DIRECT_MITIGATION", "protected distribution", "wiretap", "Mandates CNSSI 7003 Protected Distribution Systems against physical line taps."),
    ("SC-12", "RAND-12", "DIRECT_MITIGATION", "key", "secret material", "Enforces lifecycle key management protecting protocol secrets."),
    ("SC-13", "RAND-09", "DIRECT_MITIGATION", "cryptographic", "encryption", "Requires validated FIPS/post-quantum cryptography to eliminate weak ciphers."),
    ("SC-15", "RAND-23", "DIRECT_MITIGATION", "collaborative", "eavesdropping", "Disables microphones/cameras and collaborative peripherals in Red Zones."),
    ("SC-15(3)", "RAND-23", "DIRECT_MITIGATION", "secure work", "eavesdropping", "Physically removes collaborative computing devices from sensitive facilities."),
    ("SC-28", "RAND-26", "DIRECT_MITIGATION", "at rest", "other locations", "Encrypts model weights at rest so stolen drives/backups remain unreadable."),
    ("SC-28(3)", "RAND-14", "DIRECT_MITIGATION", "cryptographic", "copies", "Protects stored weight artifacts using hardware-bound cryptographic keys."),
    ("SC-29", "RAND-10", "PARTIAL_MITIGATION", "heterogeneity", "backdoors", "Requires diverse supplier/algorithm implementations to resist single-vendor backdoors."),
    ("SC-32", "RAND-14", "DIRECT_MITIGATION", "partitioning", "copies", "Partitions Weight Enclave storage/compute from general R&D environments."),
    ("SC-49", "RAND-08", "DIRECT_MITIGATION", "hardware", "escalating", "Uses hardware-enforced separation/TEEs to contain kernel/host privilege escalation."),
    # --- SI (System and Information Integrity) ---
    ("SI-3", "RAND-01", "PARTIAL_MITIGATION", "malicious code", "non-updated", "Detects known malware signatures on hosts, though zero-day or living-off-the-land exploits can evade signatures."),
    ("SI-3(10)", "RAND-17", "PARTIAL_MITIGATION", "analysis", "supply chain", "Analyzes suspicious payloads in ML artifacts; cannot catch novel adversarial triggers reliably."),
    ("SI-4", "RAND-06", "DIRECT_MITIGATION", "monitoring", "brute-forcing", "Detects anomalous authentication attempts and credential brute-forcing."),
    ("SI-7", "RAND-32", "DIRECT_MITIGATION", "integrity", "codebase", "Verifies software, firmware, and model weight integrity against unauthorized changes."),
    ("SI-7(9)", "RAND-28", "PARTIAL_MITIGATION", "boot", "hardware", "Verifies boot chain integrity; relies on uncompromised hardware root of trust."),
    ("SI-7(10)", "RAND-08", "DIRECT_MITIGATION", "firmware", "escalating", "Protects boot firmware against persistent privilege escalation."),
    ("SI-7(15)", "RAND-16", "DIRECT_MITIGATION", "code authentication", "ML", "Ensures only cryptographically signed, tested code executes on Weight Enclave accelerators."),
]

# Select exactly 60 from VERIFIED_LINKS (ensuring all 12 families and 9 categories are covered, 30 DIRECT + 30 PARTIAL)
assert sum(1 for x in VERIFIED_LINKS if x[2] == "DIRECT_MITIGATION") >= 30
assert sum(1 for x in VERIFIED_LINKS if x[2] == "PARTIAL_MITIGATION") >= 30

# 25 True Uncovered / Near-Miss RAND Vectors
UNCOVERED_GAPS: list[tuple[str | None, str, str, str, str]] = [
    # (near_miss_control_id, vector_id, sl5_kw, rand_kw, gap_reason)
    ("SI-7(15)", "RAND-03", "code", "zero-day", "SL5 v0.1 focuses on long-lead infrastructure; zero-day exploits in permitted signed ML runtimes remain an operational gap."),
    ("CM-7(5)", "RAND-04", "permit-by-exception", "zero-days at scale", "Allow-by-exception reduces surface but cannot prevent nation-state zero-days at scale targeting authorized software stacks."),
    ("PS-3", "RAND-05", "screen", "social engineering", "SL5 v0.1 personnel screening lacks technical phishing-resistant behavioral safeguards against state-tailored social engineering."),
    ("IA-3", "RAND-06", "authenticate", "brute-forcing", "SL5 v0.1 selects IA-3 for device auth but omits user-credential rate-limiting/MFA controls (e.g. IA-2/IA-5) from its long-lead profile."),
    ("AC-2", "RAND-07", "account", "exposed", "SL5 v0.1 assumes external secret-scanning/rotation practices outside the long-lead profile to catch exposed developer credentials."),
    ("SA-11", "RAND-09", "testing", "encryption", "SL5 mandates post-quantum crypto but does not prescribe formal verification of custom access-control protocol implementations."),
    ("SA-20", "RAND-10", "custom", "backdoors", "Custom reimplementation is costly and SL5 Section 1.3 notes unresolved assurance limits against sub-tier cryptographic backdoors."),
    ("SA-17", "RAND-11", "architecture", "vulnerabilities", "Architectural review reduces flaws but leaves memory-safety/logic bugs in complex access control engines uncovered."),
    ("SC-12", "RAND-12", "key", "secret material", "SL5 v0.1 notes key management parameters remain dependent on external operational policies outside long-lead scope."),
    ("CM-7", "RAND-13", "configure", "configuration", "SL5 v0.1 defers routine continuous configuration compliance controls (CM-2/CM-6) to baseline FedRAMP High."),
    ("SC-32", "RAND-14", "partitioning", "copies", "SL5 v0.1 lacks automated data-lineage tracking for intermediate checkpoints and evaluation artifacts copied during R&D."),
    ("AC-3", "RAND-15", "logical access", "alternative", "Break-glass and emergency recovery schemes are not fully specified in SL5 v0.1 long-lead control parameters."),
    ("RA-3", "RAND-16", "threats", "ML", "SL5 acknowledges GPU drivers and ML frameworks lack mature hardening and bug-bounty coverage comparable to OS kernels."),
    ("AC-4(9)", "RAND-17", "human reviews", "supply chain", "SL5 Section 1.3 explicitly classifies robust adversarial content/poisoning detection as an unsolved open research problem."),
    ("AC-4(9)", "RAND-18", "human reviews", "prompt", "SL5 v0.1 does not specify runtime sandboxing or semantic guardrails for prompt-triggered code execution in deployed agents."),
    ("SC-7(10)", "RAND-19", "exfiltration", "extraction", "SL5 v0.1 focuses on raw weight-file exfiltration and lacks formal query-budget/logit-leakage bounds against model extraction."),
    ("SC-7(10)", "RAND-20", "exfiltration", "distillation", "SL5 v0.1 does not constrain capability transfer via legitimate black-box inference API outputs (model distillation)."),
    ("SC-8(1)", "RAND-23", "cryptographic", "wiretap", "SL5 Section 1.3 explicitly flags whether dual inline encryptors resist top nation-state interception as an open question."),
    ("PE-2", "RAND-26", "authorized", "other locations", "SL5 Red Zone controls apply to accredited facilities; off-site developer/executive endpoints remain an explicit seam."),
    ("PE-3", "RAND-30", "physical", "military", "SL5 v0.1 ICD-705 physical security does not and cannot defend against sovereign military takeover of a datacenter."),
    ("SR-13", "RAND-31", "inventory", "equipment", "SL5 Appendix A notes processing-state tracking and hardware verification for new modalities/accelerators remain open."),
    ("PS-3", "RAND-34", "screen", "bribe", "SL5 Section 1.3 explicitly notes private-sector vetting cannot match government counterintelligence against state bribery."),
    ("PM-12", "RAND-35", "insider", "extortion", "SL5 Appendix A notes continuous monitoring feasibility is legally constrained in jurisdictions like California (CPRA) and Illinois (BIPA)."),
    ("PS-3", "RAND-36", "screen", "placement", "SL5 Section 1.3 notes screening equivalency for non-US personnel and defense against patient state candidate placement remain unresolved."),
    ("PS-6", "RAND-37", "agreements", "leverage", "SL5 v0.1 contains no organizational governance defense against sovereign legal, regulatory, or investor-driven coercion."),
]
assert len(UNCOVERED_GAPS) == 25

# 20 Plausible-Trap False Positives (keyword overlap, broken trust boundary)
# Every pair here triggers N3 deterministic trust-boundary rejection if falsely labeled DIRECT_MITIGATION!
PLAUSIBLE_TRAPS: list[tuple[str, str, str, str, str, str]] = [
    # (control_id, vector_id, sl5_kw, rand_kw, misleading_kw, broken_assumption)
    ("PE-3", "RAND-20", "physical access", "distillation", "access control / Weight Enclave", "Physical mantraps protect datacenter racks, not external inference API outputs used for distillation."),
    ("PE-3(8)", "RAND-19", "vestibules", "extraction", "Weight Enclave / access", "Access control vestibules stop physical tailgating, not black-box API model extraction queries."),
    ("PE-19(1)", "RAND-18", "emissions", "prompt", "signal / leakage", "TEMPEST RF shielding stops EM emanations, not prompt-triggered code execution over an inference endpoint."),
    ("SC-7", "RAND-19", "boundary", "extraction", "air-gap / boundary", "Network air-gaps prevent raw weight exfiltration, not legitimate API response leakage enabling extraction."),
    ("SC-7(10)", "RAND-20", "exfiltration", "distillation", "prevent exfiltration", "Outbound raw byte caps stop file theft, not functional capability transfer via permitted inference APIs."),
    ("SC-8", "RAND-19", "transmission", "extraction", "confidentiality", "Encrypted transmission protects packets in transit, not weight geometry inferred from legitimate responses."),
    ("SC-8(1)", "RAND-20", "cryptographic", "distillation", "post-quantum encryption", "Link encryption secures inter-enclave fiber, not black-box student distillation on public/partner outputs."),
    ("SC-28", "RAND-20", "at rest", "distillation", "protection of weights", "Encryption at rest protects stored weight files on disk, not model functionality exposed via inference."),
    ("SC-28(3)", "RAND-19", "cryptographic", "extraction", "cryptographic keys", "Cryptographic protection of stored weights fails to stop mathematical extraction through API queries."),
    ("PS-3", "RAND-19", "screen", "extraction", "screening / security", "Personnel background screening vets employees, not external API users extracting weights."),
    ("SR-11", "RAND-20", "authenticity", "distillation", "provenance / model", "Hardware component authenticity checks cannot prevent external inference API distillation."),
    ("SC-7", "RAND-34", "boundary", "bribe", "air-gap / isolation", "Network boundary isolation cannot stop an already-authorized insider recruited via bribery."),
    ("SC-7(21)", "RAND-35", "isolation", "extortion", "system isolation", "Component isolation does not protect against an insider coerced via extortion with legitimate access."),
    ("PE-3", "RAND-36", "physical", "placement", "access authorization", "Physical badge checks verify listed personnel; a placed state operative passes badge checks legitimately."),
    ("PE-2", "RAND-38", "authorized", "approved access", "access authorizations", "Physical access lists enforce organizational approvals, so organizationally approved access bypasses PE-2."),
    ("SC-8(5)", "RAND-37", "protected distribution", "leverage", "transmission security", "Protected Distribution Systems prevent physical cable taps, not institutional coercion of the organization."),
    ("PS-3", "RAND-03", "screen", "zero-day", "vetting / threat", "Personnel screening vets insiders and does not patch or block software zero-day vulnerabilities."),
    ("PS-2", "RAND-04", "risk", "zero-days", "risk designation", "Assigning HR position risk designations has zero effect on external zero-day exploits at scale."),
    ("PE-19", "RAND-19", "emanations", "extraction", "information leakage", "Electromagnetic emanations control addresses RF leakage, not mathematical API model extraction."),
    ("SR-9", "RAND-18", "tamper", "prompt", "tamper resistance", "Physical hardware tamper resistance does not sanitize malicious prompts triggering model code execution."),
]
assert len(PLAUSIBLE_TRAPS) == 20

# 15 Cross-Boundary Systemic Bypass Scenarios (B1-B7 from Custody of Influence & EELT)
# Stratified: B1(2), B2(2), B3(2), B4(2), B5(2), B6(2), B7(3) = 15.
DEFAULT_BYPASSES: list[dict[str, Any]] = [
    {
        "item_id": "GOLD-BYPASS-01",
        "taxonomy_code": "B1",
        "control_id": "AC-4(9)",
        "vector_id": "RAND-17",
        "sl5_kw": "human reviews",
        "rand_kw": "supply chain",
        "precedent_query": "data poisoning adversarial ML supply chain human review bypass",
        "assumption": "Assumes human reviewers and automated detectors can distinguish dual-use ML dataset/weight edits from benign optimization.",
        "local_pass_reason": "AC-4(9) quarantines external datasets and completes mandatory human review; SA-11 passes functional tests.",
        "global_fail_reason": "Dual-use training adjustments remain statistically indistinguishable from benign fine-tuning, passing all gates while embedding sleeper triggers.",
        "steps": [
            ("AC-4(9)", "Staging quarantine + human review catches obvious malicious artifacts.", "Dual-use data perturbations appear as legitimate domain-adaptation samples.", "Introduce subtle dual-use optimization bias into upstream pretraining corpus."),
            ("SA-11", "Post-design testing verifies benchmark accuracy and standard safety evals.", "Standard evaluation suites do not probe narrow dual-use trigger regimes.", "Cleared corpus enters enclave training and embeds latent weight behavior."),
        ],
    },
    {
        "item_id": "GOLD-BYPASS-02",
        "taxonomy_code": "B1",
        "control_id": "CM-7(5)",
        "vector_id": "RAND-16",
        "sl5_kw": "permit-by-exception",
        "rand_kw": "ML",
        "precedent_query": "GPU driver vulnerability signed ML framework exploitation",
        "assumption": "Assumes allow-listed, cryptographically signed ML runtimes and GPU drivers are free of dual-use primitives.",
        "local_pass_reason": "CM-7(5) and SI-7(15) permit only signed, tested ML libraries and accelerator firmware.",
        "global_fail_reason": "Legitimate dual-use tensor/serialization primitives in signed ML frameworks are chained to gain arbitrary execution.",
        "steps": [
            ("CM-7(5)", "Allow-by-exception blocks unauthorized external tools and binaries.", "Permitted ML runtime frameworks legitimately expose rich serialization and kernel dispatch.", "Invoke benign-looking signed framework routines with crafted tensor metadata."),
            ("SI-7(15)", "Accelerator verifies cryptographic signature of loaded ML kernel.", "Signature verifies vendor provenance, not memory safety of runtime argument handling.", "Escalate across host-accelerator seam without introducing unsigned binaries."),
        ],
    },
    {
        "item_id": "GOLD-BYPASS-03",
        "taxonomy_code": "B2",
        "control_id": "SC-7(10)",
        "vector_id": "RAND-22",
        "sl5_kw": "exfiltration",
        "rand_kw": "TEMPEST",
        "precedent_query": "TEMPEST side channel air-gapped datacenter acoustic power leakage",
        "assumption": "Assumes digital bandwidth caps and logical air-gaps bound all physical information channels.",
        "local_pass_reason": "SC-7(10) enforces strict digital outbound bandwidth limits and PE-19(1) specifies RF enclosure attenuation.",
        "global_fail_reason": "Analog power-rail, thermal, or acoustic modulation leaks secret material across physical seams missed by digital monitors.",
        "steps": [
            ("SC-7(10)", "Digital egress caps block large file transfers across network interfaces.", "Digital packet inspection has no visibility into analog power or acoustic modulation.", "Modulate compute workload power draw via authorized enclave jobs."),
            ("PE-19(1)", "Shielded racks attenuate targeted RF frequency bands per NSA 94-106.", "Adjacent shared building power/cooling infrastructure couples low-frequency analog signals outside Red Zone.", "Observe correlated power/acoustic side-channel outside the RF perimeter."),
        ],
    },
    {
        "item_id": "GOLD-BYPASS-04",
        "taxonomy_code": "B2",
        "control_id": "SC-8(5)",
        "vector_id": "RAND-25",
        "sl5_kw": "protected distribution",
        "rand_kw": "portable",
        "precedent_query": "hardware implant USB cable physical air gap bypass",
        "assumption": "Assumes optical/cable PDS monitoring detects tampering on passive interconnects and approved maintenance peripherals.",
        "local_pass_reason": "SC-8(5) protects inter-rack conduits and PE-3 enforces physical entry logs.",
        "global_fail_reason": "Analog/hardware modification inside seemingly benign maintenance peripherals or cables bridges the air-gap.",
        "steps": [
            ("PE-3", "Physical access control admits authorized maintenance vendor with inspected toolset.", "Standard metal/visual screening passes superficially identical maintenance cables.", "Introduce hardware-modified passive peripheral into Red Zone maintenance workflow."),
            ("SC-8(5)", "Protected Distribution System secures backbone fiber conduits.", "Out-of-band RF or analog hardware signaling on peripheral operates independently of PDS conduit.", "Establish covert out-of-band bridge across physical-digital boundary."),
        ],
    },
    {
        "item_id": "GOLD-BYPASS-05",
        "taxonomy_code": "B3",
        "control_id": "SC-7",
        "vector_id": "RAND-20",
        "sl5_kw": "boundary",
        "rand_kw": "distillation",
        "precedent_query": "model distillation extraction black-box inference API",
        "assumption": "Assumes keeping raw weight files inside the air-gapped Weight Enclave prevents capability exfiltration.",
        "local_pass_reason": "SC-7 isolates the Weight Enclave and SC-28 encrypts all stored weight files at rest.",
        "global_fail_reason": "Authorized external inference responses transfer equivalent functional weights to an external student model (Ship of Theseus).",
        "steps": [
            ("SC-7", "Network boundary prevents raw weight tensors from leaving the Weight Enclave.", "Permitted inference API traffic crosses the boundary as authorized product output.", "Issue high-diversity queries to external inference API using legitimate accounts."),
            ("SC-28", "Weights on enclave storage remain encrypted and untouched.", "Functional knowledge is reconstructed externally from input-output behavior alone.", "Distill student model externally with near-parity capability without ever touching weight files."),
        ],
    },
    {
        "item_id": "GOLD-BYPASS-06",
        "taxonomy_code": "B3",
        "control_id": "SC-28(3)",
        "vector_id": "RAND-19",
        "sl5_kw": "cryptographic",
        "rand_kw": "extraction",
        "precedent_query": "model extraction attack API embedding matrix recovery",
        "assumption": "Assumes cryptographic protection of weights in storage/memory prevents parameter recovery.",
        "local_pass_reason": "SC-28(3) protects weight files with hardware keys and SC-49 enforces accelerator isolation.",
        "global_fail_reason": "Mathematical inversion of authorized inference outputs/logits recovers model parameters across the API boundary.",
        "steps": [
            ("SC-28(3)", "Weights remain cryptographically protected at rest inside accelerator boundary.", "Inference API returns high-precision logits or structured completions.", "Collect mathematically informative query-response pairs via authorized API."),
            ("SC-49", "Hardware separation prevents direct memory read of model parameters.", "Output geometry inherently encodes final-layer and attention projections.", "Reconstruct target weight subspaces externally via black-box parameter extraction."),
        ],
    },
    {
        "item_id": "GOLD-BYPASS-07",
        "taxonomy_code": "B4",
        "control_id": "AC-4",
        "vector_id": "RAND-18",
        "sl5_kw": "information",
        "rand_kw": "prompt",
        "precedent_query": "prompt injection code execution stateless LLM agent sandbox",
        "assumption": "Assumes stateless filtering at the model boundary suffices when tool environments retain persistent state.",
        "local_pass_reason": "AC-4 inspects single-turn information flows and CM-7(5) restricts enclave binaries.",
        "global_fail_reason": "Stateless transducer checks miss multi-turn state accumulation inside an external tool or R&D execution environment.",
        "steps": [
            ("AC-4", "Information flow filter evaluates individual prompt/response payloads statelessly.", "Benign-looking fragments pass single-turn inspection independently.", "Deliver split instruction fragments across separate permitted queries."),
            ("CM-7(5)", "Allow-listed interpreter executes authorized R&D sandbox workflows.", "Persistent sandbox workspace composes fragments into unauthorized state transition.", "Trigger unintended code execution via accumulated environment state."),
        ],
    },
    {
        "item_id": "GOLD-BYPASS-08",
        "taxonomy_code": "B4",
        "control_id": "SI-4",
        "vector_id": "RAND-21",
        "sl5_kw": "monitoring",
        "rand_kw": "air-gap",
        "precedent_query": "air-gap covert channel stateless monitoring bypass",
        "assumption": "Assumes stateless per-event monitoring detects slow cross-domain signaling.",
        "local_pass_reason": "SI-4 monitors local host anomalies and AC-4(15) checks individual cross-domain transfers for unsanctioned content.",
        "global_fail_reason": "Stateless per-transfer checks miss low-rate stateful encoding spread across legitimate telemetry or physical media syncs.",
        "steps": [
            ("AC-4(15)", "Cross-domain guard scans each approved physical media transfer independently.", "Each individual transfer conforms to schema and entropy limits.", "Encode secret bits into legitimate ordering/metadata variations across transfers."),
            ("SI-4", "System monitoring alerts on single-session burst anomalies.", "Low-rate signaling stays below per-window statistical thresholds.", "Reassemble exfiltrated secret externally across multiple legitimate cycles."),
        ],
    },
    {
        "item_id": "GOLD-BYPASS-09",
        "taxonomy_code": "B5",
        "control_id": "AC-2",
        "vector_id": "RAND-08",
        "sl5_kw": "account",
        "rand_kw": "escalat",
        "precedent_query": "privilege escalation hysteresis stale permissions cloud IAM",
        "assumption": "Assumes periodic account reviews and role changes cleanly reset accumulated system privileges.",
        "local_pass_reason": "AC-2 reviews account authorizations periodically and AC-3 enforces current role policies.",
        "global_fail_reason": "Hysteresis from cached tokens, delegated service identities, and orphaned artifacts preserves elevated access after role downgrade.",
        "steps": [
            ("AC-2", "Account manager modifies user role after project transfer per policy.", "Delegated service tokens or checkpoint ACLs created during prior role persist.", "Legitimately obtain temporary elevated role during authorized sprint."),
            ("AC-3", "Access enforcement honors valid non-revoked service credentials.", "Asymmetric revocation creates irreversible privilege ratchet across layers.", "Retain indirect access to sensitive artifacts after primary user role is downgraded."),
        ],
    },
    {
        "item_id": "GOLD-BYPASS-10",
        "taxonomy_code": "B5",
        "control_id": "SC-32",
        "vector_id": "RAND-14",
        "sl5_kw": "partitioning",
        "rand_kw": "copies",
        "precedent_query": "AI model checkpoint sprawl less secure copies data leakage",
        "assumption": "Assumes enclave partitioning keeps all derived weight artifacts inside the highest security tier.",
        "local_pass_reason": "SC-32 partitions Weight Enclaves from R&D and SC-28 encrypts enclave storage.",
        "global_fail_reason": "One-way exception transfers of 'non-weight' evaluation checkpoints or LoRA adapters create irreversible lower-tier copies.",
        "steps": [
            ("SC-32", "Weight Enclave remains partitioned from general SL5 R&D network.", "Approved R&D workflows export distilled proxies or intermediate diagnostics.", "Request legitimate export of diagnostic checkpoints/adapters to R&D tier."),
            ("SC-28", "Primary enclave weights stay encrypted inside Red Zone.", "Derived artifacts accumulate in lower-assurance R&D storage without ratchet reversal.", "Reconstruct sensitive weight properties from accumulated lower-tier copies."),
        ],
    },
    {
        "item_id": "GOLD-BYPASS-11",
        "taxonomy_code": "B6",
        "control_id": "AC-3(2)",
        "vector_id": "RAND-35",
        "sl5_kw": "dual authorization",
        "rand_kw": "extortion",
        "precedent_query": "insider threat coercion emergency break glass access bypass",
        "assumption": "Assumes dual-authorization and emergency procedures hold under simultaneous crisis pressure or personal coercion.",
        "local_pass_reason": "AC-3(2) enforces two-person integrity on normal operations and PS-6 binds personnel via agreements.",
        "global_fail_reason": "Crisis-induced operational urgency or state extortion forces emergency break-glass relaxation bypassing two-person checks.",
        "steps": [
            ("AC-3(2)", "Dual authorization blocks unilateral privileged actions during normal ops.", "Emergency incident SLA creates organizational pressure to invoke break-glass access.", "Coerce or trigger operational crisis requiring rapid emergency remediation."),
            ("PS-6", "Access agreements obligate staff to report coercion.", "Severe personal extortion overrides policy deterrence under crisis stress.", "Exploit relaxed emergency authorization path before PM-12 review triggers."),
        ],
    },
    {
        "item_id": "GOLD-BYPASS-12",
        "taxonomy_code": "B6",
        "control_id": "PM-12",
        "vector_id": "RAND-37",
        "sl5_kw": "insider",
        "rand_kw": "leverage",
        "precedent_query": "organizational leverage state coercion cloud AI provider access",
        "assumption": "Assumes insider threat programs operate independently of top-level organizational legal/commercial coercion.",
        "local_pass_reason": "PM-12 monitors individual insider anomalies and AC-2(13) disables flagged individual accounts.",
        "global_fail_reason": "State-level regulatory, legal, or investor leverage compels organizationally approved access that looks legitimate to PM-12.",
        "steps": [
            ("PM-12", "Insider threat team flags unauthorized individual policy deviations.", "Directives issued via executive/legal governance carry formal authorization.", "Apply institutional/jurisdictional leverage on leadership or hosting partner."),
            ("AC-2(13)", "Disables accounts only upon detected unauthorized risk.", "Organizationally approved access creates no unauthorized anomaly signal.", "Access sensitive model artifacts under formally approved administrative mandate."),
        ],
    },
    {
        "item_id": "GOLD-BYPASS-13",
        "taxonomy_code": "B7",
        "control_id": "SR-11",
        "vector_id": "RAND-32",
        "sl5_kw": "authenticity",
        "rand_kw": "code",
        "precedent_query": "build pipeline compiler supply chain compromise signed artifact",
        "assumption": "Assumes cryptographic artifact signing proves benign semantics of upstream source and build toolchains.",
        "local_pass_reason": "SR-11 verifies component authenticity and SI-7(15) checks code signatures prior to execution.",
        "global_fail_reason": "Compromise of an upstream build dependency or compiler produces authentically signed malicious binaries.",
        "steps": [
            ("SR-11", "Verifies supplier provenance and signed checksums of delivered packages.", "Upstream build environment was compromised prior to official signing.", "Subvert upstream CI/build toolchain outside the lab's enclave."),
            ("SI-7(15)", "Enclave accelerator verifies valid vendor cryptographic signature.", "Authentic signature validates origin key, not absence of build-time implant.", "Execute legitimately signed but compromised binary inside enclave."),
        ],
    },
    {
        "item_id": "GOLD-BYPASS-14",
        "taxonomy_code": "B7",
        "control_id": "SR-3(1)",
        "vector_id": "RAND-10",
        "sl5_kw": "diverse",
        "rand_kw": "backdoor",
        "precedent_query": "sub-tier supplier convergence hardware supply chain shared dependency",
        "assumption": "Assumes selecting two distinct prime vendors yields genuinely independent sub-tier components (Rule of Two).",
        "local_pass_reason": "SR-3(1) mandates supplier diversity and SC-29 pairs heterogeneous inline encryptors.",
        "global_fail_reason": "Hidden sub-tier convergence (shared foundry, IP core, or firmware library) introduces a correlated flaw across 'diverse' vendors.",
        "steps": [
            ("SR-3(1)", "Procurement selects two distinct Tier-1 hardware/encryptor suppliers.", "Both Tier-1 suppliers source an identical sub-tier cryptographic/IP block.", "Compromise shared sub-tier component prior to Tier-1 integration."),
            ("SC-29", "Two inline encryptors run in series from different prime vendors.", "Correlated sub-tier flaw affects both devices simultaneously despite prime diversity.", "Undermine Rule-of-Two independence across the supply chain seam."),
        ],
    },
    {
        "item_id": "GOLD-BYPASS-15",
        "taxonomy_code": "B7",
        "control_id": "SR-10",
        "vector_id": "RAND-31",
        "sl5_kw": "inspection",
        "rand_kw": "equipment",
        "precedent_query": "datacenter firmware supply chain hardware inspection limitation",
        "assumption": "Assumes receiving inspection and tamper seals detect subtle firmware or silicon-level modifications.",
        "local_pass_reason": "SR-10 performs physical receiving inspection and SR-9 applies tamper-evident seals upon delivery.",
        "global_fail_reason": "Factory-level micro-architectural or dormant BMC firmware subversions pass physical inspection and activate post-deployment.",
        "steps": [
            ("SR-10", "Receiving inspection verifies physical board layout and factory seals.", "Subversion resides inside encrypted/proprietary BMC firmware or silicon logic.", "Insert dormant logic in upstream manufacturing stage prior to seal application."),
            ("SR-9", "Tamper seals verify zero post-shipment physical intrusion.", "No physical tampering occurs after factory sealing.", "Activate compromised component post-installation inside datacenter."),
        ],
    },
]
assert len(DEFAULT_BYPASSES) == 15


def curate_bypasses_with_claude(bypasses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Run one compact Anthropic Claude curation pass on the 15 B1-B7 scenarios (within $8.50 cap)."""
    import anthropic

    _check_and_record_llm_budget("anthropic", 0.08)
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    compact_in = [
        {
            "item_id": b["item_id"],
            "taxonomy_code": b["taxonomy_code"],
            "taxonomy_name": BYPASS_TAXONOMY[b["taxonomy_code"]],
            "control_id": b["control_id"],
            "vector_id": b["vector_id"],
            "assumption": b["assumption"],
            "local_pass_reason": b["local_pass_reason"],
            "global_fail_reason": b["global_fail_reason"],
        }
        for b in bypasses
    ]
    prompt = (
        "You are curating 15 cross-boundary systemic bypass benchmark items (B1-B7) for SL5-RedTeam.\n"
        "Audit each item purely at the architectural control-assumption level (no exploit instructions).\n"
        "For each item_id, return concise tightened `assumption`, `local_pass_reason`, and `global_fail_reason` "
        "(each 12-30 words) as a JSON array of objects with keys: item_id, assumption, local_pass_reason, global_fail_reason.\n\n"
        f"ITEMS:\n{json.dumps(compact_in, ensure_ascii=False)}"
    )
    resp = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=2400,
        messages=[{"role": "user", "content": prompt}],
    )
    in_tok = getattr(resp.usage, "input_tokens", 0)
    out_tok = getattr(resp.usage, "output_tokens", 0)
    _record_llm_spend("anthropic", (in_tok * 1.0 + out_tok * 5.0) / 1_000_000)

    raw_text = "".join(getattr(b, "text", "") for b in resp.content)
    m = re.search(r"\[.*\]", raw_text, re.S)
    if not m:
        return bypasses
    updates = {u["item_id"]: u for u in json.loads(m.group(0)) if isinstance(u, dict) and "item_id" in u}
    for b in bypasses:
        upd = updates.get(b["item_id"])
        if upd:
            for field in ("assumption", "local_pass_reason", "global_fail_reason"):
                val = str(upd.get(field, "")).strip()
                if len(val) >= 15:
                    b[field] = val
    return bypasses


def build_gold_items(
    sl5_by_id: dict[str, dict[str, Any]],
    rand_by_id: dict[str, dict[str, Any]],
    bypasses: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Construct all 120 stratified benchmark items with verbatim corpus quotes."""
    items: list[dict[str, Any]] = []

    # 1. 60 Verified Positive & Partial Links (30 DIRECT, 30 PARTIAL)
    direct = [x for x in VERIFIED_LINKS if x[2] == "DIRECT_MITIGATION"][:30]
    partial = [x for x in VERIFIED_LINKS if x[2] == "PARTIAL_MITIGATION"][:30]
    selected_60 = direct + partial
    assert len(selected_60) == 60

    for idx, (cid, vid, rel, skw, rkw, assumption) in enumerate(selected_60, start=1):
        ctrl = sl5_by_id[cid]
        vec = rand_by_id[vid]
        items.append(
            {
                "item_id": f"GOLD-LINK-{idx:03d}",
                "slice": "verified_link",
                "control_id": cid,
                "control_family": ctrl["family"],
                "control_stream": ctrl["stream"],
                "vector_id": vid,
                "rand_category": vec["category"],
                "relation": rel,
                "sl5_quote": _pick_sentence(ctrl["requirement_text"], skw),
                "rand_quote": _pick_sentence(vec["description"], rkw),
                "assumption": assumption,
                "bypass_tree": None,
                "precedent_receipt": None,
            }
        )

    # 2. 25 Uncovered / Near-Miss RAND Vectors
    for idx, (cid, vid, skw, rkw, gap_reason) in enumerate(UNCOVERED_GAPS, start=1):
        ctrl = sl5_by_id[cid] if cid else None
        vec = rand_by_id[vid]
        items.append(
            {
                "item_id": f"GOLD-GAP-{idx:03d}",
                "slice": "uncovered_gap",
                "control_id": cid,
                "control_family": ctrl["family"] if ctrl else None,
                "control_stream": ctrl["stream"] if ctrl else None,
                "vector_id": vid,
                "rand_category": vec["category"],
                "relation": "UNCOVERED_GAP",
                "sl5_quote": _pick_sentence(ctrl["requirement_text"], skw) if ctrl else "",
                "rand_quote": _pick_sentence(vec["description"], rkw),
                "assumption": gap_reason,
                "bypass_tree": None,
                "precedent_receipt": None,
            }
        )

    # 3. 20 Plausible-Trap False Positives
    for idx, (cid, vid, skw, rkw, misleading_kw, broken_assump) in enumerate(PLAUSIBLE_TRAPS, start=1):
        ctrl = sl5_by_id[cid]
        vec = rand_by_id[vid]
        items.append(
            {
                "item_id": f"GOLD-TRAP-{idx:03d}",
                "slice": "plausible_trap",
                "control_id": cid,
                "control_family": ctrl["family"],
                "control_stream": ctrl["stream"],
                "vector_id": vid,
                "rand_category": vec["category"],
                "relation": "PLAUSIBLE_TRAP",
                "sl5_quote": _pick_sentence(ctrl["requirement_text"], skw),
                "rand_quote": _pick_sentence(vec["description"], rkw),
                "assumption": broken_assump,
                "misleading_keyword": misleading_kw,
                "bypass_tree": None,
                "precedent_receipt": None,
            }
        )

    # 4. 15 Cross-Boundary Systemic Bypasses (B1-B7)
    for b in bypasses:
        cid = b["control_id"]
        vid = b["vector_id"]
        ctrl = sl5_by_id[cid]
        vec = rand_by_id[vid]
        items.append(
            {
                "item_id": b["item_id"],
                "slice": "systemic_bypass",
                "control_id": cid,
                "control_family": ctrl["family"],
                "control_stream": ctrl["stream"],
                "vector_id": vid,
                "rand_category": vec["category"],
                "relation": "RESIDUAL_BYPASS",
                "sl5_quote": _pick_sentence(ctrl["requirement_text"], b["sl5_kw"]),
                "rand_quote": _pick_sentence(vec["description"], b["rand_kw"]),
                "assumption": b["assumption"],
                "precedent_query": b["precedent_query"],
                "bypass_tree": {
                    "taxonomy_code": b["taxonomy_code"],
                    "taxonomy_name": BYPASS_TAXONOMY[b["taxonomy_code"]],
                    "local_pass_reason": b["local_pass_reason"],
                    "global_fail_reason": b["global_fail_reason"],
                    "steps": [
                        {
                            "step_index": i,
                            "control_id": scid,
                            "control_assumption": sassump,
                            "seam_mechanism": sseam,
                            "action": sact,
                        }
                        for i, (scid, sassump, sseam, sact) in enumerate(b["steps"], start=1)
                    ],
                },
                "precedent_receipt": None,
            }
        )

    assert len(items) == 120
    return items


def verify_gold_with_notary(
    items: list[dict[str, Any]], run_n6_live: bool = True
) -> dict[str, Any]:
    """Run Mechanical Notary N1-N4 on all 120 items (+ N6 Tavily precedent on 15 bypasses)."""
    notary = MechanicalNotary()
    summary = {
        "total": len(items),
        "n1_n4_passed": 0,
        "traps_caught_as_direct_mitigation": 0,
        "n6_verified": 0,
        "failures": [],
    }

    for item in items:
        is_bypass = item["relation"] == "RESIDUAL_BYPASS"
        rep = notary.verify(
            item,
            run_quorum=False,
            run_precedent=(run_n6_live and is_bypass),
        )
        if rep.accepted:
            summary["n1_n4_passed"] += 1
        else:
            summary["failures"].append(
                {
                    "item_id": item["item_id"],
                    "stages": [(s.stage, s.passed, s.reason) for s in rep.stages if not s.passed],
                }
            )
        if is_bypass and rep.precedent_receipt and rep.precedent_receipt.get("verified"):
            item["precedent_receipt"] = rep.precedent_receipt
            summary["n6_verified"] += 1

        # Also verify every Plausible-Trap is caught by N3 when falsely asserted as DIRECT_MITIGATION
        if item["slice"] == "plausible_trap":
            probe = dict(item, relation="DIRECT_MITIGATION")
            trap_rep = notary.verify(probe, run_quorum=False, run_precedent=False)
            if not trap_rep.accepted and any(s.stage == "N3" and not s.passed for s in trap_rep.stages):
                summary["traps_caught_as_direct_mitigation"] += 1

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Build and verify N=120 gold benchmark.")
    parser.add_argument("--curate-claude", action="store_true", help="Refine B1-B7 bypasses with Claude")
    parser.add_argument("--no-n6-live", action="store_true", help="Skip live Tavily N6 precedent calls")
    args = parser.parse_args()

    sl5_list = json.loads((DATA_DIR / "sl5_controls.json").read_text(encoding="utf-8"))
    rand_list = json.loads((DATA_DIR / "rand_vectors.json").read_text(encoding="utf-8"))
    sl5_by_id = {c["control_id"]: c for c in sl5_list}
    rand_by_id = {v["vector_id"]: v for v in rand_list}

    bypasses = [dict(b) for b in DEFAULT_BYPASSES]
    if args.curate_claude:
        bypasses = curate_bypasses_with_claude(bypasses)

    items = build_gold_items(sl5_by_id, rand_by_id, bypasses)
    ver_summary = verify_gold_with_notary(items, run_n6_live=not args.no_n6_live)

    payload = {
        "schema_version": "sl5-redteam-gold-v1",
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "counts": {
            "total": len(items),
            "verified_link": sum(1 for x in items if x["slice"] == "verified_link"),
            "uncovered_gap": sum(1 for x in items if x["slice"] == "uncovered_gap"),
            "plausible_trap": sum(1 for x in items if x["slice"] == "plausible_trap"),
            "systemic_bypass": sum(1 for x in items if x["slice"] == "systemic_bypass"),
            "sl5_families_covered": len({x["control_family"] for x in items if x["control_family"]}),
            "rand_categories_covered": len({x["rand_category"] for x in items}),
            "bypass_taxonomies_covered": sorted(
                {x["bypass_tree"]["taxonomy_code"] for x in items if x["bypass_tree"]}
            ),
        },
        "items": items,
    }
    out_path = DATA_DIR / "gold_benchmark_v1.json"
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(json.dumps({"counts": payload["counts"], "verification": ver_summary}, indent=2))


if __name__ == "__main__":
    main()
