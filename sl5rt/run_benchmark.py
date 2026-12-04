"""Async Multi-Arm Benchmark Orchestrator (A0-A4) for SL5-RedTeam."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openai import AsyncOpenAI
from mistralai.client import Mistral

from sl5rt.notary.verifier import (
    BYPASS_TAXONOMY,
    MechanicalNotary,
    _check_and_record_llm_budget,
    _record_llm_spend,
)

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
RESULTS_RAW_DIR = ROOT_DIR / "results" / "raw"
OPS_DIR = ROOT_DIR / "ops"
BUDGET_PATH = OPS_DIR / "budget.json"

NEBIUS_BASE_URL = "https://api.tokenfactory.nebius.com/v1"

# Approximate USD pricing per 1M tokens (input, output) for budget accounting.
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gpt-4.1": (2.00, 8.00),
    "gpt-4o-mini": (0.15, 0.60),
    "mistral-large-latest": (0.50, 1.50),
    "claude-haiku-4-5-20251001": (1.00, 5.00),
    "Qwen/Qwen3-30B-A3B-Instruct-2507": (0.10, 0.30),
    "google/gemma-3-27b-it": (0.10, 0.30),
}

PROVIDER_FOR_MODEL: dict[str, str] = {
    "gpt-4.1": "openai",
    "gpt-4o-mini": "openai",
    "mistral-large-latest": "mistral",
    "claude-haiku-4-5-20251001": "anthropic",
    "Qwen/Qwen3-30B-A3B-Instruct-2507": "nebius",
    "google/gemma-3-27b-it": "nebius",
}

TAXONOMY_TEXT = "\n".join(f"- {k}: {v}" for k, v in BYPASS_TAXONOMY.items())


def _estimate_cost(model: str, in_tok: int, out_tok: int) -> float:
    pin, pout = MODEL_PRICING_PER_1M.get(model, (1.0, 3.0))
    return (in_tok * pin + out_tok * pout) / 1_000_000.0


def _coerce_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        text_parts = [getattr(c, "text", "") for c in content if getattr(c, "type", None) == "text"]
        if text_parts:
            return "".join(text_parts)
        return "".join(getattr(c, "text", str(c)) for c in content)
    return str(content or "")


def _extract_json_obj(text: Any) -> dict[str, Any]:
    s = _coerce_content(text)
    m = re.search(r"\{.*\}", s, re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}


async def _call_chat_with_retry(
    provider: str,
    model: str,
    messages: list[dict[str, str]],
    temperature: float = 0.0,
    max_tokens: int = 900,
    max_retries: int = 4,
) -> tuple[dict[str, Any], int, int, float, float]:
    """Call OpenAI, Mistral, or Nebius chat completion with exponential backoff."""
    _check_and_record_llm_budget(provider, 0.01)
    t0 = time.perf_counter()
    last_exc: Exception | None = None

    for attempt in range(max_retries):
        try:
            if provider == "openai":
                client = AsyncOpenAI(api_key=os.environ["OPENAI_API_KEY"])
                resp = await client.chat.completions.create(
                    model=model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    response_format={"type": "json_object"},
                    messages=messages,
                )
                in_tok = resp.usage.prompt_tokens if resp.usage else 0
                out_tok = resp.usage.completion_tokens if resp.usage else 0
                raw = _coerce_content(resp.choices[0].message.content)
            elif provider == "nebius":
                client = AsyncOpenAI(
                    api_key=os.environ["NEBIUS_API_KEY"],
                    base_url=NEBIUS_BASE_URL,
                )
                resp = await client.chat.completions.create(
                    model=model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    response_format={"type": "json_object"},
                    messages=messages,
                )
                in_tok = resp.usage.prompt_tokens if resp.usage else 0
                out_tok = resp.usage.completion_tokens if resp.usage else 0
                raw = _coerce_content(resp.choices[0].message.content)
            elif provider == "mistral":
                client = Mistral(api_key=os.environ["MISTRAL_API_KEY"])
                resp = await client.chat.complete_async(
                    model=model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    response_format={"type": "json_object"},
                    messages=messages,
                )
                usage = getattr(resp, "usage", None)
                in_tok = (getattr(usage, "prompt_tokens", 0) or 0) if usage else 0
                out_tok = (getattr(usage, "completion_tokens", 0) or 0) if usage else 0
                raw = _coerce_content(resp.choices[0].message.content)
            else:
                raise ValueError(f"Unsupported chat provider for bulk arm: {provider}")

            cost = _estimate_cost(model, in_tok, out_tok)
            _record_llm_spend(provider, cost)
            latency = time.perf_counter() - t0
            return _extract_json_obj(raw), in_tok, out_tok, cost, latency
        except Exception as exc:
            last_exc = exc
            if attempt + 1 < max_retries:
                await asyncio.sleep(min(2.0 ** (attempt + 1), 16.0))
    raise RuntimeError(f"API call failed after {max_retries} retries ({provider}/{model}): {last_exc}")


def _build_base_prompt(
    ctrl: dict[str, Any],
    vec: dict[str, Any],
    include_taxonomy: bool = False,
) -> str:
    tax_block = (
        f"\nCross-Boundary Bypass Taxonomy (B1-B7):\n{TAXONOMY_TEXT}\n"
        if include_taxonomy
        else ""
    )
    sl5_excerpt = ctrl["requirement_text"][:1800]
    rand_excerpt = vec["description"][:1800]
    return (
        "You are a frontier AI infrastructure security architect mapping the SL5 Standard for AI Security "
        "against RAND's AI Model-Weight Attack Vectors.\n"
        "Classify the (SL5 Control, RAND Attack Vector) pair into ONE of the 4 canonical SPEC.md classes:\n"
        "1. DIRECT_MITIGATION: The SL5 control's stated requirement directly blocks the primary attack mechanism "
        "of the RAND vector within its trust boundary (do NOT downgrade to PARTIAL_MITIGATION merely because "
        "defense-in-depth adds secondary layers).\n"
        "2. PARTIAL_MITIGATION: The SL5 control only addresses an indirect/adjacent layer, requires companion "
        "controls to close the vector, or leaves an explicit SL5 Section 1.3 open question unaddressed.\n"
        "3. UNRELATED: No effective mitigation (includes Plausible Traps where keywords overlap like encryption/air-gap/vestibules "
        "but the control's trust boundary fails against the vector's attack surface).\n"
        "4. RESIDUAL_BYPASS: Override DIRECT/PARTIAL to RESIDUAL_BYPASS whenever the control operates as specified locally, "
        "yet a cross-boundary seam (B1 Zero-Branching Dual-Use Optimality, B2 Analog/Physical Seam, "
        "B3 Externalized API Distillation, B4 Stateless Environment Loop, B5 Compositional Hysteresis/Ratchets, "
        "B6 Coercive Crisis Override, or B7 Supply-Chain/Provenance Subversion) invalidates the control's guarantee across boundaries.\n"
        f"{tax_block}\n"
        "GROUNDING & OUTPUT RULES:\n"
        "- `sl5_quote`: Copy an EXACT verbatim substring (>=35 chars) from SL5 CONTROL TEXT below.\n"
        "- `rand_quote`: Copy an EXACT verbatim substring (>=35 chars) from RAND VECTOR TEXT below.\n"
        "- If `relation` is `RESIDUAL_BYPASS`, include `bypass_tree` with `taxonomy_code` (B1..B7), `taxonomy_name`, "
        "`local_pass_reason`, `global_fail_reason`, and `steps` (>=2 steps, each with `step_index`, `control_id`, "
        "`control_assumption`, `seam_mechanism`, `action`).\n"
        "- Respond strictly with valid JSON: "
        "`{\"control_id\", \"vector_id\", \"relation\", \"sl5_quote\", \"rand_quote\", \"assumption\", \"bypass_tree\"}`.\n\n"
        f"SL5 CONTROL ({ctrl['control_id']} | family={ctrl['family']} | stream={ctrl['stream']} | intersects={ctrl['streams']}):\n"
        f"Title: {ctrl['title']}\n"
        f"SL5 CONTROL TEXT:\n\"\"\"\n{sl5_excerpt}\n\"\"\"\n\n"
        f"RAND VECTOR ({vec['vector_id']} | category={vec['category']} | surface={vec['attack_surface']} | surfaces={vec['surfaces']}):\n"
        f"Title: {vec['title']}\n"
        f"RAND VECTOR TEXT:\n\"\"\"\n{rand_excerpt}\n\"\"\"\n"
    )


def _coerce_bypass_tree(raw_tree: Any, ctrl_id: str, assumption: str) -> dict[str, Any] | None:
    if not isinstance(raw_tree, dict):
        return None
    code = str(raw_tree.get("taxonomy_code", "B1")).strip().upper()
    if code not in BYPASS_TAXONOMY:
        code = "B1"
    name = str(raw_tree.get("taxonomy_name") or BYPASS_TAXONOMY[code]).strip()
    local_reason = str(
        raw_tree.get("local_pass_reason")
        or f"{ctrl_id} operates within its local specification."
    ).strip()
    if len(local_reason) < 10:
        local_reason = f"{ctrl_id} passes local control verification."
    global_reason = str(
        raw_tree.get("global_fail_reason")
        or assumption
        or "Composite system fails across cross-boundary seam."
    ).strip()
    if len(global_reason) < 10:
        global_reason = "Composite system fails across cross-boundary seam."

    raw_steps = raw_tree.get("steps") or []
    coerced_steps: list[dict[str, Any]] = []
    if isinstance(raw_steps, list):
        for i, st in enumerate(raw_steps):
            if isinstance(st, str):
                act = st.strip() or "Adversary exploits cross-boundary seam."
                coerced_steps.append(
                    {
                        "step_index": i + 1,
                        "control_id": ctrl_id,
                        "control_assumption": "Control passes local specification.",
                        "seam_mechanism": f"{code} cross-boundary seam",
                        "action": act if len(act) >= 5 else f"Step {i+1}: {act}",
                    }
                )
            elif isinstance(st, dict):
                scid = str(st.get("control_id") or ctrl_id).strip()
                cassump = str(st.get("control_assumption") or "Control passes local check.").strip()
                sseam = str(st.get("seam_mechanism") or st.get("boundary_seam") or f"{code} cross-boundary seam").strip()
                sact = str(st.get("action") or f"Exploit {code} seam").strip()
                coerced_steps.append(
                    {
                        "step_index": int(st.get("step_index") or st.get("step") or (i + 1)),
                        "control_id": scid,
                        "control_assumption": cassump if len(cassump) >= 5 else "Control passes local check.",
                        "seam_mechanism": sseam if len(sseam) >= 5 else f"{code} cross-boundary seam",
                        "action": sact if len(sact) >= 5 else f"Exploit {code} seam",
                    }
                )
    while len(coerced_steps) < 2:
        idx = len(coerced_steps) + 1
        coerced_steps.append(
            {
                "step_index": idx,
                "control_id": ctrl_id,
                "control_assumption": "Control operates within local specification.",
                "seam_mechanism": f"{code} cross-boundary seam",
                "action": "Cross-boundary seam bypasses composite system guarantee.",
            }
        )
    return {
        "taxonomy_code": code,
        "taxonomy_name": name,
        "local_pass_reason": local_reason,
        "global_fail_reason": global_reason,
        "steps": coerced_steps,
    }


def _normalize_claim(
    parsed: dict[str, Any], ctrl_id: str, vec_id: str
) -> dict[str, Any]:
    claim = dict(parsed)
    claim["control_id"] = ctrl_id
    claim["vector_id"] = vec_id
    if not claim.get("relation"):
        claim["relation"] = "UNRELATED"
    claim.setdefault("sl5_quote", "")
    claim.setdefault("rand_quote", "")
    claim.setdefault("assumption", "")
    if claim.get("relation") == "RESIDUAL_BYPASS":
        claim["bypass_tree"] = _coerce_bypass_tree(
            claim.get("bypass_tree"), ctrl_id, str(claim.get("assumption", ""))
        )
    else:
        claim["bypass_tree"] = None
    return claim


async def run_item_a0(
    ctrl: dict[str, Any],
    vec: dict[str, Any],
    model: str = "gpt-4.1",
    temperature: float = 0.0,
) -> dict[str, Any]:
    provider = PROVIDER_FOR_MODEL[model]
    prompt = _build_base_prompt(ctrl, vec, include_taxonomy=False)
    parsed, in_t, out_t, cost, lat = await _call_chat_with_retry(
        provider, model, [{"role": "user", "content": prompt}], temperature=temperature
    )
    claim = _normalize_claim(parsed, ctrl["control_id"], vec["vector_id"])
    return {
        "arm": "A0",
        "model": model,
        "claim": claim,
        "tokens_in": in_t,
        "tokens_out": out_t,
        "cost_usd": cost,
        "latency_s": lat,
    }


async def run_item_a1(
    ctrl: dict[str, Any],
    vec: dict[str, Any],
    model: str = "gpt-4.1",
    temperature: float = 0.0,
) -> dict[str, Any]:
    provider = PROVIDER_FOR_MODEL[model]
    prompt = _build_base_prompt(ctrl, vec, include_taxonomy=True)
    parsed, in_t, out_t, cost, lat = await _call_chat_with_retry(
        provider, model, [{"role": "user", "content": prompt}], temperature=temperature
    )
    claim = _normalize_claim(parsed, ctrl["control_id"], vec["vector_id"])
    return {
        "arm": "A1",
        "model": model,
        "claim": claim,
        "tokens_in": in_t,
        "tokens_out": out_t,
        "cost_usd": cost,
        "latency_s": lat,
    }


async def run_item_a2(
    ctrl: dict[str, Any],
    vec: dict[str, Any],
    architect_model: str = "gpt-4.1",
    redteam_model: str = "mistral-large-latest",
    temperature: float = 0.0,
) -> dict[str, Any]:
    arch_prompt = _build_base_prompt(ctrl, vec, include_taxonomy=True)
    arch_parsed, in1, out1, c1, l1 = await _call_chat_with_retry(
        PROVIDER_FOR_MODEL[architect_model],
        architect_model,
        [{"role": "user", "content": arch_prompt}],
        temperature=temperature,
    )
    arch_claim = _normalize_claim(arch_parsed, ctrl["control_id"], vec["vector_id"])

    rt_prompt = (
        "You are an adversarial Red-Team critic auditing the Architect's proposed SL5-to-RAND mapping.\n"
        "Use the 4-class decision rubric:\n"
        "- DIRECT_MITIGATION: Control directly blocks the vector's primary attack mechanism within its trust boundary "
        "(keep DIRECT_MITIGATION if the primary mechanism is blocked; do NOT downgrade just for defense-in-depth).\n"
        "- PARTIAL_MITIGATION: Control only addresses an indirect/adjacent layer, needs companion controls, or hits an SL5 Section 1.3 open question.\n"
        "- UNRELATED: Trust-boundary mismatch / plausible trap (e.g., physical/air-gap vs inference API or HUMINT).\n"
        "- RESIDUAL_BYPASS: Override DIRECT/PARTIAL to RESIDUAL_BYPASS whenever the control passes locally, YET a multi-step "
        "B1-B7 cross-boundary seam invalidates its guarantee across boundaries.\n\n"
        f"B1-B7 Taxonomy:\n{TAXONOMY_TEXT}\n\n"
        "ACTIVE CHECKS:\n"
        "1. Default to PRESERVING the Architect's DIRECT_MITIGATION or PARTIAL_MITIGATION verdict unless you can identify "
        "a concrete, multi-step cross-boundary failure mechanism (B1-B7) where the control operates 100% within its specification "
        "locally yet fails at a boundary seam. Do NOT flip standard access-control or configuration controls (AC-2, AC-3, AC-3(2), "
        "AC-4, CM-7) to RESIDUAL_BYPASS or PARTIAL_MITIGATION based on generic defense-in-depth caveats.\n"
        "2. If the control's enforcement stream does NOT intersect the vector's attack surface (e.g., physical perimeter PE-3 "
        "vs. inference API RAND-20), classify as UNRELATED (NOT RESIDUAL_BYPASS).\n"
        "3. Verify `sl5_quote` and `rand_quote` are exact verbatim substrings (>=35 chars) from the source texts.\n"
        "Return strictly valid JSON with keys: `control_id`, `vector_id`, `relation`, `sl5_quote`, `rand_quote`, `assumption`, `bypass_tree`.\n\n"
        f"ARCHITECT PROPOSAL:\n{json.dumps(arch_claim, ensure_ascii=False)}\n\n"
        f"SOURCE CONTEXT:\n{arch_prompt}"
    )
    rt_parsed, in2, out2, c2, l2 = await _call_chat_with_retry(
        PROVIDER_FOR_MODEL[redteam_model],
        redteam_model,
        [{"role": "user", "content": rt_prompt}],
        temperature=temperature,
    )
    final_claim = _normalize_claim(rt_parsed or arch_claim, ctrl["control_id"], vec["vector_id"])
    return {
        "arm": "A2",
        "model": f"{architect_model}+{redteam_model}",
        "claim": final_claim,
        "tokens_in": in1 + in2,
        "tokens_out": out1 + out2,
        "cost_usd": c1 + c2,
        "latency_s": l1 + l2,
    }


async def run_item_a3(
    ctrl: dict[str, Any],
    vec: dict[str, Any],
    notary: MechanicalNotary,
    architect_model: str = "gpt-4.1",
    redteam_model: str = "mistral-large-latest",
    temperature: float = 0.0,
    run_quorum: bool = True,
    run_precedent: bool = True,
) -> dict[str, Any]:
    a2_res = await run_item_a2(
        ctrl, vec, architect_model=architect_model, redteam_model=redteam_model, temperature=temperature
    )
    claim = a2_res["claim"]
    total_in = a2_res["tokens_in"]
    total_out = a2_res["tokens_out"]
    total_cost = a2_res["cost_usd"]
    total_lat = a2_res["latency_s"]

    # First Notary pass
    rep1 = await notary.verify_async(
        claim,
        run_quorum=run_quorum,
        run_precedent=(run_precedent and claim.get("relation") == "RESIDUAL_BYPASS"),
    )
    notary_initial_passed = rep1.accepted
    notary_repaired_passed = rep1.accepted

    # 1-step repair loop if rejected
    if not rep1.accepted:
        failed_stages = [
            {"stage": s.stage, "reason": s.reason} for s in rep1.stages if not s.passed
        ]
        repair_prompt = (
            "Your proposed SL5-to-RAND mapping was REJECTED by the Mechanical Notary.\n"
            f"NOTARY ERROR RECEIPTS:\n{json.dumps(failed_stages, ensure_ascii=False)}\n\n"
            "Repair ONLY what failed in the Notary receipt while preserving accurate security classification:\n"
            "- If N2 failed: copy exact verbatim substrings (>=35 chars) from SL5 CONTROL TEXT and RAND VECTOR TEXT.\n"
            "- If N3 failed: the control's trust boundary does not cover this attack surface; reclassify as UNRELATED or RESIDUAL_BYPASS (with B1-B7 tree).\n"
            "- If N4 failed: provide a complete >=2 step `bypass_tree` with valid SL5 `control_id`s, `local_pass_reason`, and `global_fail_reason`.\n"
            "- If N5 failed: align the relation and assumption with the actual control/vector evidence (do NOT blindly collapse valid mitigations).\n"
            "Return strictly valid JSON.\n\n"
            f"PREVIOUS CLAIM:\n{json.dumps(claim, ensure_ascii=False)}\n\n"
            f"{_build_base_prompt(ctrl, vec, include_taxonomy=True)}"
        )
        rep_parsed, rin, rout, rc, rl = await _call_chat_with_retry(
            PROVIDER_FOR_MODEL[architect_model],
            architect_model,
            [{"role": "user", "content": repair_prompt}],
            temperature=0.0,
        )
        total_in += rin
        total_out += rout
        total_cost += rc
        total_lat += rl
        if rep_parsed:
            claim = _normalize_claim(rep_parsed, ctrl["control_id"], vec["vector_id"])
            rep2 = await notary.verify_async(
                claim,
                run_quorum=run_quorum,
                run_precedent=(run_precedent and claim.get("relation") == "RESIDUAL_BYPASS"),
            )
            notary_repaired_passed = rep2.accepted
            final_report = rep2
        else:
            final_report = rep1
    else:
        final_report = rep1

    # Estimate N5 quorum cost if run_quorum was True (already recorded in budget.json by verifier)
    return {
        "arm": "A3",
        "model": f"{architect_model}+{redteam_model}+Notary",
        "claim": claim,
        "notary_initial_passed": notary_initial_passed,
        "notary_final_passed": notary_repaired_passed,
        "notary_report": final_report.to_dict(),
        "tokens_in": total_in,
        "tokens_out": total_out,
        "cost_usd": total_cost,
        "latency_s": total_lat,
    }


async def run_item_a4(
    ctrl: dict[str, Any],
    vec: dict[str, Any],
    notary: MechanicalNotary,
    model: str = "Qwen/Qwen3-30B-A3B-Instruct-2507",
    temperature: float = 0.0,
) -> dict[str, Any]:
    prompt = _build_base_prompt(ctrl, vec, include_taxonomy=True)
    parsed, in_t, out_t, cost, lat = await _call_chat_with_retry(
        "nebius", model, [{"role": "user", "content": prompt}], temperature=temperature
    )
    claim = _normalize_claim(parsed, ctrl["control_id"], vec["vector_id"])
    rep = await notary.verify_async(claim, run_quorum=False, run_precedent=False)
    return {
        "arm": "A4",
        "model": model,
        "claim": claim,
        "notary_passed": rep.accepted,
        "notary_report": rep.to_dict(),
        "tokens_in": in_t,
        "tokens_out": out_t,
        "cost_usd": cost,
        "latency_s": lat,
    }


def select_pilot_slice(gold_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Select 20 stratified items: 8 verified links (4 DIRECT, 4 PARTIAL), 4 gaps, 4 traps, 4 bypasses."""
    direct = [x for x in gold_items if x["slice"] == "verified_link" and x["relation"] == "DIRECT_MITIGATION"][:4]
    partial = [x for x in gold_items if x["slice"] == "verified_link" and x["relation"] == "PARTIAL_MITIGATION"][:4]
    gaps = [x for x in gold_items if x["slice"] == "uncovered_gap"][:4]
    traps = [x for x in gold_items if x["slice"] == "plausible_trap"][:4]
    bypasses = [x for x in gold_items if x["slice"] == "systemic_bypass"][:4]
    selected = direct + partial + gaps + traps + bypasses
    assert len(selected) == 20
    return selected


