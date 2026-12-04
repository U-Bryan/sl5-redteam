#!/usr/bin/env python3
"""
p5_validity.py - validity-first P5 analysis for SL5-RedTeam (offline, zero API calls)

  python p5_validity.py selftest
  python p5_validity.py analyze --results results/raw --gold data/gold_benchmark_v1.json \
      --pilot-ids ops/pilot_ids.txt --out paper_package/data/p5
  python p5_validity.py audit-sample --gold data/gold_benchmark_v1.json --pilot-ids ops/pilot_ids.txt \
      --controls data/sl5_controls.json --vectors data/rand_vectors.json --n 40 --out audit
  python p5_validity.py audit-score --sheet audit/blind_sheet.csv --key audit/blind_key.csv
  python p5_validity.py recall --gold data/gold_benchmark_v1.json --ranking ops/stage1_ranking.json

analyze       Held-out headline metrics with stratified item-cluster bootstrap CIs (seeds stay
              together); paired item-level permutation tests (exact when few items differ);
              intersection-union over the two A0 models; Holm across H1-H5; the Notary viewed
              as a certifier vs. free agreement baselines; claim-level Notary, N5-quorum and N6
              audits; mech-only (A2 + N1-N4) and no-repair ablations; completeness check.
audit-sample  Blind, stratified re-labelling sheet. Item ids, strata and labels are hidden
              (ids such as "PT-03" leak the stratum). --source matrix samples full-matrix pairs
              stratified by the pipeline's own label, for a precision spot-check.
audit-score   Cohen's kappa vs. the hidden reference labels, Wilson CIs, disagreement list.
recall        Stage-1 retrieval recall@k of gold related pairs (bounds full-matrix misses).

Needs numpy only. If your files use different field names, edit KEYS / GOLD_KEYS below
(or adapt_record / adapt_gold_item). Everything downstream uses the canonical fields
documented in adapt_record().
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import math
import os
import random
import secrets
import sys
import tempfile
from collections import Counter, defaultdict

import numpy as np

NAN = float("nan")

# --------------------------------------------------------------------------- labels
LABELS = ["DIRECT_MITIGATION", "PARTIAL_MITIGATION", "UNRELATED", "RESIDUAL_BYPASS"]
SHORT = ["D", "P", "U", "B"]
D, P, U, B = 0, 1, 2, 3
LINK, REL = [D, P], [D, P, B]
_ALIAS = {"bypass": B, "none": U, "no_relation": U}
for _i, _l in enumerate(LABELS):
    for _a in (_l, SHORT[_i], _l.split("_")[0], _l.replace("_", " ")):
        _ALIAS[_a.lower()] = _i

CATS = ["verified_link", "uncovered_gap", "plausible_trap", "systemic_bypass"]
CAT_I = {c: i for i, c in enumerate(CATS)}
N_CAT = len(CATS) + 1  # last slot = unknown category
LINKCAT, GAP, TRAP, BYP = CATS

METRIC_KEYS = ["n_cells", "acc", "macro_f1", "link_f1", "anyrel_f1", "bypass_p", "bypass_r",
               "bypass_f1", "flip_link_to_bypass", "drop_link_to_unrelated", "strength_acc",
               "ptr", "bdr", "gap_acc", "pred_U_share", "pred_B_share", "imr",
               "fleiss_kappa", "raw_agree"]
VEC_KEYS = ["uvr_f1", "uvr_recall", "uvr_precision", "covered_spec"]

DEFAULT_PLAN = {
    # thresholds as pre-registered; Holm-adjusted p must clear the hypothesis' alpha
    "alpha": {"H1": 0.01, "H2": 0.05, "H3": 0.01, "H4": 0.05, "H5": 0.05},
    "tests": [
        {"hyp": "H1", "metric": "imr", "better": "lower", "treat": "A3", "ctrl": "A0",
         "min_rel_reduction": 0.5},
        {"hyp": "H2", "metric": "ptr", "better": "higher", "treat": "A3", "ctrl": "A0"},
        {"hyp": "H2", "metric": "ptr", "better": "higher", "treat": "A3", "ctrl": "A1"},
        {"hyp": "H2", "metric": "uvr_f1", "better": "higher", "treat": "A3", "ctrl": "A0"},
        {"hyp": "H2", "metric": "uvr_f1", "better": "higher", "treat": "A3", "ctrl": "A1"},
        {"hyp": "H3", "metric": "bdr", "better": "higher", "treat": "A2", "ctrl": "A0"},
        {"hyp": "H3", "metric": "bdr", "better": "higher", "treat": "A3", "ctrl": "A0"},
        {"hyp": "H3", "metric": "bypass_p", "better": "higher", "treat": "A3", "ctrl": "A2"},
        {"hyp": "H4", "metric": "fleiss_kappa", "better": "higher", "treat": "A3", "ctrl": "A0"},
        {"hyp": "H4", "metric": "fleiss_kappa", "better": "higher", "treat": "A3", "ctrl": "A2"},
        {"hyp": "H5", "metric": "imr", "better": "lower", "treat": "A4n", "ctrl": "A0"},
        {"hyp": "H5", "metric": "ptr", "better": "higher", "treat": "A4n", "ctrl": "A0"},
    ],
    "notary_arms": ["A3", "A4n"],
    # judge families that also generated the claims being judged, per arm
    "self_judges": {"A3": ["openai", "mistral"], "A4n": []},
    # an N6 'precedent' that is one of the benchmark's own source documents is not a precedent
    "source_url_patterns": ["RRA2849", "RR-A2849", "2605.08449", "standard.sl5.org"],
}


def norm_label(x):
    if x is None or isinstance(x, (bool, np.bool_)):
        return None
    if isinstance(x, (int, np.integer)):
        return int(x) if 0 <= int(x) < 4 else None
    if isinstance(x, float):
        return None
    return _ALIAS.get(str(x).strip().lower())


def to_bool(v):
    if v is None:
        return None
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, float, np.integer, np.floating)):
        return None if (isinstance(v, (float, np.floating)) and math.isnan(v)) else bool(v)
    s = str(v).strip().lower()
    if s in ("true", "t", "yes", "y", "1", "pass", "passed", "certified", "accept", "accepted"):
        return True
    if s in ("false", "f", "no", "n", "0", "fail", "failed", "rejected", "reject"):
        return False
    return None


# --------------------------------------------------------------------------- adapters
KEYS = {  # canonical field -> candidate keys in your raw records ("a.b" = nested)
    "item_id": ["item_id", "gold_id", "pair_id", "item.item_id", "item.id"],
    "arm": ["arm", "arm_id", "condition"],
    "model": ["model", "model_config", "models", "generator"],
    "seed": ["seed", "replicate", "run_idx"],
    "pred": ["pred", "final_relation", "final_label", "relation", "prediction", "final.relation"],
    "gold": ["gold", "gold_label", "gold_relation", "item.gold_label"],
    "category": ["category", "item_type", "stratum", "item.category"],
    "gold_accept": ["gold_accept", "acceptable_labels"],
    "valid": ["valid", "is_valid", "mapping_valid"],
    "invalid": ["invalid", "is_invalid"],
    "pre_pred": ["pre_pred", "pre_notary_relation", "claim.relation", "draft.relation"],
    "notary_pass": ["notary_pass", "certified", "notary.passed", "notary.pass"],
    "fail_stage": ["fail_stage", "notary.fail_stage", "notary.failed_stage"],
    "stage_pass": ["stage_pass", "notary.stages"],
    "first_pred": ["first_pred", "pre_repair_relation"],
    "first_pass": ["first_pass", "pre_repair_pass"],
    "repaired": ["repaired", "notary.repaired"],
    "judge_votes": ["judge_votes", "notary.votes", "quorum_votes"],
    "n6_urls": ["n6_urls", "notary.receipt_urls", "receipt_urls"],
    "bypass_class": ["bypass_class", "seam", "bypass_tree.seam"],
    "mech_pass": ["mech_pass"],
    "control_id": ["control_id", "item.control_id"],
    "vector_id": ["vector_id", "item.vector_id"],
    "level": ["level"],
    "pred_uncovered": ["pred_uncovered"],
    "gold_uncovered": ["gold_uncovered"],
}
GOLD_KEYS = {
    "item_id": ["item_id", "id", "gold_id", "pair_id"],
    "category": ["slice", "category", "item_type", "stratum", "type"],
    "gold": ["gold", "gold_label", "gold_relation", "relation", "label"],
    "gold_accept": ["gold_accept", "acceptable_labels", "accept"],
    "control_id": ["control_id", "sl5_control", "control"],
    "vector_id": ["vector_id", "rand_vector", "vector"],
}
_NOFLAT = {"judge_votes", "votes", "quorum_votes", "stage_pass", "stages"}


def _flat(d, pre=""):
    out = {}
    for k, v in d.items():
        key = pre + str(k)
        out[key] = v
        if isinstance(v, dict) and str(k) not in _NOFLAT:
            out.update(_flat(v, key + "."))
    return out


def _pick(f, keys):
    for k in keys:
        if f.get(k) is not None:
            return f[k]
    return None


_OFFLINE_NOTARY = None


def _get_offline_notary():
    global _OFFLINE_NOTARY
    if _OFFLINE_NOTARY is None:
        from sl5rt.notary.verifier import MechanicalNotary
        _OFFLINE_NOTARY = MechanicalNotary()
    return _OFFLINE_NOTARY


def adapt_record(raw, source=""):
    """Map one raw result object to canonical fields; return None (or list of dicts) to skip/expand."""
    import re
    bn = os.path.basename(source)
    if bn.startswith("pilot_") or bn.startswith("full_matrix_") or bn.startswith("budget_") or bn.startswith("summary_"):
        return None

    f = _flat(raw)
    r = {k: _pick(f, ks) for k, ks in KEYS.items()}
    if r["valid"] is None and r["invalid"] is not None:
        b = to_bool(r["invalid"])
        r["valid"] = None if b is None else (not b)
    r.pop("invalid")
    if r["arm"] is None:
        return None
    m = r["model"]
    r["model"] = "+".join(map(str, m)) if isinstance(m, (list, tuple)) else str(m if m is not None else "default")
    r["arm"] = str(r["arm"])

    # Parse seed from filename (_seed0, _seed1, _seed2) when absent
    if r["seed"] is None:
        sm = re.search(r"_seed(\d+)", bn)
        r["seed"] = sm.group(1) if sm else "0"
    else:
        r["seed"] = str(r["seed"])

    if r["pred_uncovered"] is not None or r["level"] == "vector":
        r["level"] = "vector"
        if r["vector_id"] is None:
            return None
        r["vector_id"] = str(r["vector_id"])
        return r

    r["level"] = "pair"
    if r["item_id"] is None:
        return None
    r["item_id"] = str(r["item_id"])

    # Wire SL5-RedTeam raw JSONL schema
    claim = raw.get("claim") if isinstance(raw.get("claim"), dict) else {}
    nr = raw.get("notary_report") if isinstance(raw.get("notary_report"), dict) else {}
    stages = nr.get("stages") if isinstance(nr.get("stages"), list) else []

    if claim:
        pre_rel = claim.get("relation") or r["pred"] or "UNRELATED"
        if r["pred"] is None:
            r["pred"] = pre_rel
        r["pre_pred"] = pre_rel
        r["control_id"] = r["control_id"] or claim.get("control_id")
        r["vector_id"] = r["vector_id"] or claim.get("vector_id")
        bt = claim.get("bypass_tree")
        if isinstance(bt, dict) and bt.get("taxonomy_code"):
            r["bypass_class"] = bt["taxonomy_code"]

        # Offline deterministic N1-N4 parity check across all arms
        det_rep = _get_offline_notary().verify(claim, run_quorum=False, run_precedent=False)
        det_ok = bool(det_rep.accepted)
        if r["valid"] is None:
            r["valid"] = det_ok
        if r["arm"] == "A2":
            r["mech_pass"] = det_ok

    if stages:
        r["stage_pass"] = {s["stage"]: bool(s.get("passed")) for s in stages if isinstance(s, dict) and s.get("stage")}
        first_fail = next((s["stage"] for s in stages if isinstance(s, dict) and s.get("passed") is False), None)
        r["fail_stage"] = r["fail_stage"] or first_fail
        n5 = next((s for s in stages if isinstance(s, dict) and s.get("stage") == "N5"), None)
        if n5 and isinstance(n5.get("details"), dict) and isinstance(n5["details"].get("votes"), list):
            r["judge_votes"] = {
                str(v.get("family")): bool(v.get("approve"))
                for v in n5["details"]["votes"]
                if isinstance(v, dict) and v.get("family")
            }

    pr = nr.get("precedent_receipt")
    if isinstance(pr, dict) and isinstance(pr.get("matched_urls"), list):
        r["n6_urls"] = pr["matched_urls"]

    npass = raw.get("notary_final_passed")
    if npass is None:
        npass = raw.get("notary_passed")
    if npass is not None:
        r["notary_pass"] = bool(npass)
        if r["arm"] in ("A3", "A4n") and not r["notary_pass"]:
            r["pred"] = "UNRELATED"
        elif claim:
            r["pred"] = claim.get("relation") or r["pred"]

    if raw.get("notary_initial_passed") is not None:
        r["first_pass"] = bool(raw["notary_initial_passed"])
        r["repaired"] = bool(not raw["notary_initial_passed"] and bool(npass))

    # Emit both A4u (unverified) and A4n (Notary-filtered) from gold_A4_seed*.jsonl
    if r["arm"] == "A4":
        r_u = dict(r, arm="A4u", pred=(claim.get("relation") or r["pred"]), notary_pass=None)
        r_n = dict(r, arm="A4n", notary_pass=bool(npass) if npass is not None else None)
        if r_n["notary_pass"] is False:
            r_n["pred"] = "UNRELATED"
        else:
            r_n["pred"] = claim.get("relation") or r["pred"]
        return [r_u, r_n]

    return r


def adapt_gold_item(raw):
    f = _flat(raw)
    g = {k: _pick(f, ks) for k, ks in GOLD_KEYS.items()}
    if g["item_id"] is None:
        return None
    g["item_id"] = str(g["item_id"])
    raw_rel = str(g["gold"] or "").strip().upper()
    if raw_rel == "PLAUSIBLE_TRAP":
        g["gold"] = U
        extra_acc = [U]
    elif raw_rel == "UNCOVERED_GAP":
        g["gold"] = U
        extra_acc = [U, P]
    else:
        g["gold"] = norm_label(g["gold"])
        extra_acc = []
    acc = g.pop("gold_accept")
    acc = [norm_label(x) for x in acc] if isinstance(acc, (list, tuple)) else []
    g["accept"] = sorted({x for x in acc if x is not None} | set(extra_acc) | ({g["gold"]} if g["gold"] is not None else set()))
    g["category"] = str(g["category"]) if g["category"] is not None else "unknown"
    return g


def load_gold(path):
    with open(path) as fh:
        obj = json.load(fh)
    if isinstance(obj, dict):
        lst = next((obj[k] for k in ("items", "benchmark", "data", "gold") if isinstance(obj.get(k), list)), None)
        if lst is None and obj and all(isinstance(v, dict) for v in obj.values()):
            lst = [dict(v, item_id=v.get("item_id", k)) for k, v in obj.items()]
        obj = lst or []
    gold = {}
    for raw in obj:
        g = adapt_gold_item(raw) if isinstance(raw, dict) else None
        if g and g["gold"] is not None:
            gold[g["item_id"]] = g
    if not gold:
        sys.exit(f"No gold items parsed from {path}: edit GOLD_KEYS / adapt_gold_item().")
    return gold


def iter_raw(paths):
    for p in paths:
        if os.path.isfile(p):
            files = [p]
        else:
            files = sorted(glob.glob(os.path.join(p, "**", "*.jsonl"), recursive=True)
                           + glob.glob(os.path.join(p, "**", "*.json"), recursive=True))
        for fp in files:
            with open(fp) as fh:
                if fp.endswith(".jsonl"):
                    for ln in fh:
                        ln = ln.strip()
                        if ln:
                            yield json.loads(ln), fp
                else:
                    obj = json.load(fh)
                    if isinstance(obj, dict) and isinstance(obj.get("records"), list):
                        obj = obj["records"]
                    for o in (obj if isinstance(obj, list) else [obj]):
                        if isinstance(o, dict):
                            yield o, fp


def load_records(paths):
    out, skipped = [], 0
    for raw, fp in iter_raw(paths):
        r = adapt_record(raw, fp)
        if r is None:
            skipped += 1
        elif isinstance(r, list):
            out.extend(r)
        else:
            out.append(r)
    return out, skipped


def load_ids(path):
    if not path:
        return set()
    with open(path) as fh:
        txt = fh.read().strip()
    try:
        obj = json.loads(txt)
    except json.JSONDecodeError:
        return {ln.strip() for ln in txt.splitlines() if ln.strip() and not ln.startswith("#")}
    if isinstance(obj, dict):
        obj = obj.get("ids") or obj.get("pilot_ids") or list(obj.keys())
    return {str(x.get("item_id")) if isinstance(x, dict) else str(x) for x in obj}


def _seed_key(s):
    try:
        return (0, int(s), "")
    except (TypeError, ValueError):
        return (1, 0, str(s))


# --------------------------------------------------------------------------- core arrays
class Bench:
    """Items of one split, aligned row-wise for every arm/model configuration."""

    def __init__(self, gold, items, S):
        self.items = list(items)
        self.idx = {it: i for i, it in enumerate(self.items)}
        self.n, self.S = len(self.items), S
        self.cat = np.array([CAT_I.get(gold[it]["category"], N_CAT - 1) for it in self.items], int)
        self.gold = np.array([gold[it]["gold"] for it in self.items], int)
        self.accept = np.zeros((self.n, 4), bool)
        for i, it in enumerate(self.items):
            self.accept[i, gold[it]["accept"]] = True

    def codes(self, pred):
        ok = pred >= 0
        p = np.where(ok, pred, 0)
        eff = np.where(self.accept[np.arange(self.n)[:, None], p], self.gold[:, None], p)
        return np.where(ok, self.cat[:, None] * 16 + self.gold[:, None] * 4 + eff, -1)


def correct_mask(accept, pred):
    ok = pred >= 0
    return accept[np.arange(len(pred))[:, None], np.where(ok, pred, 0)] & ok


LAB_FIELDS = ("pre_pred", "first_pred")
NUM_FIELDS = ("valid", "notary_pass", "first_pass", "repaired", "mech_pass")
OBJ_FIELDS = ("fail_stage", "judge_votes", "n6_urls", "bypass_class", "stage_pass")


class Cfg:
    pass


def blank_cfg(bench, name, arm, model, derived=False):
    c = Cfg()
    c.name, c.arm, c.model, c.derived = name, arm, model, derived
    n, S = bench.n, bench.S
    c.pred = -np.ones((n, S), int)
    for f in LAB_FIELDS:
        setattr(c, f, -np.ones((n, S), int))
    for f in NUM_FIELDS:
        setattr(c, f, np.full((n, S), np.nan))
    for f in OBJ_FIELDS:
        setattr(c, f, np.empty((n, S), object))
    c.dup = c.bad = 0
    c.seeds = []
    return c


def build_cfgs(bench, recs):
    by = defaultdict(list)
    for r in recs:
        by[(r["arm"], r["model"])].append(r)
    cfgs = {}
    for (arm, model), rows in sorted(by.items()):
        c = blank_cfg(bench, f"{arm}|{model}", arm, model)
        c.seeds = sorted({r["seed"] for r in rows}, key=_seed_key)
        sidx = {s: j for j, s in enumerate(c.seeds)}
        for r in rows:
            i = bench.idx.get(r["item_id"])
            if i is None:
                continue
            j = sidx[r["seed"]]
            lab = norm_label(r["pred"])
            if lab is None:
                c.bad += 1
                continue
            if c.pred[i, j] >= 0:
                c.dup += 1
            c.pred[i, j] = lab
            for f in LAB_FIELDS:
                v = norm_label(r.get(f))
                if v is not None:
                    getattr(c, f)[i, j] = v
            for f in NUM_FIELDS:
                v = to_bool(r.get(f))
                if v is not None:
                    getattr(c, f)[i, j] = float(v)
            for f in OBJ_FIELDS:
                getattr(c, f)[i, j] = r.get(f)
        cfgs[c.name] = c
    return cfgs


def add_derived(bench, cfgs):
    """Zero-cost ablations reconstructed from logs."""
    for c in list(cfgs.values()):
        if c.derived:
            continue
        if np.isfinite(c.mech_pass).any():  # unverified arm + deterministic N1-N4 only
            d = blank_cfg(bench, f"{c.arm}+mechN1-4|{c.model}", f"{c.arm}+mechN1-4", c.model, True)
            rel = np.isin(c.pred, REL)
            d.pred = c.pred.copy()
            d.pred[rel & (c.mech_pass == 0)] = U
            d.pre_pred = np.where(rel, c.pred, -1)
            d.notary_pass = np.where(rel, c.mech_pass, np.nan)
            cfgs[d.name] = d
        if (c.first_pred >= 0).any():  # Notary without the repair turn
            d = blank_cfg(bench, f"{c.arm}-norepair|{c.model}", f"{c.arm}-norepair", c.model, True)
            d.pred = c.first_pred.copy()
            d.pred[(c.first_pass == 0) & (d.pred >= 0)] = U
            d.pre_pred = c.first_pred.copy()
            d.notary_pass = c.first_pass.copy()
            cfgs[d.name] = d


def cfg_data(bench, c):
    v = c.valid
    return {"codes": bench.codes(c.pred),
            "vs": np.nansum(v, 1),
            "vc": np.isfinite(v).sum(1).astype(float),
            "cnt": np.stack([(c.pred == k).sum(1) for k in range(4)], 1)}


# --------------------------------------------------------------------------- metrics
def _f1(tp, fp, fn):
    den = 2 * tp + fp + fn
    return 2 * tp / den if den else NAN


def fleiss(cnt):
    if len(cnt) == 0:
        return NAN, NAN
    m = cnt.sum(1)
    r = m.max()
    c = cnt[m == r].astype(float)
    if r < 2 or len(c) == 0:
        return NAN, NAN
    pi = ((c ** 2).sum(1) - r) / (r * (r - 1))
    pbar = pi.mean()
    pj = c.sum(0) / (len(c) * r)
    pe = (pj ** 2).sum()
    return ((pbar - pe) / (1 - pe) if pe < 1 else NAN), pbar


def all_metrics(d):
    m = dict.fromkeys(METRIC_KEYS, NAN)
    cd = d["codes"]
    C = np.bincount(cd[cd >= 0], minlength=N_CAT * 16).reshape(N_CAT, 4, 4).astype(float)
    T = C.sum(0)
    tot = T.sum()
    m["n_cells"] = tot
    if tot:
        m["acc"] = np.trace(T) / tot
        f1s = [_f1(T[k, k], T[:, k].sum() - T[k, k], T[k, :].sum() - T[k, k])
               for k in range(4) if T[k, :].sum() > 0]
        m["macro_f1"] = float(np.mean(f1s)) if f1s else NAN
        for name, S in (("link_f1", LINK), ("anyrel_f1", REL)):
            nS = [k for k in range(4) if k not in S]
            m[name] = _f1(T[np.ix_(S, S)].sum(), T[np.ix_(nS, S)].sum(), T[np.ix_(S, nS)].sum())
        pb, gb = T[:, B].sum(), T[B, :].sum()
        m["bypass_p"] = T[B, B] / pb if pb else NAN
        m["bypass_r"] = T[B, B] / gb if gb else NAN
        m["bypass_f1"] = _f1(T[B, B], pb - T[B, B], gb - T[B, B])
        L = T[LINK, :]
        if L.sum():
            m["flip_link_to_bypass"] = L[:, B].sum() / L.sum()
            m["drop_link_to_unrelated"] = L[:, U].sum() / L.sum()
        ll = T[np.ix_(LINK, LINK)].sum()
        m["strength_acc"] = (T[D, D] + T[P, P]) / ll if ll else NAN
        for name, cat, col in (("ptr", TRAP, U), ("bdr", BYP, B)):
            X = C[CAT_I[cat]]
            m[name] = X[:, col].sum() / X.sum() if X.sum() else NAN
        G = C[CAT_I[GAP]]
        m["gap_acc"] = np.trace(G) / G.sum() if G.sum() else NAN
        m["pred_U_share"] = T[:, U].sum() / tot
        m["pred_B_share"] = T[:, B].sum() / tot
    vc = d["vc"].sum()
    m["imr"] = 1 - d["vs"].sum() / vc if vc else NAN
    m["fleiss_kappa"], m["raw_agree"] = fleiss(d["cnt"])
    return m


def vec_metrics(d):
    g, p = d["vg"][:, None], d["vp"]
    ok = (p >= 0) & (g >= 0)
    tp = (ok & (p == 1) & (g == 1)).sum()
    fp = (ok & (p == 1) & (g == 0)).sum()
    fn = (ok & (p == 0) & (g == 1)).sum()
    tn = (ok & (p == 0) & (g == 0)).sum()
    return {"uvr_f1": _f1(tp, fp, fn),
            "uvr_recall": tp / (tp + fn) if tp + fn else NAN,
            "uvr_precision": tp / (tp + fp) if tp + fp else NAN,
            "covered_spec": tn / (tn + fp) if tn + fp else NAN}


# --------------------------------------------------------------------------- statistics
def _take(d, idx):
    return {k: v[idx] for k, v in d.items()}


def strat_index(groups, rng):
    return np.concatenate([g[rng.integers(0, len(g), len(g))] for g in groups])


def bootstrap(datas, strata, fn, keys, B, rng):
    """Stratified item-cluster bootstrap. Same resample for every config -> paired diffs."""
    names = list(datas)
    groups = [np.flatnonzero(strata == s) for s in np.unique(strata)]
    out = {n: {k: np.empty(B) for k in keys} for n in names}
    for b in range(B):
        idx = strat_index(groups, rng)
        for n in names:
            m = fn(_take(datas[n], idx))
            for k in keys:
                out[n][k][b] = m[k]
    return out


def ci(arr):
    arr = np.asarray(arr, float)
    arr = arr[np.isfinite(arr)]
    if len(arr) < 20:
        return (NAN, NAN)
    lo, hi = np.percentile(arr, [2.5, 97.5])
    return (float(lo), float(hi))


def perm_test(dx, dy, fn, metric, B, rng, exact_max=12):
    """Paired randomisation test at ITEM level: swap the two arms' rows (all seeds of an item
    together). Valid for non-decomposable metrics (F1, kappa). Exact when <= exact_max items differ."""
    t0 = fn(dx)[metric] - fn(dy)[metric]
    n = len(next(iter(dx.values())))
    disc = np.zeros(n, bool)
    for k in dx:
        a, b = dx[k], dy[k]
        neq = ~((a == b) | (np.isnan(a) & np.isnan(b))) if a.dtype.kind == "f" else (a != b)
        disc |= neq.reshape(n, -1).any(1)
    di = np.flatnonzero(disc)
    d = len(di)
    res = {"delta": float(t0) if np.isfinite(t0) else NAN, "d": int(d),
           "p_floor": float(min(1.0, 2.0 ** (1 - d))) if d else 1.0}
    if d == 0 or not np.isfinite(t0):
        res.update(p=1.0 if d == 0 else NAN, method="n/a")
        return res

    def stat(mask):
        rows = di[mask]
        x = {k: v.copy() for k, v in dx.items()}
        y = {k: v.copy() for k, v in dy.items()}
        for k in dx:
            x[k][rows], y[k][rows] = dy[k][rows], dx[k][rows]
        return fn(x)[metric] - fn(y)[metric]

    thr = abs(t0) - 1e-12
    hits = 0
    if d <= exact_max:
        bits = np.arange(d)
        for code in range(1 << d):
            t = stat(((code >> bits) & 1).astype(bool))
            hits += bool(np.isfinite(t) and abs(t) >= thr)
        res.update(p=hits / (1 << d), method=f"exact 2^{d}")
    else:
        for _ in range(B):
            t = stat(rng.random(d) < 0.5)
            hits += bool(np.isfinite(t) and abs(t) >= thr)
        res.update(p=(hits + 1) / (B + 1), method=f"MC {B}")
    return res


def holm(ps):
    ps = np.asarray(ps, float)
    adj = np.full(len(ps), NAN)
    ok = np.flatnonzero(np.isfinite(ps))
    m, run = len(ok), 0.0
    for rank, i in enumerate(ok[np.argsort(ps[ok])]):
        run = max(run, min(1.0, (m - rank) * ps[i]))
        adj[i] = run
    return adj


def cohen_kappa(a, b, k):
    M = np.zeros((k, k))
    for x, y in zip(a, b):
        M[int(x), int(y)] += 1
    n = M.sum()
    if not n:
        return NAN, NAN
    po = np.trace(M) / n
    pe = (M.sum(0) * M.sum(1)).sum() / n ** 2
    return ((po - pe) / (1 - pe) if pe < 1 else NAN), po


def wilson(k, n, z=1.96):
    if n == 0:
        return (NAN, NAN)
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (c - h, c + h)


def _mean(x):
    x = np.asarray(x, float)
    return float(x.mean()) if x.size else NAN


# --------------------------------------------------------------------------- hypothesis tests
def run_tests(cfgs, datas, vdatas, boots, vboots, plan, B, rng):
    rows = []
    for t in plan["tests"]:
        vec = t["metric"] in VEC_KEYS
        src, fn, bt = (vdatas, vec_metrics, vboots) if vec else (datas, all_metrics, boots)
        arm_of = {n: (cfgs[n].arm if n in cfgs else n.split("|")[0]) for n in src}
        treats = sorted(n for n in src if arm_of[n] == t["treat"])
        ctrls = sorted(n for n in src if arm_of[n] == t["ctrl"])
        if not treats or not ctrls:
            rows.append({**t, "treat_cfg": t["treat"], "verdict": "NOT RUN (arm or metric missing)",
                         "per_ctrl": [], "p_iut": NAN})
            continue
        for tn in treats:
            per = []
            for cn in ctrls:
                print(f"  test {t['hyp']} {t['metric']}: {tn} vs {cn}", file=sys.stderr)
                r = perm_test(src[tn], src[cn], fn, t["metric"], B, rng)
                r["ctrl"] = cn
                r["delta_ci"] = ci(bt[tn][t["metric"]] - bt[cn][t["metric"]]) if bt else (NAN, NAN)
                if t.get("min_rel_reduction") is not None:
                    a = fn(src[tn])[t["metric"]]
                    b = fn(src[cn])[t["metric"]]
                    r["rel_reduction"] = (1 - a / b) if b else NAN
                per.append(r)
            ps = [r["p"] for r in per]
            rows.append({**t, "treat_cfg": tn, "per_ctrl": per,
                         "p_iut": float(max(ps)) if all(np.isfinite(ps)) else NAN,
                         "p_floor": max(r["p_floor"] for r in per)})
    adj = holm([r["p_iut"] for r in rows])
    for r, pa in zip(rows, adj):
        r["p_holm"] = pa
        if r.get("verdict"):
            continue
        alpha = plan["alpha"].get(r["hyp"], 0.05)
        sign = -1 if r["better"] == "lower" else 1
        per = r["per_ctrl"]
        if any(x["d"] == 0 for x in per):
            v = "NOT SUPPORTED (no item differs)"
        elif not all(np.isfinite(x["delta"]) and sign * x["delta"] > 0 for x in per):
            v = "NOT SUPPORTED (wrong direction vs >=1 control)"
        elif r.get("min_rel_reduction") is not None and not all(
                np.isfinite(x.get("rel_reduction", NAN)) and x["rel_reduction"] >= r["min_rel_reduction"] for x in per):
            v = f"NOT SUPPORTED (reduction < {r['min_rel_reduction']:.0%})"
        elif np.isfinite(pa) and pa < alpha:
            v = "SUPPORTED"
        elif r["p_floor"] >= alpha:
            v = f"UNTESTABLE AT a={alpha} (only {min(x['d'] for x in per)} items differ; min p={r['p_floor']:.3g})"
        else:
            v = f"NOT SUPPORTED (Holm p={pa:.3g} >= {alpha})"
        r["verdict"] = v
    return rows


# --------------------------------------------------------------------------- vector-level UVR
def vector_data(vec_recs, gold, exclude):
    gu = {}
    for r in vec_recs:
        b = to_bool(r.get("gold_uncovered"))
        if b is not None:
            gu[r["vector_id"]] = int(b)
    derived = not gu
    if derived:  # heuristic: gap-item vectors uncovered; vectors with a gold DIRECT link covered
        unc = {str(g["vector_id"]) for g in gold.values() if g["category"] == GAP and g.get("vector_id")}
        cov = {str(g["vector_id"]) for g in gold.values()
               if g["category"] == LINKCAT and g["gold"] == D and g.get("vector_id")} - unc
        gu = {**{v: 1 for v in unc}, **{v: 0 for v in cov}}
    vectors = sorted({r["vector_id"] for r in vec_recs} - set(exclude))
    vidx = {v: i for i, v in enumerate(vectors)}
    vg = np.array([gu.get(v, -1) for v in vectors], int)
    by = defaultdict(list)
    for r in vec_recs:
        by[f"{r['arm']}|{r['model']}"].append(r)
    S = max((len({r["seed"] for r in rows}) for rows in by.values()), default=1)
    datas = {}
    for name, rows in sorted(by.items()):
        sidx = {s: j for j, s in enumerate(sorted({r["seed"] for r in rows}, key=_seed_key))}
        vp = -np.ones((len(vectors), S), int)
        for r in rows:
            i, b = vidx.get(r["vector_id"]), to_bool(r["pred_uncovered"])
            if i is not None and b is not None:
                vp[i, sidx[r["seed"]]] = int(b)
        datas[name] = {"vg": vg.copy(), "vp": vp}
    return datas, derived, vectors, vg


# --------------------------------------------------------------------------- Notary as certifier
def notary_selective(accept, pred, npass):
    ok = pred >= 0
    ans = ok & ~(npass == 0)
    cor = correct_mask(accept, pred)
    n_ok = ok.sum()
    return {"coverage": ans.sum() / n_ok if n_ok else NAN,
            "selective_acc": float(cor[ans].mean()) if ans.any() else NAN,
            "acc_all": float(cor[ok].mean()) if n_ok else NAN}


def a0_votes(preds):
    votes = np.zeros((preds[0].shape[0], 4))
    for p in preds:
        for k in range(4):
            votes[:, k] += (p == k).sum(1)
    return votes


def plurality_matched(accept, votes, coverage, rng):
    """A0 answers only the items its own runs agree on most, at the Notary's coverage."""
    tot = votes.sum(1)
    has = np.flatnonzero(tot > 0)
    if not len(has) or not np.isfinite(coverage):
        return {"coverage": NAN, "selective_acc": NAN}
    plur = (votes + rng.random(votes.shape) * 1e-6).argmax(1)
    conf = votes.max(1) / np.maximum(tot, 1)
    order = has[np.lexsort((rng.random(len(has)), -conf[has]))]
    k = int(round(coverage * len(has)))
    if k == 0:
        return {"coverage": 0.0, "selective_acc": NAN}
    sel = order[:k]
    return {"coverage": k / len(has), "selective_acc": float(accept[sel, plur[sel]].mean()),
            "conf_threshold": float(conf[sel].min())}


