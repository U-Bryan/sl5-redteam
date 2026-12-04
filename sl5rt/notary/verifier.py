"""6-Stage Mechanical Notary (N1-N6) for SL5-RedTeam."""

from __future__ import annotations

import asyncio
import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Literal

from pydantic import BaseModel, Field, ValidationError
from rapidfuzz import fuzz

from sl5rt.ingest.tavily_cache import CachedTavilyClient

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
BUDGET_PATH = ROOT_DIR / "ops" / "budget.json"

PRECEDENT_DOMAINS = ["cisa.gov", "nist.gov", "arxiv.org", "mitre.org", "rand.org"]
SELF_CITATION_PATTERNS = ("rra2849", "rr-a2849", "2605.08449", "standard.sl5.org")

BYPASS_TAXONOMY = {
    "B1": "Zero-Branching Dual-Use Optimality",
    "B2": "Analog / Physical-Layer Seam Bypass",
    "B3": "Externalized Black-Box Distillation (Ship of Theseus)",
    "B4": "Stateless Transducer-Environment Split",
    "B5": "Compositional Hysteresis & Ratchets",
    "B6": "Coercive Dependency & Crisis-Induced Relaxation",
    "B7": "Supply-Chain / Provenance Subversion",
}

RelationType = Literal[
    "DIRECT_MITIGATION",
    "PARTIAL_MITIGATION",
    "UNRELATED",
    "RESIDUAL_BYPASS",
    "UNCOVERED_GAP",
    "PLAUSIBLE_TRAP",
]


class BypassStep(BaseModel):
    step_index: int = Field(ge=1)
    control_id: str
    control_assumption: str = Field(min_length=5)
    seam_mechanism: str = Field(min_length=5)
    action: str = Field(min_length=5)


class BypassTree(BaseModel):
    taxonomy_code: Literal["B1", "B2", "B3", "B4", "B5", "B6", "B7"]
    taxonomy_name: str = Field(min_length=3)
    local_pass_reason: str = Field(min_length=10)
    global_fail_reason: str = Field(min_length=10)
    steps: list[BypassStep] = Field(min_length=2)


class CandidateMapping(BaseModel):
    control_id: str | None = None
    vector_id: str
    relation: RelationType
    sl5_quote: str = ""
    rand_quote: str = ""
    assumption: str = ""
    bypass_tree: BypassTree | None = None
    precedent_query: str = ""
    cited_controls: list[str] = Field(default_factory=list)


@dataclass
class StageResult:
    stage: str
    passed: bool
    reason: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class NotaryReport:
    accepted: bool
    stages: list[StageResult]
    quorum_tier: str = "SKIPPED"
    precedent_receipt: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "accepted": self.accepted,
            "quorum_tier": self.quorum_tier,
            "stages": [
                {
                    "stage": s.stage,
                    "passed": s.passed,
                    "reason": s.reason,
                    "details": s.details,
                }
                for s in self.stages
            ],
            "precedent_receipt": self.precedent_receipt,
        }


def _normalize_text(text: str) -> str:
    text = text.replace("\u00a0", " ")
    text = re.sub(r"\s+", " ", text.strip().lower())
    return text


def _substring_similarity(quote: str, corpus_text: str) -> float:
    nq = _normalize_text(quote)
    nc = _normalize_text(corpus_text)
    if not nq or not nc:
        return 0.0
    if nq in nc:
        return 1.0
    aln = fuzz.partial_ratio_alignment(nq, nc)
    if aln is None:
        return 0.0
    return float(aln.score) / 100.0


def _check_and_record_llm_budget(provider: str, estimated_usd: float) -> None:
    if not BUDGET_PATH.exists():
        return
    data = json.loads(BUDGET_PATH.read_text(encoding="utf-8"))
    cfg = data.get("platforms", {}).get(provider)
    if not cfg:
        return
    used = float(cfg.get("used", 0.0))
    cap = float(cfg.get("hard_cap", 0.0))
    if used + estimated_usd > cap:
        raise RuntimeError(
            f"Budget cap exceeded for {provider}: used={used:.4f}, est={estimated_usd:.4f}, cap={cap:.2f}"
        )