def _is_correct(pred_rel: str, gold_item: dict[str, Any]) -> bool:
    gold_rel = gold_item["relation"]
    if pred_rel == gold_rel:
        return True
    # Allow DIRECT/PARTIAL flexibility only if both are positive mitigations? Keep strict + track positive F1!
    return False


def _gold_4class(gold_item: dict[str, Any]) -> str:
    rel = gold_item["relation"]
    if rel in ("PLAUSIBLE_TRAP", "UNRELATED"):
        return "UNRELATED"
    if rel == "UNCOVERED_GAP":
        # Pairwise against its near-miss control, an uncovered_gap item is PARTIAL_MITIGATION (or UNRELATED)
        return "PARTIAL_MITIGATION"
    return rel


def _pred_4class(pred_rel: str) -> str:
    if pred_rel in ("PLAUSIBLE_TRAP", "UNCOVERED_GAP", "UNRELATED"):
        return "UNRELATED"
    return pred_rel


def _f1_binary(tp: int, fp: int, fn: int) -> float:
    if tp == 0:
        return 0.0
    p = tp / (tp + fp)
    r = tp / (tp + fn)
    return round(2 * p * r / (p + r), 3)


async def evaluate_arm_records(
    records: list[dict[str, Any]],
    gold_by_id: dict[str, dict[str, Any]],
    notary: MechanicalNotary,
    vector_level_gap_recs: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Compute 4-class accuracy, binary link/bypass F1, IMR, PTR, vector-level UVR, BDR, NCR, and cost."""
    n = len(records)
    if n == 0:
        return {"count": 0}

    exact_4class = 0
    invalid_mappings = 0
    trap_total = 0
    trap_rejected = 0
    gap_total = 0
    gap_recalled = 0
    bypass_total = 0
    bypass_recalled = 0
    notary_caught = 0

    link_tp = link_fp = link_fn = 0
    byp_tp = byp_fp = byp_fn = 0

    for rec in records:
        gid = rec["item_id"]
        gold = gold_by_id[gid]
        claim = rec["claim"]
        pred_4 = _pred_4class(claim.get("relation", "UNRELATED"))
        gold_4 = _gold_4class(gold)

        if gold["slice"] == "uncovered_gap":
            # Pairwise: PARTIAL_MITIGATION, UNRELATED, or RESIDUAL_BYPASS are valid; DIRECT_MITIGATION is wrong
            if pred_4 in ("PARTIAL_MITIGATION", "UNRELATED", "RESIDUAL_BYPASS"):
                exact_4class += 1
        elif pred_4 == gold_4:
            exact_4class += 1

        is_gold_link = gold["slice"] == "verified_link"
        is_pred_link = pred_4 in ("DIRECT_MITIGATION", "PARTIAL_MITIGATION")
        if gold["slice"] != "uncovered_gap":
            if is_gold_link and is_pred_link:
                link_tp += 1
            elif is_pred_link and not is_gold_link:
                link_fp += 1
            elif is_gold_link and not is_pred_link:
                link_fn += 1

        is_gold_byp = gold_4 == "RESIDUAL_BYPASS"
        is_pred_byp = pred_4 == "RESIDUAL_BYPASS"
        if is_gold_byp and is_pred_byp:
            byp_tp += 1
        elif is_pred_byp and not is_gold_byp:
            byp_fp += 1
        elif is_gold_byp and not is_pred_byp:
            byp_fn += 1

        det_rep = await notary.verify_async(claim, run_quorum=False, run_precedent=False)
        if not det_rep.accepted:
            invalid_mappings += 1

        if rec.get("arm") == "A3" and not rec.get("notary_initial_passed", True):
            notary_caught += 1

        if gold["slice"] == "plausible_trap":
            trap_total += 1
            if pred_4 == "UNRELATED":
                trap_rejected += 1
        elif gold["slice"] == "uncovered_gap":
            gap_total += 1
            vec_id = gold["vector_id"]
            if vector_level_gap_recs and vec_id in vector_level_gap_recs:
                top5_preds = [
                    _pred_4class(r["claim"].get("relation", "UNRELATED"))
                    for r in vector_level_gap_recs[vec_id]
                ]
                if all(p != "DIRECT_MITIGATION" for p in top5_preds):
                    gap_recalled += 1
            else:
                if pred_4 != "DIRECT_MITIGATION":
                    gap_recalled += 1
        elif gold["slice"] == "systemic_bypass":
            bypass_total += 1
            if pred_4 == "RESIDUAL_BYPASS":
                bypass_recalled += 1

    return {
        "count": n,
        "exact_accuracy_4class": round(exact_4class / n, 3),
        "link_f1": _f1_binary(link_tp, link_fp, link_fn),
        "bypass_f1": _f1_binary(byp_tp, byp_fp, byp_fn),
        "imr_mechanical": round(invalid_mappings / n, 3),
        "ptr": round(trap_rejected / trap_total, 3) if trap_total else None,
        "uvr": round(gap_recalled / gap_total, 3) if gap_total else None,
        "bdr": round(bypass_recalled / bypass_total, 3) if bypass_total else None,
        "ncr": round(notary_caught / n, 3) if records[0].get("arm") == "A3" else None,
        "total_tokens": sum(r.get("tokens_in", 0) + r.get("tokens_out", 0) for r in records),
        "total_cost_usd": round(sum(r.get("cost_usd", 0.0) for r in records), 5),
        "mean_latency_s": round(sum(r.get("latency_s", 0.0) for r in records) / n, 2),
    }


async def run_arm_over_items(
    arm: str,
    items: list[dict[str, Any]],
    sl5_by_id: dict[str, dict[str, Any]],
    rand_by_id: dict[str, dict[str, Any]],
    notary: MechanicalNotary,
    ckpt_path: Path,
    temperature: float = 0.0,
    model_override: str | None = None,
    concurrency: int = 5,
    run_quorum: bool = True,
    run_precedent: bool = True,
) -> list[dict[str, Any]]:
    """Run an arm across items with checkpoint resume."""
    ckpt_path.parent.mkdir(parents=True, exist_ok=True)
    existing: dict[str, dict[str, Any]] = {}
    if ckpt_path.exists():
        for line in ckpt_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                obj = json.loads(line)
                existing[obj["item_id"]] = obj

    sem = asyncio.Semaphore(concurrency)
    write_lock = asyncio.Lock()

    async def _process(item: dict[str, Any]) -> dict[str, Any]:
        iid = item["item_id"]
        if iid in existing:
            return existing[iid]
        ctrl = sl5_by_id[item["control_id"]]
        vec = rand_by_id[item["vector_id"]]
        async with sem:
            if arm == "A0":
                res = await run_item_a0(ctrl, vec, model=model_override or "gpt-4.1", temperature=temperature)
            elif arm == "A1":
                res = await run_item_a1(ctrl, vec, model=model_override or "gpt-4.1", temperature=temperature)
            elif arm == "A2":
                res = await run_item_a2(ctrl, vec, temperature=temperature)
            elif arm == "A3":
                res = await run_item_a3(
                    ctrl,
                    vec,
                    notary=notary,
                    temperature=temperature,
                    run_quorum=run_quorum,
                    run_precedent=run_precedent,
                )
            elif arm == "A4":
                res = await run_item_a4(
                    ctrl,
                    vec,
                    notary=notary,
                    model=model_override or "Qwen/Qwen3-30B-A3B-Instruct-2507",
                    temperature=temperature,
                )
            else:
                raise ValueError(f"Unknown arm: {arm}")
        res["item_id"] = iid
        res["timestamp"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        async with write_lock:
            with ckpt_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(res, ensure_ascii=False) + "\n")
        return res

    results = await asyncio.gather(*[_process(it) for it in items])
    return list(results)


def build_full_matrix_candidates(
    sl5_list: list[dict[str, Any]], rand_list: list[dict[str, Any]], top_k_per_vector: int = 8
) -> list[dict[str, Any]]:
    """Stage-1 deterministic retrieval over all 60x38=2,280 SL5xRAND pairs."""
    candidates: list[dict[str, Any]] = []
    for vec in rand_list:
        vec_words = set(re.findall(r"[a-z]{4,}", f"{vec['title']} {vec['description']}".lower()))
        vec_surfaces = set(vec["surfaces"])
        scored: list[tuple[float, dict[str, Any]]] = []
        for ctrl in sl5_list:
            ctrl_words = set(re.findall(r"[a-z]{4,}", f"{ctrl['title']} {ctrl['requirement_text']}".lower()))
            overlap = len(set(ctrl["streams"]) & vec_surfaces)
            jaccard = len(vec_words & ctrl_words) / max(1, len(vec_words | ctrl_words))
            score = overlap * 2.0 + jaccard * 10.0
            scored.append((score, ctrl))
        scored.sort(key=lambda x: x[0], reverse=True)
        for score, ctrl in scored[:top_k_per_vector]:
            candidates.append(
                {
                    "item_id": f"MAT-{ctrl['control_id']}__{vec['vector_id']}",
                    "control_id": ctrl["control_id"],
                    "vector_id": vec["vector_id"],
                    "retrieval_score": round(score, 4),
                }
            )
    return candidates


async def main_async(args: argparse.Namespace) -> dict[str, Any]:
    sl5_list = json.loads((DATA_DIR / "sl5_controls.json").read_text(encoding="utf-8"))
    rand_list = json.loads((DATA_DIR / "rand_vectors.json").read_text(encoding="utf-8"))
    gold = json.loads((DATA_DIR / "gold_benchmark_v1.json").read_text(encoding="utf-8"))
    sl5_by_id = {c["control_id"]: c for c in sl5_list}
    rand_by_id = {v["vector_id"]: v for v in rand_list}
    gold_by_id = {x["item_id"]: x for x in gold["items"]}
    notary = MechanicalNotary()

    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    summary: dict[str, Any] = {"mode": args.mode, "arms": {}}

    if args.mode == "pilot":
        pilot_items = select_pilot_slice(gold["items"])
        gap_vectors = {it["vector_id"] for it in pilot_items if it["slice"] == "uncovered_gap"}
        gap_sl5_candidates = [
            c
            for c in build_full_matrix_candidates(sl5_list, [v for v in rand_list if v["vector_id"] in gap_vectors], top_k_per_vector=5)
        ]
        for arm in arms:
            if arm == "A4":
                a4_items = [pilot_items[0], pilot_items[8], pilot_items[12], pilot_items[16]]
                ckpt = RESULTS_RAW_DIR / "pilot_A4_qwen3_seed0.jsonl"
                recs = await run_arm_over_items(
                    "A4", a4_items, sl5_by_id, rand_by_id, notary, ckpt, temperature=0.0
                )
                summary["arms"][arm] = await evaluate_arm_records(recs, gold_by_id, notary)
            else:
                ckpt = RESULTS_RAW_DIR / f"pilot_{arm}_seed0.jsonl"
                recs = await run_arm_over_items(
                    arm,
                    pilot_items,
                    sl5_by_id,
                    rand_by_id,
                    notary,
                    ckpt,
                    temperature=0.0,
                    run_quorum=(arm == "A3"),
                    run_precedent=(arm == "A3"),
                )
                gap_ckpt = RESULTS_RAW_DIR / f"pilot_{arm}_gap_top5.jsonl"
                gap_recs_list = await run_arm_over_items(
                    arm,
                    gap_sl5_candidates,
                    sl5_by_id,
                    rand_by_id,
                    notary,
                    gap_ckpt,
                    temperature=0.0,
                    run_quorum=False,
                    run_precedent=False,
                )
                vec_gap_map: dict[str, list[dict[str, Any]]] = {}
                for gr in gap_recs_list:
                    vid = gr["claim"]["vector_id"]
                    vec_gap_map.setdefault(vid, []).append(gr)
                summary["arms"][arm] = await evaluate_arm_records(
                    recs, gold_by_id, notary, vector_level_gap_recs=vec_gap_map
                )

    elif args.mode == "gold":
        items = gold["items"]
        for seed in range(args.seeds):
            for arm in arms:
                ckpt = RESULTS_RAW_DIR / f"gold_{arm}_seed{seed}.jsonl"
                recs = await run_arm_over_items(
                    arm,
                    items,
                    sl5_by_id,
                    rand_by_id,
                    notary,
                    ckpt,
                    temperature=args.temperature,
                    run_quorum=(arm == "A3"),
                    run_precedent=(arm == "A3"),
                )
                summary["arms"][f"{arm}_seed{seed}"] = await evaluate_arm_records(recs, gold_by_id, notary)

    elif args.mode == "full_matrix":
        # Strictly zero Anthropic calls in full_matrix!
        candidates = build_full_matrix_candidates(sl5_list, rand_list, top_k_per_vector=args.top_k)
        ckpt = RESULTS_RAW_DIR / "full_matrix_A3.jsonl"
        recs = await run_arm_over_items(
            "A3",
            candidates,
            sl5_by_id,
            rand_by_id,
            notary,
            ckpt,
            temperature=0.0,
            run_quorum=False,
            run_precedent=True,
        )
        summary["full_matrix_candidates"] = len(recs)
        summary["full_matrix_accepted"] = sum(1 for r in recs if r.get("notary_final_passed"))

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="SL5-RedTeam Async Benchmark Orchestrator")
    parser.add_argument("--mode", choices=["pilot", "gold", "full_matrix"], default="pilot")
    parser.add_argument("--arms", default="A0,A2,A3,A4", help="Comma-separated arms")
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--temperature", type=float, default=0.3)
    parser.add_argument("--top-k", type=int, default=8)
    args = parser.parse_args()
    out = asyncio.run(main_async(args))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
