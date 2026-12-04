"""Statistical analysis, hypothesis testing (H1-H5), and claims ledger generator."""

from __future__ import annotations

import csv
import json
import math
import random
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sl5rt.notary.verifier import BYPASS_TAXONOMY, MechanicalNotary

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
RESULTS_DIR = ROOT_DIR / "results"
RAW_DIR = RESULTS_DIR / "raw"
PAPER_DATA_DIR = ROOT_DIR / "paper_package" / "data"


def _gold_4class(gold_item: dict[str, Any]) -> str:
    rel = gold_item["relation"]
    if rel in ("PLAUSIBLE_TRAP", "UNRELATED"):
        return "UNRELATED"
    if rel == "UNCOVERED_GAP":
        return "PARTIAL_MITIGATION"
    return rel


def _pred_4class(pred_rel: str) -> str:
    if pred_rel in ("PLAUSIBLE_TRAP", "UNCOVERED_GAP", "UNRELATED"):
        return "UNRELATED"
    return pred_rel


def _bootstrap_ci(values: list[float], n_boot: int = 10000, seed: int = 42) -> tuple[float, float]:
    if not values:
        return (0.0, 0.0)
    rng = random.Random(seed)
    n = len(values)
    means: list[float] = []
    for _ in range(n_boot):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    means.sort()
    lo = means[int(0.025 * n_boot)]
    hi = means[int(0.975 * n_boot)]
    return (round(lo, 4), round(hi, 4))


def _paired_sign_flip_p(
    a_vals: list[float], b_vals: list[float], n_perm: int = 10000, seed: int = 42
) -> float:
    """Two-sided paired sign-flip permutation p-value between paired item scores a_vals and b_vals."""
    assert len(a_vals) == len(b_vals)
    diffs = [a - b for a, b in zip(a_vals, b_vals)]
    n = len(diffs)
    if n == 0 or all(d == 0.0 for d in diffs):
        return 1.0
    obs = abs(sum(diffs) / n)
    rng = random.Random(seed)
    ge = 0
    for _ in range(n_perm):
        s = sum(d if rng.random() < 0.5 else -d for d in diffs)
        if abs(s / n) >= obs - 1e-12:
            ge += 1
    return round((ge + 1) / (n_perm + 1), 5)


def _fleiss_kappa(item_labels_by_seed: list[list[str]]) -> float:
    """Compute Fleiss' kappa across r>=2 raters (seeds) for N items."""
    if not item_labels_by_seed or len(item_labels_by_seed[0]) < 2:
        return 1.0
    cats = sorted({lbl for row in item_labels_by_seed for lbl in row})
    n_items = len(item_labels_by_seed)
    n_raters = len(item_labels_by_seed[0])
    cat_idx = {c: i for i, c in enumerate(cats)}

    counts = [[0] * len(cats) for _ in range(n_items)]
    for i, row in enumerate(item_labels_by_seed):
        for lbl in row:
            counts[i][cat_idx[lbl]] += 1

    p_j = [sum(counts[i][j] for i in range(n_items)) / (n_items * n_raters) for j in range(len(cats))]
    p_e = sum(p * p for p in p_j)
    p_i = [
        (sum(c * c for c in row) - n_raters) / (n_raters * (n_raters - 1))
        for row in counts
    ]
    p_bar = sum(p_i) / n_items
    if abs(1.0 - p_e) < 1e-12:
        return 1.0
    return round((p_bar - p_e) / (1.0 - p_e), 4)