def selective_section(bench, cfgs, names, B, rng):
    out = {}
    a0 = [c for c in cfgs.values() if c.arm == "A0" and not c.derived]
    votes = a0_votes([c.pred for c in a0]) if a0 else None
    groups = [np.flatnonzero(bench.cat == s) for s in np.unique(bench.cat)]
    for nm in names:
        c = cfgs[nm]
        s = notary_selective(bench.accept, c.pred, c.notary_pass)
        row = {"certifier": s}
        if votes is not None and np.isfinite(s["coverage"]):
            mt = plurality_matched(bench.accept, votes, s["coverage"], rng)
            row["A0_plurality_at_same_coverage"] = mt
            row["diff"] = s["selective_acc"] - mt["selective_acc"]
            diffs = np.empty(B)
            for b in range(B):
                idx = strat_index(groups, rng)
                s1 = notary_selective(bench.accept[idx], c.pred[idx], c.notary_pass[idx])
                s2 = plurality_matched(bench.accept[idx], votes[idx], s1["coverage"], rng)
                diffs[b] = s1["selective_acc"] - s2["selective_acc"]
            row["diff_ci"] = ci(diffs)
        out[nm] = row
    if len(a0) >= 2:
        p1, p2 = a0[0].pred, a0[1].pred
        ok = (p1 >= 0) & (p2 >= 0)
        agree = ok & (p1 == p2)
        out["A0 cross-model agreement"] = {"certifier": {
            "coverage": agree.sum() / ok.sum() if ok.sum() else NAN,
            "selective_acc": float(correct_mask(bench.accept, p1)[agree].mean()) if agree.any() else NAN,
            "acc_all": NAN}, "models": [a0[0].name, a0[1].name]}
    return out


