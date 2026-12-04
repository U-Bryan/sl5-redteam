"""Programmatically verify every headline number, figure link, and secret hygiene in PAPER.md."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
PAPER_MD = ROOT_DIR / "paper_package" / "PAPER.md"
METRICS_JSON = ROOT_DIR / "paper_package" / "data" / "paper_metrics.json"
FIG_DIR = ROOT_DIR / "paper_package" / "figures"

SECRET_RE = re.compile(
    r"(sk-ant-[A-Za-z0-9_-]{10,}|sk-proj-[A-Za-z0-9_-]{10,}|tvly-[A-Za-z0-9_-]{16,}|hf_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,})"
)


def main() -> None:
    text = PAPER_MD.read_text(encoding="utf-8")
    m = json.loads(METRICS_JSON.read_text(encoding="utf-8"))

    # 1. Zero secret leakage
    assert not SECRET_RE.search(text), "Secret pattern found in PAPER.md!"

    # 2. All 4 figures referenced and present
    for fname in (
        "fig1_notary_architecture.png",
        "fig2_heldout_arms.png",
        "fig3_notary_funnel_and_audits.png",
        "fig4_exploratory_atlas.png",
    ):
        assert fname in text, f"Missing figure reference in PAPER.md: {fname}"
        fpath = FIG_DIR / fname
        assert fpath.exists() and fpath.stat().st_size > 10_000, f"Missing figure file: {fpath}"

    # 3. Verify exact headline numbers against paper_metrics.json
    pt = m["heldout_point"]
    adj = m["adjudicated_sensitivity"]["heldout_point"]
    uvr = m["heldout_vector_uvr"]["point"]
    atlas = m["exploratory_full_matrix_atlas"]
    n6b = m["n6b_entailment"]
    wc = m["whitecircle_audit"]
    ba = m["blind_human_audit"]

    expected_tokens = [
        f"{pt['A0|gpt-4.1']['acc']:.3f}",
        f"{pt['A0|gpt-4.1']['link_f1']:.3f}",
        f"{pt['A0|gpt-4.1']['imr']:.3f}",
        f"{pt['A3|gpt-4.1+mistral-large-latest+Notary']['acc']:.3f}",
        f"{pt['A3|gpt-4.1+mistral-large-latest+Notary']['imr']:.3f}",
        f"{pt['A3|gpt-4.1+mistral-large-latest+Notary']['ptr']:.3f}",
        f"{pt['A3|gpt-4.1+mistral-large-latest+Notary']['bdr']:.3f}",
        f"{pt['A2+mechN1-4|gpt-4.1+mistral-large-latest']['acc']:.3f}",
        f"{pt['A2+mechN1-4|gpt-4.1+mistral-large-latest']['ptr']:.3f}",
        f"{pt['A4n|Qwen/Qwen3-30B-A3B-Instruct-2507']['acc']:.3f}",
        f"{pt['A4n|Qwen/Qwen3-30B-A3B-Instruct-2507']['fleiss_kappa']:.3f}",
        f"{pt['A4u|Qwen/Qwen3-30B-A3B-Instruct-2507']['ptr']:.3f}",
        f"{adj['A0|gpt-4.1']['acc']:.3f}",
        f"{adj['A3|gpt-4.1+mistral-large-latest+Notary']['acc']:.3f}",
        f"{uvr['A3|gpt-4.1+mistral-large-latest+Notary']['uvr_f1']:.3f}",
        f"{ba['kappa_4class']:.3f}",
        f"{ba['kappa_relation_vs_unrelated']:.3f}",
        f"{m['stage1_recall']['recall_at_k']['8']['recall']:.4f}",
        f"{n6b['direct_precedent_rate']*100:.2f}%",
        str(n6b["grade_counts"]["TANGENTIAL_DOMAIN_HIT"]),
        str(n6b["grade_counts"]["SOURCE_SELF_CITATION"]),
        str(wc["passed_count"]),
        str(atlas["post_quorum_relations"]["DIRECT_MITIGATION"]),
        str(atlas["post_quorum_relations"]["PARTIAL_MITIGATION"]),
        str(atlas["post_quorum_relations"]["RESIDUAL_BYPASS"]),
        str(atlas["post_quorum_relations"]["UNRELATED"]),
        str(atlas["bypass_taxonomy_counts"]["B7"]),
        str(atlas["bypass_taxonomy_counts"]["B2"]),
        str(atlas["bypass_taxonomy_counts"]["B6"]),
        f"${m['total_llm_spend_usd']:.2f}",
    ]
    missing = [tok for tok in expected_tokens if tok not in text]
    assert not missing, f"Missing expected verified numbers in PAPER.md: {missing}"

    words = len(text.split())
    sections = len(re.findall(r"^##\s+\d+\.", text, re.M))
    print(
        json.dumps(
            {
                "status": "VERIFIED_OK",
                "checked_tokens": len(expected_tokens),
                "figures_verified": 4,
                "word_count": words,
                "numbered_sections": sections,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
