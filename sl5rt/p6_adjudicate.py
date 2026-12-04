"""Offline duplicate-pair audit, blind audit scoring, and adjudicated gold set builder."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
AUDIT_DIR = ROOT_DIR / "audit"
P5_DIR = ROOT_DIR / "paper_package" / "data" / "p5"

SHORT_TO_LABEL = {
    "D": "DIRECT_MITIGATION",
    "P": "PARTIAL_MITIGATION",
    "U": "UNRELATED",
    "B": "RESIDUAL_BYPASS",
}


def run_duplicate_and_adjudication() -> dict[str, Any]:
    P5_DIR.mkdir(parents=True, exist_ok=True)
    gold_doc = json.loads((DATA_DIR / "gold_benchmark_v1.json").read_text(encoding="utf-8"))
    items = gold_doc["items"]

    # 1. Duplicate (control_id, vector_id) pair scan across strata
    by_pair: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for it in items:
        by_pair[(str(it.get("control_id")), str(it.get("vector_id")))].append(
            {
                "item_id": it["item_id"],
                "slice": it["slice"],
                "relation": it["relation"],
            }
        )
    duplicates = [
        {"control_id": k[0], "vector_id": k[1], "occurrences": v}
        for k, v in sorted(by_pair.items())
        if len(v) > 1
    ]
    dup_audit = {
        "total_items": len(items),
        "unique_pairs": len(by_pair),
        "duplicate_pair_groups": len(duplicates),
        "extra_duplicate_rows": len(items) - len(by_pair),
        "cross_stratum_collision_groups": sum(
            1 for d in duplicates if len({o["relation"] for o in d["occurrences"]}) > 1
        ),
        "duplicates": duplicates,
    }
    (P5_DIR / "gold_duplicate_audit.json").write_text(
        json.dumps(dup_audit, indent=2) + "\n", encoding="utf-8"
    )

    # 2. Extract human-audited labels from blind_sheet.csv + blind_key.csv
    key_by_row: dict[str, dict[str, str]] = {}
    with (AUDIT_DIR / "blind_key.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            key_by_row[row["row_id"]] = row

    human_by_item: dict[str, str] = {}
    human_by_pair: dict[tuple[str, str], list[str]] = defaultdict(list)
    with (AUDIT_DIR / "blind_sheet.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            lab_col = next((c for c in row if c and c.startswith("your_label")), None)
            raw_lab = (row.get(lab_col) or "").strip().upper() if lab_col else ""
            if raw_lab not in SHORT_TO_LABEL:
                continue
            krow = key_by_row.get(row["row_id"])
            if not krow:
                continue
            iid = krow["item_id"]
            human_by_item[iid] = SHORT_TO_LABEL[raw_lab]
            human_by_pair[(row["control_id"], row["vector_id"])].append(raw_lab)

    # Intra-rater consistency on duplicate (control_id, vector_id) pairs appearing in the 40-item sheet
    dup_in_sheet = [labs for labs in human_by_pair.values() if len(labs) > 1]
    intra_consistent = sum(1 for labs in dup_in_sheet if len(set(labs)) == 1)

    # 3. Construct gold_adjudicated.json
    # Apply human labels directly to the 40 audited items; also check exact disagreements count
    adj_items = []
    changed_count = 0
    for it in items:
        new_it = dict(it)
        iid = it["item_id"]
        if iid in human_by_item:
            new_rel = human_by_item[iid]
            if new_rel != it["relation"]:
                changed_count += 1
            new_it["original_relation"] = it["relation"]
            new_it["relation"] = new_rel
            # Explicit gold_accept for adjudicated items so p5_validity uses exact adjudicated label
            new_it["gold_accept"] = [new_rel]
            new_it["adjudicated_by_human"] = True
        else:
            new_it["adjudicated_by_human"] = False
        adj_items.append(new_it)

    adj_doc = dict(gold_doc)
    adj_doc["schema_version"] = "sl5-redteam-gold-v1-adjudicated"
    adj_doc["adjudication_meta"] = {
        "n_human_audited": len(human_by_item),
        "n_relations_updated": changed_count,
        "intra_rater_duplicate_pairs_in_sheet": len(dup_in_sheet),
        "intra_rater_duplicate_consistent": intra_consistent,
    }
    adj_doc["items"] = adj_items
    (P5_DIR / "gold_adjudicated.json").write_text(
        json.dumps(adj_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    return {
        "duplicate_pair_groups": dup_audit["duplicate_pair_groups"],
        "unique_pairs": dup_audit["unique_pairs"],
        "n_human_audited": len(human_by_item),
        "n_relations_updated": changed_count,
        "intra_rater_dup_consistent": f"{intra_consistent}/{len(dup_in_sheet)}",
    }


if __name__ == "__main__":
    print(json.dumps(run_duplicate_and_adjudication(), indent=2))