# --------------------------------------------------------------------------- Notary audits
def _claims(bench, c):
    pre = c.pre_pred
    claim = (pre >= 0) & np.isin(pre, REL) & np.isfinite(c.notary_pass)
    right = correct_mask(bench.accept, pre) & claim
    return pre, claim, right, claim & ~right, c.notary_pass == 1


def _cell(bench, c, i, j, pre):
    return {"item": bench.items[i], "seed_col": int(j), "gold": SHORT[bench.gold[i]],
            "claim": SHORT[pre[i, j]], "stage": None if c.fail_stage[i, j] is None else str(c.fail_stage[i, j]),
            "bypass_class": c.bypass_class[i, j]}


def notary_audit(bench, c):
    pre, claim, right, wrong, passed = _claims(bench, c)
    if not claim.any():
        return {"skipped": "no Notary-judged claims: log pre_pred (claim before collapse) and notary_pass"}
    out = {"by_claim_type": {}, "by_fail_stage": {}}
    for tname, labs in (("link claims (D/P)", LINK), ("bypass claims (B)", [B]), ("all claims", REL)):
        sel = claim & np.isin(pre, labs)
        nr, nw = int((sel & right).sum()), int((sel & wrong).sum())
        pr, pw = int((sel & right & passed).sum()), int((sel & wrong & passed).sum())
        out["by_claim_type"][tname] = {
            "n_right": nr, "n_wrong": nw,
            "catch_rate": 1 - pw / nw if nw else NAN,         # P(reject | claim wrong)
            "false_reject_rate": 1 - pr / nr if nr else NAN,  # P(reject | claim right)
            "precision_before": nr / (nr + nw) if nr + nw else NAN,
            "precision_after": pr / (pr + pw) if pr + pw else NAN}
    rej = claim & ~passed
    fs = np.array([[str(x) for x in row] for row in c.fail_stage], object) if c.fail_stage.size else c.fail_stage
    for st in sorted({str(x) for x in fs[rej]}):
        m = rej & (fs == st)
        out["by_fail_stage"][st] = {"rejected_right_claims": int((m & right).sum()),
                                    "rejected_wrong_claims": int((m & wrong).sum())}
    out["false_rejections"] = [_cell(bench, c, i, j, pre) for i, j in zip(*np.nonzero(rej & right))]
    out["wrong_claims_certified"] = [_cell(bench, c, i, j, pre) for i, j in zip(*np.nonzero(wrong & passed))]
    sp = [(i, j, {k: to_bool(v) for k, v in c.stage_pass[i, j].items()})
          for i, j in zip(*np.nonzero(claim)) if isinstance(c.stage_pass[i, j], dict)]
    if sp:  # only meaningful if every stage ran on every claim (no short-circuit)
        stages = sorted({s for _, _, d in sp for s in d})
        out["unique_catches"] = {}
        for s in stages:
            only = [(i, j) for i, j, d in sp if d.get(s) is False and all(d.get(t) is not False for t in stages if t != s)]
            out["unique_catches"][s] = {"only_this_stage_rejects": len(only),
                                        "of_which_right_claims": int(sum(right[i, j] for i, j in only))}
    if np.isfinite(c.repaired).any():
        rep = c.repaired == 1
        out["repair"] = {"repair_rate": float(np.nanmean(c.repaired)),
                         "acc_when_repaired": float(correct_mask(bench.accept, c.pred)[rep].mean()) if rep.any() else NAN}
    return out


