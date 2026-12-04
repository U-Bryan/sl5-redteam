"""Export consolidated paper_package/data/paper_metrics.json and claims_ledger.csv."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
RESULTS_DIR = ROOT_DIR / "results"
RAW_DIR = RESULTS_DIR / "raw"
OPS_DIR = ROOT_DIR / "ops"
PAPER_DATA_DIR = ROOT_DIR / "paper_package" / "data"


def compute_full_matrix_atlas() -> dict[str, Any]:
    sl5_by_id = {c["control_id"]: c for c in json.loads((DATA_DIR / "sl5_controls.json").read_text())}
    rand_by_id = {v["vector_id"]: v for v in json.loads((DATA_DIR / "rand_vectors.json").read_text())}
    fm_path = RAW_DIR / "full_matrix_A3.jsonl"
    rows = [json.loads(l) for l in fm_path.read_text(encoding="utf-8").splitlines() if l.strip()]

    pre_quorum_rels = Counter()
    post_quorum_rels = Counter()
    bypass_by_tax = Counter()
    by_family: dict[str, Counter] = defaultdict(Counter)
    by_category: dict[str, Counter] = defaultdict(Counter)
    family_by_cat: dict[str, dict[str, Counter]] = defaultdict(lambda: defaultdict(Counter))
    notary_accepted = 0

    for r in rows:
        c = r["claim"]
        raw_rel = c.get("relation", "UNRELATED")
        pre_quorum_rels[raw_rel] += 1
        passed = bool(r.get("notary_final_passed"))
        if passed:
            notary_accepted += 1
        final_rel = raw_rel if passed else "UNRELATED"
        post_quorum_rels[final_rel] += 1

        fam = sl5_by_id[c["control_id"]]["family"]
        cat = rand_by_id[c["vector_id"]]["category"]
        by_family[fam][final_rel] += 1
        by_category[cat][final_rel] += 1
        family_by_cat[fam][cat][final_rel] += 1
        if final_rel == "RESIDUAL_BYPASS":
            bt = c.get("bypass_tree") or {}
            bypass_by_tax[bt.get("taxonomy_code", "UNKNOWN")] += 1

    return {
        "framing": "exploratory_top8_candidate_atlas",
        "total_cartesian_pairs": 60 * 38,
        "candidates_evaluated": len(rows),
        "notary_accepted": notary_accepted,
        "pre_quorum_relations": dict(pre_quorum_rels),
        "post_quorum_relations": dict(post_quorum_rels),
        "bypass_taxonomy_counts": dict(sorted(bypass_by_tax.items())),
        "by_sl5_family": {k: dict(v) for k, v in sorted(by_family.items())},
        "by_rand_category": {k: dict(v) for k, v in sorted(by_category.items())},
        "family_x_category": {
            fam: {cat: dict(cnt) for cat, cnt in sorted(cats.items())}
            for fam, cats in sorted(family_by_cat.items())
        },
    }


def main() -> None:
    PAPER_DATA_DIR.mkdir(parents=True, exist_ok=True)
    p5_val = json.loads((PAPER_DATA_DIR / "p5" / "p5_validity.json").read_text(encoding="utf-8"))
    p5_adj = json.loads((PAPER_DATA_DIR / "p5_adjudicated" / "p5_validity.json").read_text(encoding="utf-8"))
    s1_recall = json.loads((PAPER_DATA_DIR / "p5" / "stage1_recall.json").read_text(encoding="utf-8"))
    dup_audit = json.loads((PAPER_DATA_DIR / "p5" / "gold_duplicate_audit.json").read_text(encoding="utf-8"))
    blind_score = json.loads((PAPER_DATA_DIR / "p5" / "blind_audit_score.json").read_text(encoding="utf-8"))
    adj_gold_meta = json.loads((PAPER_DATA_DIR / "p5" / "gold_adjudicated.json").read_text(encoding="utf-8")).get("adjudication_meta", {})
    n6b = json.loads((RESULTS_DIR / "n6_entailment_audit.json").read_text(encoding="utf-8"))
    wc = json.loads((RESULTS_DIR / "whitecircle_audit.json").read_text(encoding="utf-8"))
    budget = json.loads((OPS_DIR / "budget.json").read_text(encoding="utf-8"))
    atlas = compute_full_matrix_atlas()

    held = p5_val["splits"]["heldout"]
    held_adj = p5_adj["splits"]["heldout"]

    blind_score["intra_rater_duplicate_pairs_in_sheet"] = adj_gold_meta.get("intra_rater_duplicate_pairs_in_sheet", 4)
    blind_score["intra_rater_duplicate_consistent"] = adj_gold_meta.get("intra_rater_duplicate_consistent", 4)

    llm_total_usd = round(
        sum(
            float(budget["platforms"][k]["used"])
            for k in ("openai", "mistral", "anthropic", "nebius")
            if k in budget["platforms"]
        ),
        4,
    )

    paper_metrics = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "heldout_n": held["n_items"],
        "pilot_dev_n": p5_val["splits"]["pilot_dev"]["n_items"],
        "completeness": p5_val["splits"]["all"]["completeness"],
        "heldout_point": held["point"],
        "heldout_ci95": held["ci"],
        "heldout_vector_uvr": held.get("vector", {}),
        "hypothesis_tests": held["tests"],
        "adjudicated_sensitivity": {
            "heldout_point": held_adj["point"],
            "heldout_ci95": held_adj["ci"],
            "heldout_vector_uvr": held_adj.get("vector", {}),
            "hypothesis_tests": held_adj["tests"],
        },
        "blind_human_audit": blind_score,
        "gold_duplicate_audit": {k: v for k, v in dup_audit.items() if k != "duplicates"},
        "notary_as_certifier": held["selective"],
        "notary_audit": held["notary_audit"],
        "quorum_audit": held["quorum_audit"],
        "n6_audit": held["n6_audit"],
        "stage1_recall": s1_recall,
        "n6b_entailment": {k: v for k, v in n6b.items() if k != "records"},
        "whitecircle_audit": {k: v for k, v in wc.items() if k != "records"},
        "exploratory_full_matrix_atlas": atlas,
        "budget": budget["platforms"],
        "total_llm_spend_usd": llm_total_usd,
    }
    out_json = PAPER_DATA_DIR / "paper_metrics.json"
    out_json.write_text(json.dumps(paper_metrics, indent=2) + "\n", encoding="utf-8")

    # Build comprehensive claims_ledger.csv
    rows: list[list[str]] = []
    for cfg, m in held["point"].items():
        short_cfg = cfg.split("|")[0]
        for k in ("acc", "macro_f1", "link_f1", "anyrel_f1", "bypass_p", "bdr", "bypass_f1", "ptr", "gap_acc", "imr", "fleiss_kappa", "flip_link_to_bypass", "drop_link_to_unrelated"):
            val = m.get(k)
            rows.append([
                f"HELDOUT_{short_cfg}_{k.upper()}",
                f"{val:.4f}" if isinstance(val, (int, float)) else str(val),
                f"heldout_point.{cfg}.{k}",
                "paper_metrics.json",
            ])

    for cfg, m in held_adj["point"].items():
        short_cfg = cfg.split("|")[0]
        for k in ("acc", "link_f1", "ptr", "bdr", "imr"):
            val = m.get(k)
            rows.append([
                f"ADJ_HELDOUT_{short_cfg}_{k.upper()}",
                f"{val:.4f}" if isinstance(val, (int, float)) else str(val),
                f"adjudicated_sensitivity.heldout_point.{cfg}.{k}",
                "paper_metrics.json",
            ])

    for cfg, m in (held.get("vector", {}).get("point") or {}).items():
        short_cfg = cfg.split("|")[0]
        rows.append([f"HELDOUT_{short_cfg}_UVR_F1", f"{m['uvr_f1']:.4f}", f"heldout_vector_uvr.point.{cfg}.uvr_f1", "paper_metrics.json"])

    for t in held["tests"]:
        per = t.get("per_ctrl") or []
        d_str = str(per[0]["d"]) if per else ""
        p_floor = str(t.get("p_floor", ""))
        p_iut = str(t.get("p_iut", ""))
        p_holm = str(t.get("p_holm", ""))
        rows.append([
            f"TEST_{t['hyp']}_{t['metric']}_{t['treat']}_vs_{t['ctrl']}",
            f"{t['verdict']} (d={d_str}, p_floor={p_floor}, p_iut={p_iut}, p_holm={p_holm})",
            f"hypothesis_tests.{t['hyp']}.{t['metric']}",
            "paper_metrics.json",
        ])

    for k_val, rec_info in s1_recall.get("recall_at_k", {}).items():
        rows.append([f"STAGE1_RECALL_AT_{k_val}", f"{rec_info['recall']:.4f}", f"stage1_recall.recall_at_k.{k_val}.recall", "paper_metrics.json"])

    for rel, cnt in atlas["post_quorum_relations"].items():
        rows.append([f"ATLAS_POST_QUORUM_{rel}", str(cnt), f"exploratory_full_matrix_atlas.post_quorum_relations.{rel}", "paper_metrics.json"])
    for bcode, cnt in atlas["bypass_taxonomy_counts"].items():
        rows.append([f"ATLAS_BYPASS_{bcode}", str(cnt), f"exploratory_full_matrix_atlas.bypass_taxonomy_counts.{bcode}", "paper_metrics.json"])

    rows.append(["BLIND_AUDIT_KAPPA_4CLASS", f"{blind_score['kappa_4class']:.4f}", "blind_human_audit.kappa_4class", "paper_metrics.json"])
    rows.append(["BLIND_AUDIT_AGREE_4CLASS", f"{blind_score['agreement_4class']:.4f}", "blind_human_audit.agreement_4class", "paper_metrics.json"])
    rows.append(["BLIND_AUDIT_KAPPA_BINARY", f"{blind_score['kappa_relation_vs_unrelated']:.4f}", "blind_human_audit.kappa_relation_vs_unrelated", "paper_metrics.json"])
    rows.append(["BLIND_AUDIT_AGREE_BINARY", f"{blind_score['agreement_relation']:.4f}", "blind_human_audit.agreement_relation", "paper_metrics.json"])
    rows.append(["GOLD_DUPLICATE_PAIR_GROUPS", str(dup_audit["duplicate_pair_groups"]), "gold_duplicate_audit.duplicate_pair_groups", "paper_metrics.json"])
    rows.append(["GOLD_UNIQUE_PAIRS", str(dup_audit["unique_pairs"]), "gold_duplicate_audit.unique_pairs", "paper_metrics.json"])
    rows.append(["N6B_DIRECT_PRECEDENT_RATE", str(n6b["direct_precedent_rate"]), "n6b_entailment.direct_precedent_rate", "paper_metrics.json"])
    rows.append(["WC_PASS_RATE", str(wc["pass_rate"]), "whitecircle_audit.pass_rate", "paper_metrics.json"])
    rows.append(["WC_AUDITED_COUNT", str(wc["unique_bypass_trees_audited"]), "whitecircle_audit.unique_bypass_trees_audited", "paper_metrics.json"])
    rows.append(["TOTAL_LLM_SPEND_USD", f"{llm_total_usd:.4f}", "total_llm_spend_usd", "paper_metrics.json"])

    with (PAPER_DATA_DIR / "claims_ledger.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["claim_id", "value", "json_path", "source_file"])
        w.writerows(rows)

    print(json.dumps({"claims_count": len(rows), "total_llm_spend_usd": llm_total_usd}, indent=2))


if __name__ == "__main__":
    main()