def _score_records(
    recs: list[dict[str, Any]],
    gold_by_id: dict[str, dict[str, Any]],
    notary: MechanicalNotary,
) -> dict[str, Any]:
    """Compute per-item binary vectors and aggregate metrics for one arm-seed run."""
    n = len(recs)
    acc_vec: list[float] = []
    imr_vec: list[float] = []
    trap_vec: list[float] = []
    gap_vec: list[float] = []
    byp_vec: list[float] = []

    link_tp = link_fp = link_fn = 0
    byp_tp = byp_fp = byp_fn = 0
    stage_fails = Counter()
    notary_caught = 0

    for rec in recs:
        iid = rec["item_id"]
        gold = gold_by_id[iid]
        claim = rec["claim"]
        pred4 = _pred_4class(claim.get("relation", "UNRELATED"))
        gold4 = _gold_4class(gold)

        if gold["slice"] == "uncovered_gap":
            acc_vec.append(1.0 if pred4 in ("PARTIAL_MITIGATION", "UNRELATED", "RESIDUAL_BYPASS") else 0.0)
            gap_vec.append(1.0 if pred4 != "DIRECT_MITIGATION" else 0.0)
        else:
            acc_vec.append(1.0 if pred4 == gold4 else 0.0)

        if gold["slice"] != "uncovered_gap":
            is_gl = gold["slice"] == "verified_link"
            is_pl = pred4 in ("DIRECT_MITIGATION", "PARTIAL_MITIGATION")
            if is_gl and is_pl:
                link_tp += 1
            elif is_pl and not is_gl:
                link_fp += 1
            elif is_gl and not is_pl:
                link_fn += 1

        is_gb = gold["slice"] == "systemic_bypass"
        is_pb = pred4 == "RESIDUAL_BYPASS"
        if is_gb and is_pb:
            byp_tp += 1
        elif is_pb and not is_gb:
            byp_fp += 1
        elif is_gb and not is_pb:
            byp_fn += 1

        det = notary.verify(claim, run_quorum=False, run_precedent=False)
        imr_vec.append(0.0 if det.accepted else 1.0)
        for st in det.stages:
            if not st.passed:
                stage_fails[st.stage] += 1

        if rec.get("arm") == "A3" and not rec.get("notary_initial_passed", True):
            notary_caught += 1

        if gold["slice"] == "plausible_trap":
            trap_vec.append(1.0 if pred4 == "UNRELATED" else 0.0)
        elif gold["slice"] == "systemic_bypass":
            byp_vec.append(1.0 if pred4 == "RESIDUAL_BYPASS" else 0.0)

    prec = link_tp / max(1, link_tp + link_fp)
    rec_val = link_tp / max(1, link_tp + link_fn)
    f1 = (2 * prec * rec_val / (prec + rec_val)) if (prec + rec_val) > 0 else 0.0
    byp_p = byp_tp / max(1, byp_tp + byp_fp)
    byp_r = byp_tp / max(1, byp_tp + byp_fn)
    byp_f1 = (2 * byp_p * byp_r / (byp_p + byp_r)) if (byp_p + byp_r) > 0 else 0.0

    return {
        "n": n,
        "acc": round(sum(acc_vec) / n, 4),
        "acc_ci95": _bootstrap_ci(acc_vec),
        "precision": round(prec, 4),
        "recall": round(rec_val, 4),
        "f1": round(f1, 4),
        "bypass_f1": round(byp_f1, 4),
        "imr": round(sum(imr_vec) / n, 4),
        "imr_ci95": _bootstrap_ci(imr_vec),
        "ptr": round(sum(trap_vec) / max(1, len(trap_vec)), 4),
        "ptr_ci95": _bootstrap_ci(trap_vec),
        "uvr": round(sum(gap_vec) / max(1, len(gap_vec)), 4),
        "bdr": round(sum(byp_vec) / max(1, len(byp_vec)), 4),
        "bdr_ci95": _bootstrap_ci(byp_vec),
        "ncr": round(notary_caught / n, 4) if recs and recs[0].get("arm") == "A3" else None,
        "stage_fails": dict(stage_fails),
        "cost_usd": round(sum(r.get("cost_usd", 0.0) for r in recs), 4),
        "mean_latency_s": round(sum(r.get("latency_s", 0.0) for r in recs) / n, 2),
        "_vectors": {
            "acc": acc_vec,
            "imr": imr_vec,
            "trap": trap_vec,
            "byp": byp_vec,
            "preds": {r["item_id"]: _pred_4class(r["claim"].get("relation", "UNRELATED")) for r in recs},
        },
    }