def judge_family(name):
    s = str(name).lower()
    for fam, keys in (("claude", ("claude", "anthropic")), ("mistral", ("mistral",)), ("qwen", ("qwen",)),
                      ("llama", ("llama",)), ("deepseek", ("deepseek",)), ("gemma", ("gemma",)),
                      ("gemini", ("gemini",)), ("openai", ("gpt", "openai")), ("nebius", ("nebius",))):
        if any(k in s for k in keys):
            return fam
    return s


OPEN_FAMS = {"qwen", "llama", "deepseek", "gemma", "nebius"}


def quorum_audit(bench, c, self_judges):
    pre, claim, right, wrong, passed = _claims(bench, c)
    cells = [(i, j) for i, j in zip(*np.nonzero(claim))
             if isinstance(c.judge_votes[i, j], dict) and c.judge_votes[i, j]]
    if not cells:
        return {"skipped": "per-judge N5 votes not logged (judge_votes)"}
    V = []
    for i, j in cells:
        v = {}
        for k, x in c.judge_votes[i, j].items():
            b = to_bool(x)
            if b is not None:
                v[judge_family(k)] = b
        V.append(v)
    fams = sorted({f for v in V for f in v})
    selfj = [f for f in self_judges if f in fams]
    indep = [f for f in fams if f not in selfj]

    def maj(v, js):
        xs = [v[f] for f in js if f in v]
        return (2 * sum(xs) > len(xs)) if xs else None

    gold_q = [f for f in ("claude", "openai", "mistral") if f in fams]
    rules = {f"as run: majority({','.join(gold_q)})": lambda v: maj(v, gold_q)}
    if selfj:
        rules[f"generators only: unanimous({','.join(selfj)})"] = \
            lambda v: all(v[f] for f in selfj if f in v) if any(f in v for f in selfj) else None
    if indep and selfj:
        rules[f"leave-self-out: majority({','.join(indep)})"] = lambda v: maj(v, indep)
    opn = [f for f in fams if f in OPEN_FAMS]
    if opn:
        mq = [f for f in ("openai", "mistral") if f in fams] + opn[:1]
        rules[f"full-matrix quorum: majority({','.join(mq)})"] = lambda v: maj(v, mq)
    out = {"n_claims_with_votes": len(cells), "families": fams, "self_judges": selfj, "rules": {}}
    both = [v for v in V if all(f in v for f in selfj)] if len(selfj) == 2 else []
    if both:
        # the third seat only decides when the two generator families split
        out["pivotal_rate_independent_judge"] = _mean([v[selfj[0]] != v[selfj[1]] for v in both])
    base = None
    for name, fn in rules.items():
        verd = [fn(v) for v in V]
        ok = [k for k, x in enumerate(verd) if x is not None]
        rr = [verd[k] for k in ok if right[cells[k]]]
        ww = [verd[k] for k in ok if not right[cells[k]]]
        row = {"n": len(ok), "pass_rate_right_claims": _mean(rr),
               "reject_rate_wrong_claims": (1 - _mean(ww)) if ww else NAN}
        if base is None:
            base = verd
        else:
            pair = [(int(base[k]), int(verd[k])) for k in range(len(V)) if base[k] is not None and verd[k] is not None]
            if pair:
                kap, po = cohen_kappa([p[0] for p in pair], [p[1] for p in pair], 2)
                row.update(agreement_with_as_run=po, kappa_with_as_run=kap)
        out["rules"][name] = row
    return out


