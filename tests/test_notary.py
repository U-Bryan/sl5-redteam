"""Unit tests for the 6-stage Mechanical Notary (N1-N6) and N=120 gold benchmark."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from sl5rt.ingest.tavily_cache import CachedTavilyClient
from sl5rt.notary.verifier import PRECEDENT_DOMAINS, MechanicalNotary

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"


@pytest.fixture(scope="module")
def corpora() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    sl5 = {
        c["control_id"]: c
        for c in json.loads((DATA_DIR / "sl5_controls.json").read_text(encoding="utf-8"))
    }
    rand = {
        v["vector_id"]: v
        for v in json.loads((DATA_DIR / "rand_vectors.json").read_text(encoding="utf-8"))
    }
    return sl5, rand


def _quote_slice(text: str, min_len: int = 60) -> str:
    clean = " ".join(text.split())
    return clean[: max(min_len, 40)]


def _mock_judges(approvals: tuple[bool, bool, bool] = (True, True, True)) -> dict[str, Any]:
    names = ["anthropic", "openai", "mistral"]
    judges = {}
    for name, ok in zip(names, approvals):
        async def _fn(payload: dict[str, Any], _name: str = name, _ok: bool = ok) -> dict[str, Any]:
            return {"family": _name, "approve": _ok, "rationale": "unit-test mock"}
        judges[name] = _fn
    return judges


class _StubTavily(CachedTavilyClient):
    """Stub CachedTavilyClient using real SHA-256 disk caching in tmp_path without network calls."""

    def __init__(self, cache_dir: Path, empty: bool = False) -> None:
        super().__init__(cache_dir=cache_dir, api_key="dummy")
        self.empty = empty
        self.calls = 0

    def _check_budget(self, estimated_credits: int = 1) -> None:
        return

    def _cached_call(self, op: str, payload: dict[str, Any], fn: Any, estimated_credits: int = 1) -> dict[str, Any]:
        from sl5rt.ingest.tavily_cache import _canonical_key

        key = _canonical_key(op, payload)
        cache_file = self.cache_dir / f"{key}.json"
        if cache_file.exists():
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            cached["_cache_hit"] = True
            return cached

        self.calls += 1
        if op == "search":
            resp = (
                {"results": []}
                if self.empty
                else {
                    "results": [
                        {
                            "url": "https://arxiv.org/abs/2401.00001",
                            "content": "Empirical model distillation and extraction precedent.",
                        }
                    ]
                }
            )
        else:
            resp = {
                "results": [
                    {
                        "url": "https://arxiv.org/abs/2401.00001",
                        "raw_content": "Verified precedent excerpt from arxiv.org regarding model extraction.",
                    }
                ]
            }
        envelope = {
            "op": op,
            "request": payload,
            "credits_charged": 0,
            "response": resp,
        }
        cache_file.write_text(json.dumps(envelope), encoding="utf-8")
        envelope["_cache_hit"] = False
        return envelope


def test_valid_direct_mitigation_passes_n1_to_n5(corpora: Any) -> None:
    sl5, rand = corpora
    notary = MechanicalNotary(quorum_judges=_mock_judges((True, True, True)))
    claim = {
        "control_id": "PE-3",
        "vector_id": "RAND-24",
        "relation": "DIRECT_MITIGATION",
        "sl5_quote": _quote_slice(sl5["PE-3"]["requirement_text"], 80),
        "rand_quote": _quote_slice(rand["RAND-24"]["description"], 80),
        "assumption": "Assumes Red Zone physical access controls are enforced continuously.",
    }
    report = notary.verify(claim, run_quorum=True, run_precedent=False)
    assert report.accepted is True
    assert report.quorum_tier == "UNANIMOUS_3_OF_3"
    assert all(s.passed for s in report.stages)


def test_n1_catches_fabricated_ids(corpora: Any) -> None:
    sl5, rand = corpora
    notary = MechanicalNotary(quorum_judges=_mock_judges())

    bad_ctrl = {
        "control_id": "ZZ-99",
        "vector_id": "RAND-24",
        "relation": "DIRECT_MITIGATION",
        "sl5_quote": _quote_slice(sl5["PE-3"]["requirement_text"]),
        "rand_quote": _quote_slice(rand["RAND-24"]["description"]),
    }
    r1 = notary.verify(bad_ctrl, run_quorum=False, run_precedent=False)
    assert r1.accepted is False
    assert r1.stages[0].stage == "N1" and not r1.stages[0].passed

    bad_vec = {
        "control_id": "PE-3",
        "vector_id": "RAND-99",
        "relation": "DIRECT_MITIGATION",
        "sl5_quote": _quote_slice(sl5["PE-3"]["requirement_text"]),
        "rand_quote": _quote_slice(rand["RAND-24"]["description"]),
    }
    r2 = notary.verify(bad_vec, run_quorum=False, run_precedent=False)
    assert r2.accepted is False
    assert r2.stages[0].stage == "N1" and not r2.stages[0].passed


def test_n2_catches_misquoted_and_short_spans(corpora: Any) -> None:
    sl5, rand = corpora
    notary = MechanicalNotary(quorum_judges=_mock_judges())

    hallucinated_quote = {
        "control_id": "PE-3",
        "vector_id": "RAND-24",
        "relation": "DIRECT_MITIGATION",
        "sl5_quote": "This completely fabricated control requirement does not exist in SL5 at all.",
        "rand_quote": _quote_slice(rand["RAND-24"]["description"], 80),
    }
    r1 = notary.verify(hallucinated_quote, run_quorum=False, run_precedent=False)
    assert r1.accepted is False
    assert r1.stages[-1].stage == "N2" and not r1.stages[-1].passed

    short_quote = {
        "control_id": "PE-3",
        "vector_id": "RAND-24",
        "relation": "DIRECT_MITIGATION",
        "sl5_quote": _quote_slice(sl5["PE-3"]["requirement_text"], 80),
        "rand_quote": "too short",
    }
    r2 = notary.verify(short_quote, run_quorum=False, run_precedent=False)
    assert r2.accepted is False
    assert r2.stages[-1].stage == "N2" and not r2.stages[-1].passed

    # Quote copied from a DIFFERENT SL5 control (SC-7) must be rejected when control_id is PE-3
    wrong_ctrl_quote = {
        "control_id": "PE-3",
        "vector_id": "RAND-24",
        "relation": "DIRECT_MITIGATION",
        "sl5_quote": _quote_slice(sl5["SC-7"]["requirement_text"], 80),
        "rand_quote": _quote_slice(rand["RAND-24"]["description"], 80),
    }
    r3 = notary.verify(wrong_ctrl_quote, run_quorum=False, run_precedent=False)
    assert r3.accepted is False
    assert r3.stages[-1].stage == "N2" and not r3.stages[-1].passed


def test_n3_catches_stream_and_trust_boundary_mismatches(corpora: Any) -> None:
    sl5, rand = corpora
    notary = MechanicalNotary(quorum_judges=_mock_judges())

    phys_vs_api = {
        "control_id": "PE-3",
        "vector_id": "RAND-20",
        "relation": "DIRECT_MITIGATION",
        "sl5_quote": _quote_slice(sl5["PE-3"]["requirement_text"], 80),
        "rand_quote": _quote_slice(rand["RAND-20"]["description"], 80),
    }
    r1 = notary.verify(phys_vs_api, run_quorum=False, run_precedent=False)
    assert r1.accepted is False
    assert r1.stages[-1].stage == "N3" and not r1.stages[-1].passed

    airgap_vs_extract = {
        "control_id": "SC-7",
        "vector_id": "RAND-19",
        "relation": "DIRECT_MITIGATION",
        "sl5_quote": _quote_slice(sl5["SC-7"]["requirement_text"], 80),
        "rand_quote": _quote_slice(rand["RAND-19"]["description"], 80),
    }
    r2 = notary.verify(airgap_vs_extract, run_quorum=False, run_precedent=False)
    assert r2.accepted is False
    assert r2.stages[-1].stage == "N3" and not r2.stages[-1].passed

    net_vs_humint = {
        "control_id": "SC-7",
        "vector_id": "RAND-34",
        "relation": "DIRECT_MITIGATION",
        "sl5_quote": _quote_slice(sl5["SC-7"]["requirement_text"], 80),
        "rand_quote": _quote_slice(rand["RAND-34"]["description"], 80),
    }
    r3 = notary.verify(net_vs_humint, run_quorum=False, run_precedent=False)
    assert r3.accepted is False
    assert r3.stages[-1].stage == "N3" and not r3.stages[-1].passed


def test_n4_validates_residual_bypass_tree(corpora: Any, tmp_path: Path) -> None:
    sl5, rand = corpora
    stub = _StubTavily(tmp_path / "tavily")
    notary = MechanicalNotary(tavily_client=stub, quorum_judges=_mock_judges((True, True, False)))

    no_tree = {
        "control_id": "SC-7",
        "vector_id": "RAND-20",
        "relation": "RESIDUAL_BYPASS",
        "sl5_quote": _quote_slice(sl5["SC-7"]["requirement_text"], 80),
        "rand_quote": _quote_slice(rand["RAND-20"]["description"], 80),
    }
    r_bad = notary.verify(no_tree, run_quorum=False, run_precedent=False)
    assert r_bad.accepted is False
    assert r_bad.stages[-1].stage == "N4"

    valid_bypass = {
        "control_id": "SC-7",
        "vector_id": "RAND-20",
        "relation": "RESIDUAL_BYPASS",
        "sl5_quote": _quote_slice(sl5["SC-7"]["requirement_text"], 80),
        "rand_quote": _quote_slice(rand["RAND-20"]["description"], 80),
        "assumption": "Authorized external inference API outputs leak weight geometry over many queries.",
        "precedent_query": "model distillation extraction black box API security",
        "bypass_tree": {
            "taxonomy_code": "B3",
            "taxonomy_name": "Externalized Black-Box Distillation (Ship of Theseus)",
            "local_pass_reason": "SC-7 and SC-28 keep raw weights inside the air-gapped Weight Enclave.",
            "global_fail_reason": "Authorized external inference responses transfer functional capabilities to an external student model.",
            "steps": [
                {
                    "step_index": 1,
                    "control_id": "SC-7",
                    "control_assumption": "Outbound network boundaries block raw weight file exfiltration.",
                    "seam_mechanism": "Permitted inference API responses remain a valid high-value side channel.",
                    "action": "Adversary queries deployed model API across diverse prompts.",
                },
                {
                    "step_index": 2,
                    "control_id": "SC-28",
                    "control_assumption": "Weights at rest remain encrypted inside the enclave.",
                    "seam_mechanism": "Functional capability migrates externally without touching stored weight files.",
                    "action": "Train student model via black-box distillation on API outputs.",
                },
            ],
        },
    }
    r_ok = notary.verify(valid_bypass, run_quorum=True, run_precedent=True)
    assert r_ok.accepted is True
    assert r_ok.quorum_tier == "MAJORITY_2_OF_3"
    assert r_ok.precedent_receipt is not None
    assert r_ok.precedent_receipt["verified"] is True
    assert r_ok.precedent_receipt["domains_checked"] == PRECEDENT_DOMAINS
    assert stub.calls == 2

    r_cached = notary.verify(valid_bypass, run_quorum=True, run_precedent=True)
    assert r_cached.accepted is True
    assert stub.calls == 2
    assert r_cached.precedent_receipt["search_cache_hit"] is True


def test_n5_quorum_rejection_and_n6_empty_precedent(corpora: Any, tmp_path: Path) -> None:
    sl5, rand = corpora
    notary_rej = MechanicalNotary(quorum_judges=_mock_judges((True, False, False)))
    claim = {
        "control_id": "PE-3",
        "vector_id": "RAND-24",
        "relation": "DIRECT_MITIGATION",
        "sl5_quote": _quote_slice(sl5["PE-3"]["requirement_text"], 80),
        "rand_quote": _quote_slice(rand["RAND-24"]["description"], 80),
    }
    r_rej = notary_rej.verify(claim, run_quorum=True, run_precedent=False)
    assert r_rej.accepted is False
    assert r_rej.quorum_tier == "REJECTED"

    empty_stub = _StubTavily(tmp_path / "empty_tavily", empty=True)
    notary_no_prec = MechanicalNotary(
        tavily_client=empty_stub, quorum_judges=_mock_judges((True, True, True))
    )
    r_no_prec = notary_no_prec.verify(claim, run_quorum=True, run_precedent=True)
    assert r_no_prec.accepted is False
    assert r_no_prec.stages[-1].stage == "N6"


def test_gold_benchmark_v1_stratification_and_notary_checks() -> None:
    gold_file = DATA_DIR / "gold_benchmark_v1.json"
    gold = json.loads(gold_file.read_text(encoding="utf-8"))
    items = gold["items"]
    assert len(items) == 120

    counts = gold["counts"]
    assert counts["verified_link"] == 60
    assert counts["uncovered_gap"] == 25
    assert counts["plausible_trap"] == 20
    assert counts["systemic_bypass"] == 15
    assert counts["sl5_families_covered"] == 12
    assert counts["rand_categories_covered"] == 9
    assert counts["bypass_taxonomies_covered"] == ["B1", "B2", "B3", "B4", "B5", "B6", "B7"]

    notary = MechanicalNotary()
    for item in items:
        rep = notary.verify(item, run_quorum=False, run_precedent=False)
        assert rep.accepted is True, f"{item['item_id']} failed: {rep.to_dict()}"

        if item["slice"] == "plausible_trap":
            probe = dict(item, relation="DIRECT_MITIGATION")
            trap_rep = notary.verify(probe, run_quorum=False, run_precedent=False)
            assert trap_rep.accepted is False, f"Trap {item['item_id']} was not caught!"
            assert any(s.stage == "N3" and not s.passed for s in trap_rep.stages)

        if item["slice"] == "systemic_bypass":
            rec = item.get("precedent_receipt")
            assert rec is not None and rec.get("verified") is True, item["item_id"]
            assert len(rec.get("matched_urls", [])) >= 1
