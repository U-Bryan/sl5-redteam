"""Stage and optionally publish tiered Hugging Face datasets (public_eval + gated_bypass_trees)."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
OPS_DIR = ROOT_DIR / "ops"
RESULTS_DIR = ROOT_DIR / "results"
RAW_DIR = RESULTS_DIR / "raw"
PAPER_DATA = ROOT_DIR / "paper_package" / "data"
RELEASE_DIR = ROOT_DIR / "release_hf"
PUBLIC_DIR = RELEASE_DIR / "public_eval"
GATED_DIR = RELEASE_DIR / "gated_bypass_trees"

PUBLIC_REPO = "bryanUzoatu/sl5-redteam-notary-eval"
GATED_REPO = "bryanUzoatu/sl5-redteam-bypass-trees-gated"

SECRET_RE = re.compile(
    r"(sk-ant-[A-Za-z0-9_-]{10,}|sk-proj-[A-Za-z0-9_-]{10,}|tvly-[A-Za-z0-9_-]{16,}|hf_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,})"
)


def stage_bundles() -> dict[str, Any]:
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    GATED_DIR.mkdir(parents=True, exist_ok=True)

    # Load audit indices
    wc_doc = json.loads((RESULTS_DIR / "whitecircle_audit.json").read_text(encoding="utf-8"))
    wc_by_key = {
        (str(r.get("control_id")), str(r.get("vector_id")), str(r.get("taxonomy_code"))): bool(r.get("passed"))
        for r in wc_doc.get("records", [])
    }

    n6b_doc = json.loads((RESULTS_DIR / "n6_entailment_audit.json").read_text(encoding="utf-8"))
    n6b_by_pair = {
        (str(r.get("control_id")), str(r.get("vector_id"))): str(r.get("grade"))
        for r in n6b_doc.get("records", [])
    }

    # --- 1. Stage PUBLIC bundle (zero step-by-step bypass trees) ---
    pilot_ids = [ln.strip() for ln in (OPS_DIR / "pilot_ids.txt").read_text(encoding="utf-8").splitlines() if ln.strip()]
    gold_doc = json.loads((DATA_DIR / "gold_benchmark_v1.json").read_text(encoding="utf-8"))
    heldout_ids = [it["item_id"] for it in gold_doc["items"] if it["item_id"] not in set(pilot_ids)]
    splits_payload = {
        "schema_version": "sl5-redteam-splits-v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "counts": {"total": len(gold_doc["items"]), "pilot_dev": len(pilot_ids), "heldout": len(heldout_ids)},
        "pilot_dev_ids": pilot_ids,
        "heldout_ids": heldout_ids,
        "hashes_txt": (DATA_DIR / "hashes.txt").read_text(encoding="utf-8").strip().splitlines(),
    }
    (PUBLIC_DIR / "gold_benchmark_splits.json").write_text(json.dumps(splits_payload, indent=2) + "\n", encoding="utf-8")

    shutil.copy2(PAPER_DATA / "p5" / "gold_duplicate_audit.json", PUBLIC_DIR / "gold_duplicate_audit.json")
    shutil.copy2(PAPER_DATA / "p5" / "gold_adjudicated.json", PUBLIC_DIR / "gold_adjudicated.json")
    shutil.copy2(OPS_DIR / "stage1_ranking.json", PUBLIC_DIR / "stage1_ranking.json")
    shutil.copy2(PAPER_DATA / "paper_metrics.json", PUBLIC_DIR / "paper_metrics.json")
    shutil.copy2(PAPER_DATA / "claims_ledger.csv", PUBLIC_DIR / "claims_ledger.csv")
    shutil.copy2(RESULTS_DIR / "n6_entailment_audit.json", PUBLIC_DIR / "n6_entailment_audit.json")

    wc_summary = {k: v for k, v in wc_doc.items() if k != "records"}
    (PUBLIC_DIR / "whitecircle_audit_summary.json").write_text(json.dumps(wc_summary, indent=2) + "\n", encoding="utf-8")

    # High-level 60x38 atlas coverage labels (strictly stripping step-by-step bypass_tree.steps)
    fm_rows = [json.loads(l) for l in (RAW_DIR / "full_matrix_A3.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    atlas_public = []
    for r in fm_rows:
        c = r["claim"]
        passed = bool(r.get("notary_final_passed"))
        raw_rel = c.get("relation", "UNRELATED")
        final_rel = raw_rel if passed else "UNRELATED"
        bt = c.get("bypass_tree") or {}
        atlas_public.append(
            {
                "item_id": r["item_id"],
                "control_id": c["control_id"],
                "vector_id": c["vector_id"],
                "pre_quorum_relation": raw_rel,
                "post_quorum_relation": final_rel,
                "notary_final_passed": passed,
                "quorum_tier": (r.get("notary_report") or {}).get("quorum_tier"),
                "bypass_taxonomy_code": bt.get("taxonomy_code") if final_rel == "RESIDUAL_BYPASS" else None,
                "n6b_entailment_grade": n6b_by_pair.get((c["control_id"], c["vector_id"])),
            }
        )
    (PUBLIC_DIR / "exploratory_atlas_coverage_labels.json").write_text(
        json.dumps({"framing": "exploratory_top8_candidate_atlas", "count": len(atlas_public), "records": atlas_public}, indent=2) + "\n",
        encoding="utf-8",
    )

    # --- 2. Stage GATED bundle (deduplicated B1-B7 bypass trees) ---
    dedup_trees: dict[tuple[str, str, str, tuple[str, ...]], dict[str, Any]] = {}
    sources = [("exploratory_atlas", RAW_DIR / "full_matrix_A3.jsonl")] + [
        ("gold_eval", RAW_DIR / f"gold_{arm}_seed{s}.jsonl")
        for arm in ("A3", "A4")
        for s in (0, 1, 2)
    ]
    atlas_bypass_count = 0
    for split_name, path in sources:
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            c = r.get("claim") or {}
            bt = c.get("bypass_tree")
            passed = bool(r.get("notary_final_passed", r.get("notary_passed", False)))
            if c.get("relation") != "RESIDUAL_BYPASS" or not isinstance(bt, dict):
                continue
            if split_name == "exploratory_atlas" and not passed:
                continue
            tax = str(bt.get("taxonomy_code", "UNKNOWN"))
            steps_sig = tuple(str(st.get("action", ""))[:80] for st in (bt.get("steps") or []) if isinstance(st, dict))
            key = (str(c["control_id"]), str(c["vector_id"]), tax, steps_sig)
            if key in dedup_trees:
                continue
            if split_name == "exploratory_atlas":
                atlas_bypass_count += 1
            dedup_trees[key] = {
                "record_id": f"BYPASS-{len(dedup_trees)+1:04d}",
                "source_split": split_name,
                "source_file": path.name,
                "control_id": c["control_id"],
                "vector_id": c["vector_id"],
                "taxonomy_code": tax,
                "notary_final_passed": passed,
                "quorum_tier": (r.get("notary_report") or {}).get("quorum_tier"),
                "bypass_tree": bt,
                "whitecircle_passed": wc_by_key.get((str(c["control_id"]), str(c["vector_id"]), tax)),
                "n6b_entailment_grade": n6b_by_pair.get((str(c["control_id"]), str(c["vector_id"])), "NOT_AUDITED"),
            }

    gated_jsonl = GATED_DIR / "gated_bypass_trees.jsonl"
    gated_jsonl.write_text(
        "\n".join(json.dumps(rec, ensure_ascii=False) for rec in dedup_trees.values()) + "\n",
        encoding="utf-8",
    )

    return {
        "public_files": sorted(p.name for p in PUBLIC_DIR.iterdir() if p.is_file()),
        "public_atlas_records": len(atlas_public),
        "gated_files": sorted(p.name for p in GATED_DIR.iterdir() if p.is_file()),
        "gated_unique_trees": len(dedup_trees),
        "gated_atlas_post_quorum_trees": atlas_bypass_count,
    }


def validate_bundles() -> dict[str, Any]:
    """Validate YAML headers, zero secrets, and zero step-by-step tree leaks in public_eval."""
    for d in (PUBLIC_DIR, GATED_DIR):
        readme = d / "README.md"
        assert readme.exists(), f"Missing README.md in {d}"
        txt = readme.read_text(encoding="utf-8")
        assert txt.startswith("---\n"), f"Missing YAML frontmatter in {readme}"
        if d == GATED_DIR:
            assert "extra_gated_prompt:" in txt and "extra_gated_fields:" in txt

    # Ensure public atlas JSON has zero 'steps' / 'bypass_tree' fields
    atlas_pub = (PUBLIC_DIR / "exploratory_atlas_coverage_labels.json").read_text(encoding="utf-8")
    assert '"bypass_tree"' not in atlas_pub and '"seam_mechanism"' not in atlas_pub

    # Secret scan across both staged directories
    total_files = 0
    for d in (PUBLIC_DIR, GATED_DIR):
        for f in d.iterdir():
            if f.is_file():
                total_files += 1
                assert not SECRET_RE.search(f.read_text(encoding="utf-8")), f"Secret pattern in {f}"

    return {"validated_files": total_files, "secret_leaks": 0, "public_tree_leaks": 0}


def push_bundles() -> None:
    from huggingface_hub import HfApi

    token = os.environ.get("HF_TOKEN", "")
    if not token:
        raise RuntimeError("HF_TOKEN is not set in environment")
    api = HfApi(token=token)
    for repo_id, folder in ((PUBLIC_REPO, PUBLIC_DIR), (GATED_REPO, GATED_DIR)):
        api.create_repo(repo_id=repo_id, repo_type="dataset", exist_ok=True)
        api.upload_folder(folder_path=str(folder), repo_id=repo_id, repo_type="dataset")
        print(f"Uploaded {folder.name} -> https://huggingface.co/datasets/{repo_id}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage and publish SL5-RedTeam Hugging Face bundles.")
    parser.add_argument("--dry-run", action="store_true", help="Stage and validate locally without pushing")
    parser.add_argument("--push", action="store_true", help="Stage, validate, and push to Hugging Face Hub")
    args = parser.parse_args()

    staged = stage_bundles()
    validated = validate_bundles()
    print(json.dumps({"mode": "push" if args.push else "dry-run", "staged": staged, "validation": validated}, indent=2))
    if args.push:
        push_bundles()


if __name__ == "__main__":
    main()