def n6_audit(bench, c, patterns):
    pre, claim, right, wrong, passed = _claims(bench, c)
    fs = np.array([[str(x) for x in row] for row in c.fail_stage], object)
    reached = claim & (pre == B) & (passed | (fs == "N6"))
    if not reached.any():
        return {"skipped": "no bypass claims reached N6 (or fail_stage/notary_pass not logged)"}
    n6pass = reached & (fs != "N6")
    selfcite, logged = np.zeros(reached.shape, bool), False
    for i, j in zip(*np.nonzero(reached)):
        urls = c.n6_urls[i, j]
        if isinstance(urls, (list, tuple)):
            logged = True
            selfcite[i, j] = any(p.lower() in str(u).lower() for u in urls for p in patterns)
    return {"n_bypass_claims_reaching_N6": int(reached.sum()),
            "n6_pass_rate_right_claims": _mean(n6pass[reached & right]),
            "n6_pass_rate_wrong_claims": _mean(n6pass[reached & wrong]),
            "self_citation_rate": _mean(selfcite[reached]) if logged else NAN,
            "self_citation_rate_among_passes": _mean(selfcite[n6pass]) if logged else NAN}


def completeness(bench, cfgs):
    out = {}
    for name, c in cfgs.items():
        if c.derived:
            continue
        ns = max(len(c.seeds), 1)
        sub = c.pred[:, :ns] >= 0
        out[name] = {"seeds": ns, "expected_cells": bench.n * ns, "present": int(sub.sum()),
                     "missing": int(bench.n * ns - sub.sum()), "items_complete": int(sub.all(1).sum()),
                     "duplicates": c.dup, "unparseable_labels": c.bad,
                     "valid_logged": bool(np.isfinite(c.valid).any()),
                     "notary_logged": bool(np.isfinite(c.notary_pass).any())}
    return out


# --------------------------------------------------------------------------- report
def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, (float, np.floating)):
        return float(o) if math.isfinite(o) else None
    if isinstance(o, np.ndarray):
        return _clean(o.tolist())
    return o


def fmt(v, d=3):
    try:
        return f"{float(v):.{d}f}" if v is not None and math.isfinite(float(v)) else "—"
    except (TypeError, ValueError):
        return str(v)


def fmt_ci(v, lohi):
    s = fmt(v)
    if lohi and all(x is not None and math.isfinite(x) for x in lohi):
        s += f" [{lohi[0]:.2f}, {lohi[1]:.2f}]"
    return s


def md_table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(x) for x in r) + " |" for r in rows]
    return "\n".join(out)


HEAD = ["acc", "macro_f1", "link_f1", "anyrel_f1", "bypass_p", "bdr", "bypass_f1", "ptr", "gap_acc",
        "imr", "fleiss_kappa", "raw_agree"]
FLOW = ["flip_link_to_bypass", "drop_link_to_unrelated", "strength_acc", "pred_U_share", "pred_B_share"]