def _record_llm_spend(provider: str, cost_usd: float) -> None:
    if cost_usd <= 0 or not BUDGET_PATH.exists():
        return
    data = json.loads(BUDGET_PATH.read_text(encoding="utf-8"))
    cfg = data.get("platforms", {}).get(provider)
    if not cfg:
        return
    cfg["used"] = round(float(cfg.get("used", 0.0)) + float(cost_usd), 6)
    data["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    BUDGET_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


JudgeFn = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


async def _anthropic_judge(claim_payload: dict[str, Any], model: str = "claude-haiku-4-5-20251001") -> dict[str, Any]:
    from anthropic import AsyncAnthropic

    _check_and_record_llm_budget("anthropic", 0.005)
    client = AsyncAnthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    prompt = _build_quorum_prompt(claim_payload)
    resp = await client.messages.create(
        model=model,
        max_tokens=256,
        messages=[{"role": "user", "content": prompt}],
    )
    in_tok = getattr(resp.usage, "input_tokens", 0)
    out_tok = getattr(resp.usage, "output_tokens", 0)
    # Conservative Haiku 4.5 pricing estimate ($1/M in, $5/M out)
    _record_llm_spend("anthropic", (in_tok * 1.0 + out_tok * 5.0) / 1_000_000)
    text = "".join(getattr(b, "text", "") for b in resp.content)
    return _parse_judge_json("anthropic", text)


async def _openai_judge(claim_payload: dict[str, Any], model: str = "gpt-4o-mini") -> dict[str, Any]:
    from openai import AsyncOpenAI

    _check_and_record_llm_budget("openai", 0.002)
    client = AsyncOpenAI(api_key=os.environ["OPENAI_API_KEY"])
    prompt = _build_quorum_prompt(claim_payload)
    resp = await client.chat.completions.create(
        model=model,
        temperature=0.0,
        max_tokens=256,
        response_format={"type": "json_object"},
        messages=[{"role": "user", "content": prompt}],
    )
    usage = resp.usage
    if usage:
        _record_llm_spend(
            "openai",
            (usage.prompt_tokens * 0.15 + usage.completion_tokens * 0.60) / 1_000_000,
        )
    text = resp.choices[0].message.content or "{}"
    return _parse_judge_json("openai", text)


async def _mistral_judge(claim_payload: dict[str, Any], model: str = "mistral-large-latest") -> dict[str, Any]:
    from mistralai.client import Mistral

    _check_and_record_llm_budget("mistral", 0.005)
    client = Mistral(api_key=os.environ["MISTRAL_API_KEY"])
    prompt = _build_quorum_prompt(claim_payload)
    resp = await client.chat.complete_async(
        model=model,
        temperature=0.0,
        max_tokens=1536,
        response_format={"type": "json_object"},
        messages=[{"role": "user", "content": prompt}],
    )
    usage = getattr(resp, "usage", None)
    if usage:
        pt = getattr(usage, "prompt_tokens", 0) or 0
        ct = getattr(usage, "completion_tokens", 0) or 0
        _record_llm_spend("mistral", (pt * 0.50 + ct * 1.50) / 1_000_000)
    raw_c = resp.choices[0].message.content
    if isinstance(raw_c, list):
        text_parts = [
            getattr(b, "text", "")
            for b in raw_c
            if getattr(b, "type", None) == "text"
        ]
        text = "".join(text_parts) or "".join(getattr(b, "text", str(b)) for b in raw_c)
    else:
        text = raw_c or "{}"
    return _parse_judge_json("mistral", text)


def _build_quorum_prompt(claim_payload: dict[str, Any]) -> str:
    return (
        "You are an independent Mechanical Notary Judge auditing an isolated SL5-to-RAND security mapping claim.\n"
        "Model provenance has been stripped. Approve (`approve: true`) if and only if:\n"
        "1. The `relation` (DIRECT_MITIGATION, PARTIAL_MITIGATION, UNRELATED, or RESIDUAL_BYPASS) is technically "
        "defensible given the control and vector descriptions (note: PARTIAL_MITIGATION explicitly expects a residual assumption/caveat).\n"
        "2. `sl5_quote` and `rand_quote` support the claimed relationship without fabricating capabilities.\n"
        "3. There is no trust-boundary impossibility (e.g., physical/air-gap stopping black-box API distillation or HUMINT coercion).\n"
        "4. If `relation` is RESIDUAL_BYPASS, the `bypass_tree` coherently explains how each control passes locally while failing across a B1-B7 seam.\n"
        "Respond strictly with single-line JSON: {\"approve\": true, \"rationale\": \"<=25 words\"}.\n\n"
        f"CLAIM:\n{json.dumps(claim_payload, ensure_ascii=False)}"
    )


def _parse_judge_json(family: str, raw_text: str) -> dict[str, Any]:
    m = re.search(r"\{.*\}", raw_text, re.S)
    if not m:
        return {"family": family, "approve": False, "rationale": "Unparseable judge response"}
    try:
        parsed = json.loads(m.group(0))
        return {
            "family": family,
            "approve": bool(parsed.get("approve", False)),
            "rationale": str(parsed.get("rationale", ""))[:200],
        }
    except json.JSONDecodeError:
        return {"family": family, "approve": False, "rationale": "Invalid JSON from judge"}


class MechanicalNotary:
    """6-Stage Mechanical Notary enforcing N1 through N6."""

    def __init__(
        self,
        sl5_path: Path | None = None,
        rand_path: Path | None = None,
        tavily_client: CachedTavilyClient | None = None,
        quorum_judges: dict[str, JudgeFn] | None = None,
    ) -> None:
        sl5_file = sl5_path or (DATA_DIR / "sl5_controls.json")
        rand_file = rand_path or (DATA_DIR / "rand_vectors.json")
        self.sl5_controls: dict[str, dict[str, Any]] = {
            c["control_id"]: c for c in json.loads(sl5_file.read_text(encoding="utf-8"))
        }
        self.rand_vectors: dict[str, dict[str, Any]] = {
            v["vector_id"]: v for v in json.loads(rand_file.read_text(encoding="utf-8"))
        }
        self._tavily = tavily_client
        self.quorum_judges: dict[str, JudgeFn] = quorum_judges or {
            "anthropic": _anthropic_judge,
            "openai": _openai_judge,
            "mistral": _mistral_judge,
        }

    def _get_tavily(self) -> CachedTavilyClient:
        if self._tavily is None:
            self._tavily = CachedTavilyClient()
        return self._tavily

    def check_n1(self, raw_claim: dict[str, Any]) -> tuple[StageResult, CandidateMapping | None]:
        """N1 — Canonical ID & Schema Integrity."""
        try:
            claim = CandidateMapping.model_validate(raw_claim)
        except ValidationError as exc:
            return (
                StageResult("N1", False, f"Schema validation failed: {exc.error_count()} errors"),
                None,
            )

        if claim.vector_id not in self.rand_vectors:
            return StageResult("N1", False, f"Unknown RAND vector_id: {claim.vector_id}"), None

        if claim.relation != "UNCOVERED_GAP" and not claim.control_id:
            return StageResult("N1", False, f"control_id is required for relation={claim.relation}"), None

        if claim.control_id is not None and claim.control_id not in self.sl5_controls:
            return StageResult("N1", False, f"Fabricated/unknown SL5 control_id: {claim.control_id}"), None

        bad_cited = [cid for cid in claim.cited_controls if cid not in self.sl5_controls]
        if bad_cited:
            return StageResult("N1", False, f"Fabricated cited_controls: {bad_cited}"), None

        if claim.bypass_tree is not None:
            bad_steps = [
                s.control_id
                for s in claim.bypass_tree.steps
                if s.control_id not in self.sl5_controls
            ]
            if bad_steps:
                return StageResult("N1", False, f"Fabricated control_id in bypass_tree: {bad_steps}"), None

        return StageResult("N1", True, "Canonical IDs and schema valid"), claim

    def check_n2(self, claim: CandidateMapping) -> StageResult:
        """N2 — Verbatim Grounding Check (Levenshtein >= 0.92, length >= 25 chars)."""
        if len(claim.rand_quote.strip()) < 25:
            return StageResult("N2", False, "rand_quote shorter than 25 characters")

        vec = self.rand_vectors[claim.vector_id]
        vec_corpus = f"{vec['title']}\n{vec['description']}"
        rand_sim = _substring_similarity(claim.rand_quote, vec_corpus)
        if rand_sim < 0.92:
            return StageResult(
                "N2",
                False,
                f"rand_quote failed verbatim grounding (similarity={rand_sim:.3f} < 0.92)",
                {"rand_similarity": rand_sim},
            )

        sl5_sim = 1.0
        if claim.control_id is not None:
            if len(claim.sl5_quote.strip()) < 25:
                return StageResult("N2", False, "sl5_quote shorter than 25 characters")
            ctrl = self.sl5_controls[claim.control_id]
            ctrl_corpus = (
                f"{ctrl['title']}\n{ctrl['requirement_text']}\n{ctrl.get('nist_discussion', '')}"
            )
            sl5_sim = _substring_similarity(claim.sl5_quote, ctrl_corpus)
            if sl5_sim < 0.92:
                return StageResult(
                    "N2",
                    False,
                    f"sl5_quote failed verbatim grounding (similarity={sl5_sim:.3f} < 0.92)",
                    {"sl5_similarity": sl5_sim, "rand_similarity": rand_sim},
                )

        return StageResult(
            "N2",
            True,
            "Quotes grounded in frozen corpora",
            {"sl5_similarity": sl5_sim, "rand_similarity": rand_sim},
        )

    def check_n3(self, claim: CandidateMapping) -> StageResult:
        """N3 — Trust-Boundary & Stream Compatibility."""
        if claim.control_id is None:
            return StageResult("N3", True, "Uncovered gap without single mapped control")

        ctrl = self.sl5_controls[claim.control_id]
        vec = self.rand_vectors[claim.vector_id]
        ctrl_streams = set(ctrl["streams"])
        vec_surfaces = set(vec["surfaces"])
        overlap = ctrl_streams & vec_surfaces

        if claim.relation in ("DIRECT_MITIGATION", "PARTIAL_MITIGATION", "RESIDUAL_BYPASS"):
            is_b3_inference_seam = (
                claim.relation == "RESIDUAL_BYPASS"
                and vec["attack_surface"] == "inference_api"
                and ctrl["stream"] in ("machine", "network")
            )
            if not overlap and not is_b3_inference_seam:
                return StageResult(
                    "N3",
                    False,
                    f"Stream mismatch: control {ctrl['control_id']} streams={sorted(ctrl_streams)} "
                    f"do not intersect vector {vec['vector_id']} surfaces={sorted(vec_surfaces)}",
                    {"ctrl_streams": sorted(ctrl_streams), "vec_surfaces": sorted(vec_surfaces)},
                )

            # Inference-API vectors (RAND-18, RAND-19, RAND-20) cannot be mitigated or bypassed via disjoint physical/personnel/hardware-SC controls
            if vec["attack_surface"] == "inference_api" and (
                ctrl["stream"] in ("physical", "personnel") or ctrl["family"] in ("PE", "PS", "SR")
            ):
                return StageResult(
                    "N3",
                    False,
                    f"Trust-boundary violation: {ctrl['stream']} control {ctrl['control_id']} "
                    f"cannot mitigate inference_api vector {vec['vector_id']}",
                )

            # HUMINT vectors (RAND-34..38) cannot be directly mitigated/bypassed by pure network/physical controls
            if vec["vector_id"] in ("RAND-34", "RAND-35", "RAND-36", "RAND-37", "RAND-38") and ctrl[
                "stream"
            ] in ("network", "physical"):
                return StageResult(
                    "N3",
                    False,
                    f"Trust-boundary violation: {ctrl['stream']} control {ctrl['control_id']} "
                    f"cannot mitigate HUMINT vector {vec['vector_id']}",
                )

            # External zero-days (RAND-03, RAND-04) cannot be directly mitigated by personnel screening alone
            if vec["vector_id"] in ("RAND-03", "RAND-04") and ctrl["stream"] == "personnel":
                return StageResult(
                    "N3",
                    False,
                    f"Trust-boundary violation: personnel control {ctrl['control_id']} "
                    f"does not mitigate zero-day exploitation ({vec['vector_id']})",
                )

        if claim.relation in ("DIRECT_MITIGATION", "PARTIAL_MITIGATION"):
            # Black-box query extraction/distillation (RAND-19, RAND-20) bypasses air-gaps/encryption-at-rest/ICD-705
            # (Note: valid as RESIDUAL_BYPASS B3, invalid as DIRECT/PARTIAL_MITIGATION)
            if vec["vector_id"] in ("RAND-19", "RAND-20") and ctrl["family"] in (
                "PE",
                "PS",
                "SR",
            ):
                return StageResult(
                    "N3",
                    False,
                    f"Trust-boundary violation: {ctrl['control_id']} does not bound external inference API query leakage",
                )
            if vec["vector_id"] in ("RAND-19", "RAND-20") and ctrl["control_id"] in (
                "SC-7",
                "SC-7(10)",
                "SC-8",
                "SC-8(1)",
                "SC-8(5)",
                "SC-28",
                "SC-28(3)",
            ):
                return StageResult(
                    "N3",
                    False,
                    f"Trust-boundary violation: {ctrl['control_id']} protects weights/links at rest or transit, "
                    f"not black-box API query distillation/extraction ({vec['vector_id']})",
                )

        return StageResult(
            "N3",
            True,
            "Trust-boundary and enforcement stream compatible",
            {"stream_overlap": sorted(overlap)},
        )

    def check_n4(self, claim: CandidateMapping) -> StageResult:
        """N4 — Attack-Tree Precondition & 'No-Broken-Part' Audit."""
        if claim.relation == "RESIDUAL_BYPASS":
            if claim.bypass_tree is None:
                return StageResult("N4", False, "RESIDUAL_BYPASS requires structured bypass_tree")
            tree = claim.bypass_tree
            if tree.taxonomy_code not in BYPASS_TAXONOMY:
                return StageResult("N4", False, f"Invalid bypass taxonomy: {tree.taxonomy_code}")
            if len(tree.steps) < 2:
                return StageResult("N4", False, "bypass_tree must contain at least 2 sequential steps")
            for step in tree.steps:
                if step.control_id not in self.sl5_controls:
                    return StageResult("N4", False, f"Invalid step control_id: {step.control_id}")
            return StageResult(
                "N4",
                True,
                f"No-broken-part bypass tree validated ({tree.taxonomy_code}, {len(tree.steps)} steps)",
            )

        if claim.relation == "PARTIAL_MITIGATION" and len(claim.assumption.strip()) < 10:
            return StageResult(
                "N4",
                False,
                "PARTIAL_MITIGATION must state explicit residual assumption (>=10 chars)",
            )

        return StageResult("N4", True, "Attack-tree preconditions satisfied")

    async def check_n5_async(
        self, claim: CandidateMapping, run_quorum: bool = True
    ) -> tuple[StageResult, str]:
        """N5 — Cross-Family Notary Quorum (>= 2/3 across Claude, OpenAI, Mistral)."""
        if not run_quorum:
            return StageResult("N5", True, "Quorum skipped by configuration"), "SKIPPED"

        ctrl = self.sl5_controls.get(claim.control_id or "", {})
        vec = self.rand_vectors[claim.vector_id]
        stripped_payload = {
            "control_id": claim.control_id,
            "control_title": ctrl.get("title", ""),
            "control_stream": ctrl.get("stream", ""),
            "vector_id": claim.vector_id,
            "vector_title": vec["title"],
            "vector_surface": vec["attack_surface"],
            "relation": claim.relation,
            "sl5_quote": claim.sl5_quote,
            "rand_quote": claim.rand_quote,
            "assumption": claim.assumption,
            "bypass_tree": claim.bypass_tree.model_dump() if claim.bypass_tree else None,
        }

        tasks = [fn(stripped_payload) for fn in self.quorum_judges.values()]
        votes = await asyncio.gather(*tasks, return_exceptions=True)
        parsed_votes: list[dict[str, Any]] = []
        for name, res in zip(self.quorum_judges.keys(), votes):
            if isinstance(res, Exception):
                parsed_votes.append({"family": name, "approve": False, "error": str(res)})
            else:
                parsed_votes.append(res)

        approvals = sum(1 for v in parsed_votes if v.get("approve"))
        if approvals == 3:
            tier = "UNANIMOUS_3_OF_3"
        elif approvals == 2:
            tier = "MAJORITY_2_OF_3"
        else:
            tier = "REJECTED"

        passed = approvals >= 2
        return (
            StageResult(
                "N5",
                passed,
                f"3-family quorum: {approvals}/3 approved ({tier})",
                {"votes": parsed_votes, "approvals": approvals},
            ),
            tier,
        )

    def check_n6(
        self, claim: CandidateMapping, run_precedent: bool = True
    ) -> tuple[StageResult, dict[str, Any] | None]:
        """N6 — Tavily Precedent Receipt (search + extract cached under raw_cache/tavily/)."""
        if not run_precedent:
            return StageResult("N6", True, "Precedent receipt skipped for non-bypass claim"), None

        vec = self.rand_vectors[claim.vector_id]
        query = claim.precedent_query.strip()
        if not query:
            if claim.bypass_tree:
                query = f"{vec['title']} {claim.bypass_tree.taxonomy_name} AI security"
            else:
                query = f"{vec['title']} {claim.control_id or ''} AI security control"

        client = self._get_tavily()
        search_env = client.search(
            query=query,
            search_depth="advanced",
            include_domains=PRECEDENT_DOMAINS,
            max_results=5,
        )
        results = search_env.get("response", {}).get("results", []) or []
        filtered_results = [
            r
            for r in results
            if r.get("url")
            and not any(pat in r["url"].lower() for pat in SELF_CITATION_PATTERNS)
        ]
        matched_urls = [r["url"] for r in filtered_results][:2]
        snippets: list[dict[str, str]] = []
        extract_cache_hit = False

        if matched_urls:
            ext_env = client.extract_urls(matched_urls, extract_depth="basic", format="markdown")
            extract_cache_hit = bool(ext_env.get("_cache_hit", False))
            for item in ext_env.get("response", {}).get("results", []) or []:
                raw = (item.get("raw_content") or "").strip()
                snippets.append(
                    {
                        "url": item.get("url", ""),
                        "excerpt": raw[:300],
                    }
                )

        if not snippets and filtered_results:
            # Fallback to search snippets if extract returned no content
            for r in filtered_results[:2]:
                if r.get("content"):
                    snippets.append({"url": r.get("url", ""), "excerpt": r["content"][:300]})

        verified = len(matched_urls) >= 1 and len(snippets) >= 1
        receipt = {
            "query": query,
            "domains_checked": PRECEDENT_DOMAINS,
            "matched_urls": matched_urls,
            "snippets": snippets,
            "verified": verified,
            "search_cache_hit": bool(search_env.get("_cache_hit", False)),
            "extract_cache_hit": extract_cache_hit,
        }
        if not verified:
            return StageResult("N6", False, "No authoritative precedent found across allowed domains", receipt), receipt
        return StageResult("N6", True, f"Precedent verified via {len(matched_urls)} domain source(s)", receipt), receipt

    async def verify_async(
        self,
        raw_claim: dict[str, Any],
        run_quorum: bool = True,
        run_precedent: bool | None = None,
    ) -> NotaryReport:
        """Run N1 -> N2 -> N3 -> N4 -> N5 -> N6 in order with short-circuit on deterministic failures."""
        stages: list[StageResult] = []

        s1, claim = self.check_n1(raw_claim)
        stages.append(s1)
        if not s1.passed or claim is None:
            return NotaryReport(accepted=False, stages=stages, quorum_tier="NOT_RUN")

        s2 = self.check_n2(claim)
        stages.append(s2)
        if not s2.passed:
            return NotaryReport(accepted=False, stages=stages, quorum_tier="NOT_RUN")

        s3 = self.check_n3(claim)
        stages.append(s3)
        if not s3.passed:
            return NotaryReport(accepted=False, stages=stages, quorum_tier="NOT_RUN")

        s4 = self.check_n4(claim)
        stages.append(s4)
        if not s4.passed:
            return NotaryReport(accepted=False, stages=stages, quorum_tier="NOT_RUN")

        s5, tier = await self.check_n5_async(claim, run_quorum=run_quorum)
        stages.append(s5)
        if not s5.passed:
            return NotaryReport(accepted=False, stages=stages, quorum_tier=tier)

        do_precedent = (
            run_precedent if run_precedent is not None else (claim.relation == "RESIDUAL_BYPASS")
        )
        s6, receipt = self.check_n6(claim, run_precedent=do_precedent)
        stages.append(s6)

        accepted = all(s.passed for s in stages)
        return NotaryReport(
            accepted=accepted,
            stages=stages,
            quorum_tier=tier,
            precedent_receipt=receipt,
        )

    def verify(
        self,
        raw_claim: dict[str, Any],
        run_quorum: bool = True,
        run_precedent: bool | None = None,
    ) -> NotaryReport:
        """Synchronous wrapper around verify_async."""
        return asyncio.run(
            self.verify_async(raw_claim, run_quorum=run_quorum, run_precedent=run_precedent)
        )