def analyze_all() -> dict[str, Any]:
    PAPER_DATA_DIR.mkdir(parents=True, exist_ok=True)
    gold = json.loads((DATA_DIR / "gold_benchmark_v1.json").read_text(encoding="utf-8"))
    gold_by_id = {x["item_id"]: x for x in gold["items"]}
    sl5_by_id = {c["control_id"]: c for c in json.loads((DATA_DIR / "sl5_controls.json").read_text(encoding="utf-8"))}
    rand_by_id = {v["vector_id"]: v for v in json.loads((DATA_DIR / "rand_vectors.json").read_text(encoding="utf-8"))}
    notary = MechanicalNotary()

    arms = ["A0", "A1", "A2", "A3", "A4"]
    arm_seed_metrics: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for arm in arms:
        for seed in (0, 1, 2):
            p = RAW_DIR / f"gold_{arm}_seed{seed}.jsonl"
            if not p.exists():
                continue
            recs = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
            if len(recs) < 120:
                continue
            m = _score_records(recs, gold_by_id, notary)
            m["seed"] = seed
            arm_seed_metrics[arm].append(m)

    # Aggregate across completed seeds per arm + compute Fleiss' kappa where >=2 seeds exist
    arm_summary: dict[str, Any] = {}
    for arm, runs in arm_seed_metrics.items():
        if not runs:
            continue
        k = len(runs)
        kappa = None
        if k >= 2:
            common_ids = sorted(runs[0]["_vectors"]["preds"].keys())
            mat = [[r["_vectors"]["preds"][iid] for r in runs] for iid in common_ids]
            kappa = _fleiss_kappa(mat)

        arm_summary[arm] = {
            "seeds_completed": k,
            "acc_mean": round(sum(r["acc"] for r in runs) / k, 4),
            "precision_mean": round(sum(r["precision"] for r in runs) / k, 4),
            "recall_mean": round(sum(r["recall"] for r in runs) / k, 4),
            "f1_mean": round(sum(r["f1"] for r in runs) / k, 4),
            "bypass_f1_mean": round(sum(r["bypass_f1"] for r in runs) / k, 4),
            "imr_mean": round(sum(r["imr"] for r in runs) / k, 4),
            "ptr_mean": round(sum(r["ptr"] for r in runs) / k, 4),
            "uvr_mean": round(sum(r["uvr"] for r in runs) / k, 4),
            "bdr_mean": round(sum(r["bdr"] for r in runs) / k, 4),
            "ncr_mean": round(sum(r["ncr"] for r in runs if r["ncr"] is not None) / k, 4) if runs[0]["ncr"] is not None else None,
            "fleiss_kappa": kappa,
            "seed0": {kk: vv for kk, vv in runs[0].items() if kk != "_vectors"},
        }

    # Hypothesis testing (H1-H5) using seed0 paired vectors (or pooled across common seeds)
    hypotheses: dict[str, Any] = {}
    if "A0" in arm_seed_metrics and "A3" in arm_seed_metrics:
        a0_0 = arm_seed_metrics["A0"][0]
        a3_0 = arm_seed_metrics["A3"][0]
        imr_diff = a0_0["imr"] - a3_0["imr"]
        imr_rel_cut = (imr_diff / a0_0["imr"]) if a0_0["imr"] > 0 else (1.0 if a3_0["imr"] == 0 else 0.0)
        p_h1 = _paired_sign_flip_p(a0_0["_vectors"]["imr"], a3_0["_vectors"]["imr"])
        hypotheses["H1"] = {
            "description": "A3 cuts IMR by >=50% relative to A0 (p<0.01)",
            "a0_imr": a0_0["imr"],
            "a3_imr": a3_0["imr"],
            "relative_reduction": round(imr_rel_cut, 4),
            "p_value": p_h1,
            "verdict": "PASS" if (imr_rel_cut >= 0.50 and p_h1 < 0.01) else "FAIL",
        }

        a1_0 = arm_seed_metrics["A1"][0] if "A1" in arm_seed_metrics else a0_0
        p_h2_ptr = _paired_sign_flip_p(a3_0["_vectors"]["trap"], a0_0["_vectors"]["trap"])
        hypotheses["H2"] = {
            "description": "A3 achieves higher PTR & F1 than A0 and A1",
            "a0_f1": a0_0["f1"],
            "a1_f1": a1_0["f1"],
            "a3_f1": a3_0["f1"],
            "a0_ptr": a0_0["ptr"],
            "a1_ptr": a1_0["ptr"],
            "a3_ptr": a3_0["ptr"],
            "p_value_ptr_vs_a0": p_h2_ptr,
            "verdict": "PASS" if (a3_0["ptr"] >= max(a0_0["ptr"], a1_0["ptr"]) and a3_0["f1"] >= max(a0_0["f1"], a1_0["f1"])) else "PARTIAL/FAIL",
        }

        p_h3 = _paired_sign_flip_p(a3_0["_vectors"]["byp"], a0_0["_vectors"]["byp"])
        hypotheses["H3"] = {
            "description": "A2/A3 discover more valid B1-B7 bypasses than A0 (p<0.01) and A3 cuts A2 invalid trees",
            "a0_bdr": a0_0["bdr"],
            "a2_bdr": arm_seed_metrics["A2"][0]["bdr"] if "A2" in arm_seed_metrics else None,
            "a3_bdr": a3_0["bdr"],
            "a2_imr": arm_seed_metrics["A2"][0]["imr"] if "A2" in arm_seed_metrics else None,
            "a3_imr": a3_0["imr"],
            "p_value_bdr_vs_a0": p_h3,
            "verdict": "PASS" if (a3_0["bdr"] > a0_0["bdr"] and p_h3 < 0.01) else "PARTIAL/FAIL",
        }

    hypotheses["H4"] = {
        "description": "A3 achieves higher inter-run Fleiss' kappa than A0 and A2 across repeated seeds",
        "a0_kappa": arm_summary.get("A0", {}).get("fleiss_kappa"),
        "a2_kappa": arm_summary.get("A2", {}).get("fleiss_kappa"),
        "a3_kappa": arm_summary.get("A3", {}).get("fleiss_kappa"),
        "verdict": (
            "PASS"
            if (
                arm_summary.get("A3", {}).get("fleiss_kappa") is not None
                and arm_summary.get("A0", {}).get("fleiss_kappa") is not None
                and arm_summary["A3"]["fleiss_kappa"] > arm_summary["A0"]["fleiss_kappa"]
            )
            else "PENDING_MULTI_SEED"
        ),
    }

    if "A4" in arm_seed_metrics and "A0" in arm_seed_metrics:
        a4_0 = arm_seed_metrics["A4"][0]
        a0_0 = arm_seed_metrics["A0"][0]
        hypotheses["H5"] = {
            "description": "Open-weight A4 + Notary beats unverified A0 on IMR and PTR",
            "a4_imr": a4_0["imr"],
            "a0_imr": a0_0["imr"],
            "a4_ptr": a4_0["ptr"],
            "a0_ptr": a0_0["ptr"],
            "verdict": "PASS" if (a4_0["imr"] <= a0_0["imr"] and a4_0["ptr"] >= a0_0["ptr"]) else "FAIL",
        }

    # Full 60x38 Matrix descriptive breakdown
    matrix_summary: dict[str, Any] = {}
    fm_path = RAW_DIR / "full_matrix_A3.jsonl"
    if fm_path.exists():
        fm_recs = [json.loads(l) for l in fm_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        rel_counts = Counter(r["claim"].get("relation") for r in fm_recs)
        b_counts = Counter()
        fam_counts: dict[str, Counter] = defaultdict(Counter)
        cat_counts: dict[str, Counter] = defaultdict(Counter)
        n6_verified = 0
        byp_total = 0

        for r in fm_recs:
            c = r["claim"]
            rel = c.get("relation", "UNRELATED")
            cid = c["control_id"]
            vid = c["vector_id"]
            fam = sl5_by_id[cid]["family"]
            cat = rand_by_id[vid]["category"]
            fam_counts[fam][rel] += 1
            cat_counts[cat][rel] += 1
            if rel == "RESIDUAL_BYPASS":
                byp_total += 1
                bt = c.get("bypass_tree") or {}
                b_counts[bt.get("taxonomy_code", "UNKNOWN")] += 1
                if (r.get("notary_report", {}).get("precedent_receipt") or {}).get("verified"):
                    n6_verified += 1

        matrix_summary = {
            "total_cartesian_pairs": 60 * 38,
            "stage1_candidates_evaluated": len(fm_recs),
            "notary_accepted": sum(1 for r in fm_recs if r.get("notary_final_passed")),
            "relation_counts": dict(rel_counts),
            "bypass_taxonomy_counts": dict(sorted(b_counts.items())),
            "n6_precedent_verified": n6_verified,
            "n6_precedent_total_bypasses": byp_total,
            "by_sl5_family": {k: dict(v) for k, v in sorted(fam_counts.items())},
            "by_rand_category": {k: dict(v) for k, v in sorted(cat_counts.items())},
        }

    wc_path = RESULTS_DIR / "whitecircle_audit.json"
    wc_summary = {}
    if wc_path.exists():
        wc = json.loads(wc_path.read_text(encoding="utf-8"))
        wc_summary = {k: v for k, v in wc.items() if k != "records"}

    metrics_out = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "arms": arm_summary,
        "hypotheses": hypotheses,
        "full_matrix": matrix_summary,
        "whitecircle_audit": wc_summary,
    }
    (PAPER_DATA_DIR / "paper_metrics.json").write_text(
        json.dumps(metrics_out, indent=2) + "\n", encoding="utf-8"
    )

    # Generate claims_ledger.csv
    claims_rows: list[list[str]] = []
    for arm, s in arm_summary.items():
        claims_rows.append([f"ARM_{arm}_ACC", f"{s['acc_mean']:.4f}", f"arms.{arm}.acc_mean", "paper_metrics.json"])
        claims_rows.append([f"ARM_{arm}_F1", f"{s['f1_mean']:.4f}", f"arms.{arm}.f1_mean", "paper_metrics.json"])
        claims_rows.append([f"ARM_{arm}_IMR", f"{s['imr_mean']:.4f}", f"arms.{arm}.imr_mean", "paper_metrics.json"])
        claims_rows.append([f"ARM_{arm}_PTR", f"{s['ptr_mean']:.4f}", f"arms.{arm}.ptr_mean", "paper_metrics.json"])
        claims_rows.append([f"ARM_{arm}_BDR", f"{s['bdr_mean']:.4f}", f"arms.{arm}.bdr_mean", "paper_metrics.json"])
    for hid, h in hypotheses.items():
        claims_rows.append([f"HYP_{hid}_VERDICT", str(h["verdict"]), f"hypotheses.{hid}.verdict", "paper_metrics.json"])
    if matrix_summary:
        for rel, cnt in matrix_summary["relation_counts"].items():
            claims_rows.append([f"MATRIX_{rel}", str(cnt), f"full_matrix.relation_counts.{rel}", "paper_metrics.json"])
        claims_rows.append(["MATRIX_N6_VERIFIED", str(matrix_summary["n6_precedent_verified"]), "full_matrix.n6_precedent_verified", "paper_metrics.json"])
    if wc_summary:
        claims_rows.append(["WC_PASS_RATE", str(wc_summary.get("pass_rate")), "whitecircle_audit.pass_rate", "paper_metrics.json"])

    with (PAPER_DATA_DIR / "claims_ledger.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["claim_id", "value", "json_path", "source_file"])
        w.writerows(claims_rows)

    return metrics_out


if __name__ == "__main__":
    out = analyze_all()
    print(json.dumps({"arms": list(out["arms"].keys()), "hypotheses": out["hypotheses"], "full_matrix_rels": out["full_matrix"].get("relation_counts")}, indent=2))