def write_report(res, path):
    L = ["# P5 validity report", ""]
    meta = res["meta"]
    L += [f"Records: {meta['n_records']} pair-level, {meta['n_vector_records']} vector-level. "
          f"Splits: " + ", ".join(f"{k} n={v['n_items']}" for k, v in res["splits"].items()) + ".", ""]
    if res["warnings"]:
        L += ["## Warnings", ""] + [f"- {w}" for w in res["warnings"]] + [""]
    if "all" in res["splits"]:
        comp = res["splits"]["all"]["completeness"]
        L += ["## 1. Completeness (all items)", "", md_table(
            ["config", "seeds", "missing cells", "items complete", "duplicates", "unparseable", "valid logged", "notary logged"],
            [[k, v["seeds"], v["missing"], v["items_complete"], v["duplicates"], v["unparseable_labels"],
              v["valid_logged"], v["notary_logged"]] for k, v in comp.items()]), ""]
    h = res["splits"].get("heldout")
    if h:
        L += [f"## 2. Headline — held-out split (n={h['n_items']}), 95% stratified item-bootstrap CIs", "",
              "Seeds are pooled within item; items are the resampling unit. "
              "`+mechN1-4` and `-norepair` rows are offline ablations rebuilt from logs.", "",
              md_table(["config"] + HEAD, [[n] + [fmt_ci(h["point"][n][k], h["ci"][n].get(k)) for k in HEAD]
                                           for n in h["point"]]), ""]
        L += ["## 3. Where the errors go (held-out)", "",
              "`flip_link_to_bypass`: gold D/P predicted RESIDUAL_BYPASS (Red-Team over-flip). "
              "`drop_link_to_unrelated`: gold D/P predicted UNRELATED (includes Notary collapse). "
              "High `pred_U_share` with high PTR/UVR means abstention, not discrimination.", "",
              md_table(["config"] + FLOW, [[n] + [fmt_ci(h["point"][n][k], h["ci"][n].get(k)) for k in FLOW]
                                           for n in h["point"]]), ""]
        L += ["## 4. Pre-registered tests", "",
              "Paired item-level randomisation test (two-sided; exact when <=12 items differ). "
              "Against both A0 models the p-value is the intersection-union max. Holm across all rows. "
              "`d` = items where the two arms differ; with d items the smallest attainable p is 2^(1-d).", ""]
        rows = []
        for r in h["tests"]:
            per = r.get("per_ctrl", [])
            rows.append([r["hyp"], r["metric"], r.get("treat_cfg", r["treat"]),
                         "<br>".join(f"{x['ctrl']}: Δ={fmt(x['delta'])} {fmt_ci(None, x['delta_ci'])[1:]} "
                                     f"d={x['d']} p={fmt(x['p'], 4)} ({x['method']})"
                                     + (f" rel={fmt(x['rel_reduction'], 2)}" if "rel_reduction" in x else "")
                                     for x in per),
                         fmt(r.get("p_iut"), 4), fmt(r.get("p_holm"), 4), r["verdict"]])
        L += [md_table(["H", "metric", "treatment", "vs control(s)", "p (IUT)", "p (Holm)", "verdict"], rows), ""]
        if h.get("vector"):
            v = h["vector"]
            L += ["## 5. UVR at vector level", "",
                  f"Vectors: {v['n_uncovered']} gold-uncovered, {v['n_covered']} gold-covered"
                  + (" (gold derived heuristically from the gold file)." if v["derived_gold"] else "."), ""]
            if v["n_covered"] == 0:
                L += ["**No covered vectors: UVR is recall only and is maximised by never certifying "
                      "a DIRECT link. Add covered vectors as negatives before reporting it.**", ""]
            L += [md_table(["config"] + VEC_KEYS, [[n] + [fmt_ci(v["point"][n][k], v["ci"][n].get(k)) for k in VEC_KEYS]
                                                  for n in v["point"]]), ""]
        if h.get("selective"):
            L += ["## 6. The Notary as a certifier", "",
                  "Rejected claims are abstentions, not evidence of UNRELATED. Compare certified accuracy "
                  "with A0 answering only the items its own runs agree on most, at the same coverage (free: "
                  "uses the A0 runs you already have).", ""]
            rows = []
            for n, s in h["selective"].items():
                c = s["certifier"]
                m = s.get("A0_plurality_at_same_coverage", {})
                rows.append([n, fmt(c["coverage"]), fmt(c["selective_acc"]), fmt(c.get("acc_all")),
                             fmt(m.get("selective_acc")), fmt_ci(s.get("diff"), s.get("diff_ci"))])
            L += [md_table(["certifier", "coverage", "certified acc", "acc (abstain→U)",
                            "A0 acc at same coverage", "Δ [95% CI]"], rows), ""]
        if h.get("notary_audit"):
            L += ["## 7. Notary audit (claim level)", "",
                  "A claim is the relation the generator asserted before the Notary ruled. Catch rate = wrong "
                  "claims rejected; false-reject rate = right claims rejected (that cost lands in "
                  "`drop_link_to_unrelated` and BDR).", ""]
        for n, a in h.get("notary_audit", {}).items():
            L += [f"### {n}", ""]
            if "skipped" in a:
                L += [f"Skipped: {a['skipped']}", ""]
                continue
            L += [md_table(["claim type", "right", "wrong", "catch rate (wrong→rejected)",
                            "false-reject rate (right→rejected)", "precision before", "precision after"],
                           [[k, v["n_right"], v["n_wrong"], fmt(v["catch_rate"]), fmt(v["false_reject_rate"]),
                             fmt(v["precision_before"]), fmt(v["precision_after"])]
                            for k, v in a["by_claim_type"].items()]), ""]
            L += [md_table(["first failing stage", "rejected RIGHT claims", "rejected wrong claims"],
                           [[k, v["rejected_right_claims"], v["rejected_wrong_claims"]]
                            for k, v in a["by_fail_stage"].items()]), ""]
            if a.get("unique_catches"):
                L += [md_table(["stage", "only this stage rejects", "of which right claims"],
                               [[k, v["only_this_stage_rejects"], v["of_which_right_claims"]]
                                for k, v in a["unique_catches"].items()]), ""]
            n3 = [x for x in a["false_rejections"] if x["stage"] == "N3"]
            L += [f"N3 false rejections: {len(n3)}. Wrong claims certified: {len(a['wrong_claims_certified'])} "
                  f"(of which bypass claims on gold links: "
                  f"{sum(1 for x in a['wrong_claims_certified'] if x['claim'] == 'B' and x['gold'] in ('D', 'P'))}). "
                  "Item lists are in the JSON.", ""]
        if h.get("quorum_audit"):
            L += ["## 8. N5 quorum audit", "",
                  "With 2-of-3 and two generator-family seats, the third judge decides only when the generator "
                  "families split (pivotal rate).", ""]
        for n, q in h.get("quorum_audit", {}).items():
            L += [f"### {n}", ""]
            if "skipped" in q:
                L += [f"Skipped: {q['skipped']}", ""]
                continue
            piv = q.get("pivotal_rate_independent_judge")
            L += [("Pivotal rate of the independent judge (generator families split): " + fmt(piv))
                  if piv is not None else "No judge in this quorum is also a generator for this arm.", "",
                  md_table(["N5 rule", "n", "pass rate on right claims", "reject rate on wrong claims",
                            "agreement w/ as-run", "κ w/ as-run"],
                           [[k, v["n"], fmt(v["pass_rate_right_claims"]), fmt(v["reject_rate_wrong_claims"]),
                             fmt(v.get("agreement_with_as_run")), fmt(v.get("kappa_with_as_run"))]
                            for k, v in q["rules"].items()]), ""]
        if h.get("n6_audit"):
            L += ["## 9. N6 receipts", ""]
        for n, a in h.get("n6_audit", {}).items():
            L += [f"### {n}", ""]
            if "skipped" in a:
                L += [f"Skipped: {a['skipped']}", ""]
                continue
            L += [f"Bypass claims reaching N6: {a['n_bypass_claims_reaching_N6']}. "
                  f"N6 pass rate on right claims {fmt(a['n6_pass_rate_right_claims'])} vs wrong claims "
                  f"{fmt(a['n6_pass_rate_wrong_claims'])} (similar rates = N6 does not discriminate). "
                  f"Receipts citing the benchmark's own sources: {fmt(a['self_citation_rate'])} "
                  f"(among passes {fmt(a['self_citation_rate_among_passes'])}).", ""]
    dev = res["splits"].get("pilot_dev")
    if dev:
        L += [f"## 10. Pilot / dev split (n={dev['n_items']}) — calibration set, not evidence", "",
              md_table(["config"] + HEAD, [[n] + [fmt(dev["point"][n][k]) for k in HEAD] for n in dev["point"]]), ""]
    with open(path, "w") as fh:
        fh.write("\n".join(L))


# --------------------------------------------------------------------------- commands
def cmd_analyze(a):
    plan = json.loads(json.dumps(DEFAULT_PLAN))
    if a.plan:
        with open(a.plan) as fh:
            plan.update(json.load(fh))
    gold = load_gold(a.gold)
    recs, skipped = load_records(a.results)
    pair = [r for r in recs if r["level"] == "pair"]
    vec = [r for r in recs if r["level"] == "vector"]
    if not vec and pair:
        # Synthesize one vector-level record per (arm, model, seed, vector_id)
        by_amsv = defaultdict(list)
        for r in pair:
            vid = r.get("vector_id") or (gold.get(r["item_id"], {}).get("vector_id"))
            if vid:
                by_amsv[(r["arm"], r["model"], r["seed"], str(vid))].append(norm_label(r["pred"]))
        for (arm, model, seed, vid), preds in sorted(by_amsv.items()):
            valid_preds = [p for p in preds if p is not None]
            if valid_preds:
                vec.append({
                    "level": "vector",
                    "vector_id": vid,
                    "arm": arm,
                    "model": model,
                    "seed": seed,
                    "pred_uncovered": not any(p in (D, P) for p in valid_preds),
                })
    warns = []
    if skipped:
        warns.append(f"{skipped} raw records skipped by adapt_record() (no arm / item_id).")
    if not pair:
        sys.exit("No pair-level records parsed: edit KEYS / adapt_record() to match results/raw.")
    for r in pair:  # fall back to record-level gold when the gold file lacks an item
        if r["item_id"] not in gold and norm_label(r.get("gold")) is not None:
            g = norm_label(r["gold"])
            acc = {norm_label(x) for x in (r.get("gold_accept") or [])} - {None}
            gold[r["item_id"]] = {"item_id": r["item_id"], "gold": g, "accept": sorted(acc | {g}),
                                  "category": str(r.get("category") or "unknown"),
                                  "control_id": r.get("control_id"), "vector_id": r.get("vector_id")}
    unknown = {r["item_id"] for r in pair} - set(gold)
    if unknown:
        warns.append(f"{len(unknown)} result item_ids have no gold label and are ignored, e.g. {sorted(unknown)[:3]}.")
    pilot = load_ids(a.pilot_ids)
    if not pilot:
        warns.append("No --pilot-ids: 'heldout' = all items, so headline numbers include the calibration items.")
    elif pilot - set(gold):
        warns.append(f"{len(pilot - set(gold))} pilot ids not in gold (id format mismatch?).")
    all_items = sorted(gold)
    held = [i for i in all_items if i not in pilot]
    dev = [i for i in all_items if i in pilot]
    seeds = defaultdict(set)
    for r in pair:
        seeds[(r["arm"], r["model"])].add(r["seed"])
    S = max(len(s) for s in seeds.values())
    if not any(r.get("valid") is not None for r in pair):
        warns.append("No validity flag logged: IMR is not computed.")
    notary_arms = set(plan["notary_arms"])
    for r in pair:
        if r["arm"] in notary_arms and isinstance(r.get("judge_votes"), dict):
            fams = {judge_family(k) for k in r["judge_votes"]}
            if r["arm"] == "A4n" and fams & {"claude", "openai", "mistral"}:
                warns.append("A4n's N5 quorum contains frontier judges: H5 is 'open-weight generator + "
                             "frontier-judge Notary', not an open-weight system.")
                break
    rng = np.random.default_rng(a.rng_seed)
    res = {"meta": {"n_records": len(pair), "n_vector_records": len(vec), "n_pilot_ids": len(pilot),
                    "B": a.B, "results": a.results, "gold": a.gold}, "splits": {}, "warnings": warns}
    for split, items in (("heldout", held), ("pilot_dev", dev), ("all", all_items)):
        if not items:
            continue
        print(f"[{split}] n={len(items)}", file=sys.stderr)
        bench = Bench(gold, items, S)
        cfgs = build_cfgs(bench, pair)
        add_derived(bench, cfgs)
        datas = {n: cfg_data(bench, c) for n, c in cfgs.items()}
        sres = {"n_items": len(items), "category_counts": dict(Counter(gold[i]["category"] for i in items)),
                "point": {n: all_metrics(d) for n, d in datas.items()},
                "completeness": completeness(bench, cfgs)}
        if split == "heldout":
            print("  bootstrap ...", file=sys.stderr)
            boots = bootstrap(datas, bench.cat, all_metrics, METRIC_KEYS, a.B, rng)
            sres["ci"] = {n: {k: ci(v) for k, v in b.items()} for n, b in boots.items()}
            vdatas, vboots = {}, {}
            if vec:
                pilot_vecs = {str(gold[i].get("vector_id")) for i in dev if gold[i].get("vector_id")}
                vdatas, derived, vectors, vg = vector_data(vec, gold, pilot_vecs)
                if derived:
                    warns.append("Vector-level gold_uncovered not logged; derived heuristically from the gold file.")
                vboots = bootstrap(vdatas, vg, vec_metrics, VEC_KEYS, a.B, rng) if vdatas else {}
                sres["vector"] = {"n_uncovered": int((vg == 1).sum()), "n_covered": int((vg == 0).sum()),
                                  "derived_gold": derived,
                                  "point": {n: vec_metrics(d) for n, d in vdatas.items()},
                                  "ci": {n: {k: ci(v) for k, v in b.items()} for n, b in vboots.items()}}
                if (vg == 0).sum() == 0:
                    warns.append("Vector-level UVR has no covered (negative) vectors: it is recall, not F1.")
            sres["tests"] = run_tests(cfgs, datas, vdatas, boots, vboots, plan, a.B, rng)
            cert = [n for n, c in cfgs.items() if np.isfinite(c.notary_pass).any()]
            sres["selective"] = selective_section(bench, cfgs, cert, a.B_selective, rng)
            nt = [n for n, c in cfgs.items() if c.arm in notary_arms]
            sres["notary_audit"] = {n: notary_audit(bench, cfgs[n]) for n in nt}
            sres["quorum_audit"] = {n: quorum_audit(bench, cfgs[n], plan["self_judges"].get(cfgs[n].arm, []))
                                    for n in nt}
            sres["n6_audit"] = {n: n6_audit(bench, cfgs[n], plan["source_url_patterns"]) for n in nt}
        res["splits"][split] = sres
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "p5_validity.json"), "w") as fh:
        json.dump(_clean(res), fh, indent=1)
    write_report(res, os.path.join(a.out, "p5_validity_report.md"))
    print(f"wrote {a.out}/p5_validity.json and {a.out}/p5_validity_report.md")
    return res


def load_corpus(path):
    if not path:
        return {}
    with open(path) as fh:
        obj = json.load(fh)
    if isinstance(obj, dict):
        lst = next((obj[k] for k in ("controls", "vectors", "items", "data") if isinstance(obj.get(k), list)), None)
        if lst is None:
            lst = [dict(v, id=v.get("id", k)) if isinstance(v, dict) else {"id": k, "text": v} for k, v in obj.items()]
        obj = lst
    out = {}
    for x in obj:
        if not isinstance(x, dict):
            continue
        f = _flat(x)
        i = _pick(f, ["control_id", "vector_id", "id", "code"])
        if i is None:
            continue
        parts = [f[k] for k in ("title", "name", "text", "description", "statement", "requirement", "summary")
                 if isinstance(f.get(k), str)]
        out[str(i)] = " | ".join(dict.fromkeys(parts))[:3000]
    return out


def allocate(n, sizes):
    alloc = {k: 0 for k in sizes}
    left = n
    while left > 0:
        avail = sorted((k for k in sizes if alloc[k] < sizes[k]), key=lambda k: alloc[k])
        if not avail:
            break
        for k in avail:
            if left == 0:
                break
            alloc[k] += 1
            left -= 1
    return alloc


def cmd_audit_sample(a):
    rng = random.Random(a.seed)
    if a.source == "gold":
        gold = load_gold(a.gold)
        pilot = load_ids(a.pilot_ids)
        pool = [{"item_id": g["item_id"], "control_id": g.get("control_id"), "vector_id": g.get("vector_id"),
                 "ref": g["gold"], "stratum": g["category"]}
                for g in gold.values() if g["item_id"] not in pilot]
    else:
        recs, _ = load_records(a.results)
        seen, pool = set(), []
        for r in recs:
            lab = norm_label(r.get("pred"))
            key = (r.get("control_id"), r.get("vector_id"))
            if r["level"] != "pair" or lab is None or None in key or key in seen or (a.arm and r["arm"] != a.arm):
                continue
            seen.add(key)
            pool.append({"item_id": r["item_id"], "control_id": key[0], "vector_id": key[1],
                         "ref": lab, "stratum": SHORT[lab]})
    if not pool:
        sys.exit("Empty sampling pool: check --gold / --results and field names.")
    strata = defaultdict(list)
    for x in pool:
        strata[x["stratum"]].append(x)
    alloc = allocate(a.n, {k: len(v) for k, v in strata.items()})
    picked = [x for k, m in alloc.items() for x in rng.sample(strata[k], m)]
    rng.shuffle(picked)
    ctl, vct = load_corpus(a.controls), load_corpus(a.vectors)
    os.makedirs(a.out, exist_ok=True)
    sheet, key = os.path.join(a.out, "blind_sheet.csv"), os.path.join(a.out, "blind_key.csv")
    with open(sheet, "w", newline="") as fs, open(key, "w", newline="") as fk:
        ws, wk = csv.writer(fs), csv.writer(fk)
        ws.writerow(["row_id", "control_id", "control_text", "vector_id", "vector_text",
                     "your_label (D/P/U/B)", "confidence (1-3)", "notes"])
        wk.writerow(["row_id", "item_id", "stratum", "reference_label"])
        for x in picked:
            rid = secrets.token_hex(4)
            ws.writerow([rid, x["control_id"], ctl.get(str(x["control_id"]), ""), x["vector_id"],
                         vct.get(str(x["vector_id"]), ""), "", "", ""])
            wk.writerow([rid, x["item_id"], x["stratum"], SHORT[x["ref"]]])
    print(f"{len(picked)} rows -> {sheet} (label this) and {key} (do NOT open until scored). "
          f"Allocation: {dict(alloc)}")


def cmd_audit_score(a):
    with open(a.key) as fh:
        key = {r["row_id"]: r for r in csv.DictReader(fh)}
    H, R, rows = [], [], []
    with open(a.sheet) as fh:
        for r in csv.DictReader(fh):
            lab_col = next((c for c in r if c and c.startswith("your_label")), None)
            h = norm_label(r.get(lab_col)) if lab_col else None
            k = key.get(r["row_id"])
            ref = norm_label(k["reference_label"]) if k else None
            if h is None or ref is None:
                continue
            H.append(h)
            R.append(ref)
            rows.append((r, k))
    if not H:
        sys.exit("No labelled rows (fill 'your_label' with D/P/U/B).")
    H, R = np.array(H), np.array(R)
    kap, po = cohen_kappa(R, H, 4)
    kr, pr = cohen_kappa((R != U).astype(int), (H != U).astype(int), 2)
    out = {"n": len(H), "kappa_4class": kap, "agreement_4class": po,
           "kappa_relation_vs_unrelated": kr, "agreement_relation": pr,
           "confusion_ref_rows_x_human_cols": np.array([[int(((R == i) & (H == j)).sum()) for j in range(4)]
                                                         for i in range(4)]).tolist(),
           "by_reference_label": {}, "by_stratum": {}}
    for lab in range(4):
        m = R == lab
        if m.any():
            k = int((H[m] == lab).sum())
            out["by_reference_label"][SHORT[lab]] = {"n": int(m.sum()), "human_agrees": k,
                                                     "rate": k / m.sum(), "wilson95": wilson(k, int(m.sum()))}
    for st in sorted({k["stratum"] for _, k in rows}):
        m = np.array([k["stratum"] == st for _, k in rows])
        k = int((H[m] == R[m]).sum())
        out["by_stratum"][st] = {"n": int(m.sum()), "agree": k, "wilson95": wilson(k, int(m.sum()))}
    dis = os.path.join(os.path.dirname(os.path.abspath(a.sheet)), "disagreements.csv")
    with open(dis, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["row_id", "item_id", "stratum", "control_id", "vector_id", "reference", "human", "notes"])
        for (r, k), h, ref in zip(rows, H, R):
            if h != ref:
                w.writerow([r["row_id"], k["item_id"], k["stratum"], r["control_id"], r["vector_id"],
                            SHORT[ref], SHORT[h], r.get("notes", "")])
    print(json.dumps(_clean(out), indent=1))
    print(f"disagreements -> {dis} (adjudicate; report results on original and adjudicated labels)")
    return out


def cmd_recall(a):
    gold = load_gold(a.gold)
    with open(a.ranking) as fh:
        rk = json.load(fh)
    if isinstance(rk, list):
        rk = {str(_pick(_flat(x), ["vector_id", "vector"])): _pick(_flat(x), ["ranked", "controls", "candidates", "ranking"]) or []
              for x in rk}
    rk = {str(k): [str(_pick(c, ["control_id", "id"])) if isinstance(c, dict) else str(c) for c in v]
          for k, v in rk.items()}
    pairs = [g for g in gold.values() if g["gold"] in REL and g.get("control_id") and g.get("vector_id")]
    if not pairs:
        sys.exit("No gold related pairs with control_id and vector_id.")
    ranks = []
    for g in pairs:
        lst = rk.get(str(g["vector_id"]), [])
        ranks.append(lst.index(str(g["control_id"])) + 1 if str(g["control_id"]) in lst else math.inf)
    ranks = np.array(ranks, float)
    cats = np.array([g["category"] for g in pairs])
    out = {"n_related_pairs": len(pairs), "recall_at_k": {}, "by_category_at_k": {}, "misses_at_k": []}
    for k in a.k:
        hit = int((ranks <= k).sum())
        out["recall_at_k"][k] = {"recall": hit / len(pairs), "wilson95": wilson(hit, len(pairs))}
    for c in sorted(set(cats)):
        m = cats == c
        out["by_category_at_k"][c] = {"n": int(m.sum()), "recall": float((ranks[m] <= a.at).mean())}
    out["misses_at_k"] = [{"item_id": g["item_id"], "control_id": g["control_id"], "vector_id": g["vector_id"],
                           "rank": None if math.isinf(r) else int(r)} for g, r in zip(pairs, ranks) if r > a.at]
    print(json.dumps(_clean(out), indent=1))
    print("Caveat: if gold pairs were proposed with this retriever (or one like it), recall is optimistic.")
    return out


# --------------------------------------------------------------------------- selftest
def _synth(root, seed=7):
    """Synthetic data shaped like the dossier: 120 items, 3 seeds, A0-A4, notary logs."""
    rng = random.Random(seed)
    ctrls = [f"SL5-{f}-{k}" for f in ("AC", "PE", "SC", "SR", "PS", "CM", "IA", "AU", "SI", "MP", "IR", "CP")
             for k in range(1, 6)]
    vecs = [f"RAND-{i:02d}" for i in range(1, 39)]
    gold = []

    def add(prefix, cat, n, labf, accf=None):
        for k in range(n):
            g = {"item_id": f"{prefix}-{k:03d}", "category": cat, "gold_label": LABELS[labf(k)],
                 "control_id": rng.choice(ctrls), "vector_id": rng.choice(vecs)}
            if accf:
                g["gold_accept"] = [LABELS[x] for x in accf(k)]
            gold.append(g)

    add("VL", LINKCAT, 60, lambda k: P if k % 3 == 0 else D)
    add("UG", GAP, 25, lambda k: U, lambda k: [U, P])
    add("PT", TRAP, 20, lambda k: U)
    add("SB", BYP, 15, lambda k: B)
    pilot = []
    for p, n in (("VL", 8), ("UG", 4), ("PT", 4), ("SB", 4)):
        pilot += [g["item_id"] for g in gold if g["item_id"].startswith(p)][:n]
    os.makedirs(os.path.join(root, "results", "raw"), exist_ok=True)
    with open(os.path.join(root, "gold.json"), "w") as fh:
        json.dump({"items": gold}, fh)
    with open(os.path.join(root, "pilot_ids.txt"), "w") as fh:
        fh.write("\n".join(pilot))

    def draw(g, p_ok, flip, p_byp):
        cat, gl = g["category"], LABELS.index(g["gold_label"])
        if cat == BYP:
            return B if rng.random() < p_byp else rng.choice([D, P, U])
        if rng.random() < p_ok:
            return P if (cat == GAP and rng.random() < 0.4) else gl
        if cat == LINKCAT:
            return B if rng.random() < flip else (U if rng.random() < 0.6 else (P if gl == D else D))
        if cat == TRAP:
            return rng.choice([P, D, B])
        return D

    def accept(g):
        return {LABELS.index(x) for x in g.get("gold_accept", [g["gold_label"]])}

    def notary(pre, g):
        right, cat = pre in accept(g), g["category"]
        if pre == U:
            return None, None, None, None
        if not right and cat == TRAP:
            return False, "N3", None, None
        if rng.random() < (0.04 if right else 0.15):
            return False, rng.choice(["N1", "N2", "N4"]), None, None
        if right and pre == B and rng.random() < 0.15:
            return False, "N3", None, None  # cross-stream bypass blocked by N3
        p_self = 0.93 if right else (0.85 if (pre == B and cat == LINKCAT) else 0.45)
        votes = {"gpt-4.1": rng.random() < p_self, "mistral-large-latest": rng.random() < p_self,
                 "claude-sonnet": rng.random() < (0.85 if right else 0.3)}
        if sum(votes.values()) < 2:
            return False, "N5", votes, None
        urls = None
        if pre == B:
            urls = (["https://www.rand.org/pubs/research_reports/RRA2849-1.html"] if rng.random() < 0.35
                    else ["https://attack.mitre.org/techniques/T1195/"])
            if rng.random() > 0.93:
                return False, "N6", votes, urls
        return True, None, votes, urls

    arms = [("A0", "gpt-4.1", .74, .05, .25), ("A0", "mistral-large-latest", .68, .05, .25),
            ("A1", "gpt-4.1", .72, .15, .35), ("A1", "mistral-large-latest", .66, .15, .35),
            ("A2", "gpt-4.1+mistral-large-latest", .66, .45, .5), ("A3", "gpt-4.1+mistral-large-latest", .66, .45, .5),
            ("A4u", "Qwen3-30B-A3B", .58, .1, .3), ("A4n", "Qwen3-30B-A3B", .58, .1, .3),
            ("A4u", "Llama-3.3-70B", .6, .1, .3), ("A4n", "Llama-3.3-70B", .6, .1, .3)]
    unc = {g["vector_id"] for g in gold if g["category"] == GAP}
    with open(os.path.join(root, "results", "raw", "gold_runs.jsonl"), "w") as fh:
        for arm, model, p_ok, flip, p_byp in arms:
            for seed in range(3):
                for g in gold:
                    pre = draw(g, p_ok, flip, p_byp)
                    rec = {"item_id": g["item_id"], "arm": arm, "model": model, "seed": seed}
                    if arm in ("A3", "A4n"):
                        ok, stage, votes, urls = notary(pre, g)
                        rec.update(pre_pred=LABELS[pre], notary_pass=ok, fail_stage=stage, judge_votes=votes,
                                   n6_urls=urls, final_relation=LABELS[pre if ok is not False else U], valid=True,
                                   bypass_class=rng.choice(["B1", "B2", "B3", "B4", "B5", "B6", "B7"]) if pre == B else None)
                        rep = ok is True and rng.random() < 0.2
                        rec.update(repaired=rep, first_pred=LABELS[rng.choice(REL)] if rep else LABELS[pre],
                                   first_pass=False if rep else ok)
                    else:
                        rec.update(final_relation=LABELS[pre], valid=rng.random() < 0.93)
                        if arm == "A2" and pre in REL:
                            wrong_trap = pre not in accept(g) and g["category"] == TRAP
                            rec["mech_pass"] = not wrong_trap and rng.random() > 0.06
                    fh.write(json.dumps(rec) + "\n")
                for v in vecs:
                    gu = v in unc
                    bias = 0.3 if arm in ("A3", "A4n") else 0.1
                    pu = (rng.random() < 0.75) if gu else (rng.random() < bias)
                    fh.write(json.dumps({"level": "vector", "vector_id": v, "arm": arm, "model": model,
                                         "seed": seed, "pred_uncovered": pu, "gold_uncovered": gu}) + "\n")
    ranking = {}
    for v in vecs:
        order = ctrls[:]
        rng.shuffle(order)
        for g in gold:
            if g["vector_id"] == v and LABELS.index(g["gold_label"]) in REL:
                order.remove(g["control_id"])
                order.insert(min(int(rng.expovariate(0.25)), 20), g["control_id"])
        ranking[v] = order
    with open(os.path.join(root, "ranking.json"), "w") as fh:
        json.dump(ranking, fh)
    return gold


def cmd_selftest(a):
    root = tempfile.mkdtemp(prefix="p5_selftest_")
    _synth(root)
    ns = argparse.Namespace(results=[os.path.join(root, "results", "raw")], gold=os.path.join(root, "gold.json"),
                            pilot_ids=os.path.join(root, "pilot_ids.txt"), out=os.path.join(root, "out"),
                            B=a.B, B_selective=max(200, a.B // 5), rng_seed=0, plan=None)
    res = cmd_analyze(ns)
    h = res["splits"]["heldout"]
    assert h["n_items"] == 100, h["n_items"]
    assert all(v["missing"] == 0 for v in res["splits"]["all"]["completeness"].values())
    assert any(r["verdict"] for r in h["tests"])
    cmd_recall(argparse.Namespace(gold=ns.gold, ranking=os.path.join(root, "ranking.json"),
                                  k=[1, 3, 5, 8, 12, 20], at=8))
    cmd_audit_sample(argparse.Namespace(source="gold", gold=ns.gold, pilot_ids=ns.pilot_ids, results=None, arm=None,
                                        controls=None, vectors=None, n=40, seed=1, out=os.path.join(root, "audit")))
    # simulate a careful human: agrees with gold 85% of the time
    sheet, key = os.path.join(root, "audit", "blind_sheet.csv"), os.path.join(root, "audit", "blind_key.csv")
    with open(key) as fh:
        ref = {r["row_id"]: r["reference_label"] for r in csv.DictReader(fh)}
    with open(sheet) as fh:
        rows = list(csv.DictReader(fh))
    rr = random.Random(3)
    for r in rows:
        r["your_label (D/P/U/B)"] = ref[r["row_id"]] if rr.random() < 0.85 else rr.choice(SHORT)
    with open(sheet, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    sc = cmd_audit_score(argparse.Namespace(sheet=sheet, key=key))
    assert sc["n"] == 40
    print(f"\nSELFTEST OK - outputs in {root}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("analyze")
    p.add_argument("--results", nargs="+", required=True, help="results/raw dir(s) or files (.json/.jsonl)")
    p.add_argument("--gold", required=True)
    p.add_argument("--pilot-ids", help="the 20 calibration item ids (txt, one per line, or JSON list)")
    p.add_argument("--plan", help="JSON overriding DEFAULT_PLAN keys (tests, alpha, self_judges, ...)")
    p.add_argument("--out", default="p5_out")
    p.add_argument("--B", type=int, default=10000, help="bootstrap and MC permutation resamples")
    p.add_argument("--B-selective", type=int, default=2000)
    p.add_argument("--rng-seed", type=int, default=20261206)
    p.set_defaults(fn=cmd_analyze)
    p = sp.add_parser("audit-sample")
    p.add_argument("--source", choices=["gold", "matrix"], default="gold")
    p.add_argument("--gold")
    p.add_argument("--pilot-ids")
    p.add_argument("--results", nargs="+", help="for --source matrix")
    p.add_argument("--arm", help="for --source matrix: only this arm")
    p.add_argument("--controls")
    p.add_argument("--vectors")
    p.add_argument("--n", type=int, default=40)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--out", default="audit")
    p.set_defaults(fn=cmd_audit_sample)
    p = sp.add_parser("audit-score")
    p.add_argument("--sheet", required=True)
    p.add_argument("--key", required=True)
    p.set_defaults(fn=cmd_audit_score)
    p = sp.add_parser("recall")
    p.add_argument("--gold", required=True)
    p.add_argument("--ranking", required=True, help='{"RAND-01": ["SL5-..", ...], ...} stage-1 ranking per vector')
    p.add_argument("--k", type=int, nargs="+", default=[1, 3, 5, 8, 12, 16, 20])
    p.add_argument("--at", type=int, default=8)
    p.set_defaults(fn=cmd_recall)
    p = sp.add_parser("selftest")
    p.add_argument("--B", type=int, default=400)
    p.set_defaults(fn=cmd_selftest)
    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()

