"""Generate 4 publication-grade 300-DPI figures for SL5-RedTeam."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[1]
PAPER_DATA = ROOT_DIR / "paper_package" / "data" / "paper_metrics.json"
FIG_DIR = ROOT_DIR / "paper_package" / "figures"

# Okabe-Ito colorblind-safe palette
OI = {
    "blue": "#0072B2",
    "orange": "#E69F00",
    "vermilion": "#D55E00",
    "green": "#009E73",
    "purple": "#CC79A7",
    "sky": "#56B4E9",
    "yellow": "#F0E442",
    "black": "#222222",
    "gray": "#777777",
    "light_gray": "#F2F3F5",
}

plt.rcParams.update(
    {
        "font.family": "DejaVu Serif",
        "font.size": 9.5,
        "axes.titlesize": 11,
        "axes.titleweight": "bold",
        "axes.labelsize": 9.5,
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "legend.fontsize": 8.5,
        "figure.dpi": 300,
        "savefig.dpi": 300,
        "axes.spines.top": False,
        "axes.spines.right": False,
    }
)


def _draw_box(
    ax: Any,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    subtitle: str,
    fc: str,
    ec: str,
    title_color: str = "#111111",
    fontsize: float = 8.5,
) -> None:
    box = mpatches.FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.004,rounding_size=0.018",
        facecolor=fc,
        edgecolor=ec,
        linewidth=1.5,
    )
    ax.add_patch(box)
    ax.text(
        x + w / 2,
        y + h * 0.66,
        title,
        ha="center",
        va="center",
        fontsize=fontsize,
        fontweight="bold",
        color=title_color,
    )
    ax.text(
        x + w / 2,
        y + h * 0.28,
        subtitle,
        ha="center",
        va="center",
        fontsize=fontsize - 1.2,
        color="#333333",
    )


def make_fig1() -> Path:
    fig, ax = plt.subplots(figsize=(11.5, 4.8))
    ax.set_xlim(0, 1.0)
    ax.set_ylim(0, 1.0)
    ax.axis("off")

    ax.text(
        0.5,
        0.955,
        "SL5-RedTeam Pipeline: Adversarial Seam Synthesis & 6-Stage Mechanical Notary (N1–N6 + N6b)",
        ha="center",
        va="center",
        fontsize=12,
        fontweight="bold",
        color=OI["black"],
    )

    # Top row: Corpora -> A0 Architect -> A2 Red-Team -> Notary Funnel
    _draw_box(ax, 0.015, 0.65, 0.16, 0.21, "Frozen Corpora", "SL5 v0.1.4 (60 ctrls)\nRAND (38 vectors)", "#EBF3FA", OI["blue"])
    _draw_box(ax, 0.215, 0.65, 0.17, 0.21, "A0 / Architect", "GPT-4.1 / Qwen3\n4-class claim + quotes", "#FDF3E1", OI["orange"])
    _draw_box(ax, 0.425, 0.65, 0.19, 0.21, "A2 Red-Team Critic", "Mistral Large\nB1–B7 bypass trees", "#FCEAE3", OI["vermilion"])
    _draw_box(ax, 0.655, 0.65, 0.16, 0.21, "1-Turn Repair", "Structured N1–N6\nerror receipts", "#F5ECF3", OI["purple"])
    _draw_box(ax, 0.845, 0.65, 0.14, 0.21, "Certified Output", "Accepted matrix &\nWhite Circle (150/150)", "#E6F5F0", OI["green"])

    # Arrows top row
    arrow_kw = dict(arrowstyle="-|>,head_length=0.5,head_width=0.3", color="#333333", lw=1.4)
    ax.annotate("", xy=(0.212, 0.755), xytext=(0.178, 0.755), arrowprops=arrow_kw)
    ax.annotate("", xy=(0.422, 0.755), xytext=(0.388, 0.755), arrowprops=arrow_kw)
    ax.annotate("", xy=(0.842, 0.755), xytext=(0.818, 0.755), arrowprops=arrow_kw)

    # Notary dashed container
    notary_frame = mpatches.FancyBboxPatch(
        (0.015, 0.08),
        0.97,
        0.46,
        boxstyle="round,pad=0.01,rounding_size=0.02",
        facecolor="#F9FAFB",
        edgecolor=OI["blue"],
        linewidth=1.5,
        linestyle="--",
    )
    ax.add_patch(notary_frame)
    ax.text(
        0.03,
        0.51,
        "Mechanical Notary Verification Layer (Deterministic N1–N4  |  Semantic Quorum N5  |  Precedent N6 + N6b)",
        ha="left",
        va="center",
        fontsize=9.2,
        fontweight="bold",
        color=OI["blue"],
    )

    stages = [
        ("N1: Schema", "Canonical IDs\n4-class enum", "#EBF3FA", OI["blue"]),
        ("N2: Grounding", "Per-control quote\nLevenshtein ≥0.92", "#EBF3FA", OI["blue"]),
        ("N3: Streams", "Trust-boundary &\nstream physics", "#EBF3FA", OI["blue"]),
        ("N4: Tree DAG", "≥2 steps, B1–B7\nlocal-pass/fail", "#EBF3FA", OI["blue"]),
        ("N5: Quorum", "3-family ≥2/3\nClaude+GPT+Mistral", "#FDF3E1", OI["orange"]),
        ("N6 + N6b", "Tavily cache &\nGPT-4.1-mini audit", "#FCEAE3", OI["vermilion"]),
    ]
    sw = 0.132
    gap = 0.027
    start_x = 0.032
    for i, (t, sub, fc, ec) in enumerate(stages):
        sx = start_x + i * (sw + gap)
        _draw_box(ax, sx, 0.14, sw, 0.30, t, sub, fc, ec, fontsize=8.3)
        if i < len(stages) - 1:
            ax.annotate("", xy=(sx + sw + gap - 0.002, 0.29), xytext=(sx + sw + 0.002, 0.29), arrowprops=arrow_kw)

    # Vertical connections from Red-Team -> N1..N6 -> Repair / Certified
    ax.annotate("", xy=(0.52, 0.545), xytext=(0.52, 0.648), arrowprops=arrow_kw)
    ax.annotate(
        "",
        xy=(0.735, 0.648),
        xytext=(0.735, 0.545),
        arrowprops=dict(arrowstyle="-|>,head_length=0.5,head_width=0.3", color=OI["purple"], lw=1.4),
    )
    ax.text(0.745, 0.595, "Reject\n(1 retry)", fontsize=7.6, color=OI["purple"], va="center")
    ax.annotate(
        "",
        xy=(0.915, 0.648),
        xytext=(0.915, 0.445),
        arrowprops=dict(arrowstyle="-|>,head_length=0.5,head_width=0.3", color=OI["green"], lw=1.5),
    )
    ax.text(0.923, 0.57, "Pass", fontsize=7.8, fontweight="bold", color=OI["green"], va="center")

    out = FIG_DIR / "fig1_notary_architecture.png"
    fig.savefig(out, bbox_inches="tight", pad_inches=0.08, facecolor="white")
    plt.close(fig)
    return out


def make_fig2(metrics: dict[str, Any]) -> Path:
    pt = metrics["heldout_point"]
    ci95 = metrics["heldout_ci95"]

    order = [
        ("A0|gpt-4.1", "A0\n(GPT-4.1)"),
        ("A1|gpt-4.1", "A1\n(+Tax)"),
        ("A2|gpt-4.1+mistral-large-latest", "A2\n(RedTeam)"),
        ("A2+mechN1-4|gpt-4.1+mistral-large-latest", "A2+\nN1-4"),
        ("A3|gpt-4.1+mistral-large-latest+Notary", "A3\n(Notary)"),
        ("A4u|Qwen/Qwen3-30B-A3B-Instruct-2507", "A4u\n(Qwen3)"),
        ("A4n|Qwen/Qwen3-30B-A3B-Instruct-2507", "A4n\n(+Notary)"),
    ]
    order = [(k, lbl) for k, lbl in order if k in pt]
    labels = [lbl for _, lbl in order]
    x = np.arange(len(order))

    def _vals_errs(metric_key: str) -> tuple[list[float], np.ndarray]:
        vals, lo_err, hi_err = [], [], []
        for k, _ in order:
            v = pt[k].get(metric_key)
            v = 0.0 if v is None else float(v)
            c = ci95.get(k, {}).get(metric_key) or [v, v]
            lo = v if c[0] is None else float(c[0])
            hi = v if c[1] is None else float(c[1])
            vals.append(v)
            lo_err.append(max(0.0, v - lo))
            hi_err.append(max(0.0, hi - v))
        return vals, np.array([lo_err, hi_err])

    fig, axes = plt.subplots(1, 3, figsize=(14.2, 4.5), sharey=True)
    w = 0.34

    # Panel (a): Accuracy & Link F1
    v_acc, e_acc = _vals_errs("acc")
    v_lf1, e_lf1 = _vals_errs("link_f1")
    axes[0].bar(x - w / 2, v_acc, w, yerr=e_acc, capsize=2.5, label="4-Class Accuracy", color=OI["blue"], alpha=0.9, error_kw={"lw": 0.9})
    axes[0].bar(x + w / 2, v_lf1, w, yerr=e_lf1, capsize=2.5, label="Link F1 (D+P)", color=OI["sky"], alpha=0.9, error_kw={"lw": 0.9})
    axes[0].set_title("(a) Accuracy & Link F1 (Held-Out n=100)")
    axes[0].set_ylabel("Score (95% Item-Cluster Bootstrap CI)")
    axes[0].legend(frameon=False, loc="upper right")

    # Panel (b): PTR vs IMR
    v_ptr, e_ptr = _vals_errs("ptr")
    v_imr, e_imr = _vals_errs("imr")
    axes[1].bar(x - w / 2, v_ptr, w, yerr=e_ptr, capsize=2.5, label="Plausible Trap Rej. (PTR ↑)", color=OI["green"], alpha=0.9, error_kw={"lw": 0.9})
    axes[1].bar(x + w / 2, v_imr, w, yerr=e_imr, capsize=2.5, label="Invalid Mapping Rate (IMR ↓)", color=OI["vermilion"], alpha=0.9, error_kw={"lw": 0.9})
    axes[1].set_title("(b) Trust-Boundary Safety: PTR vs. IMR")
    axes[1].legend(frameon=False, loc="upper left", fontsize=8.0)
    # Annotate A3 IMR = 0.010 (-88%)
    a3_idx = [k for k, _ in order].index("A3|gpt-4.1+mistral-large-latest+Notary")
    axes[1].annotate("0.010\n(-88%)", xy=(a3_idx + w / 2, v_imr[a3_idx] + 0.035), xytext=(a3_idx + w / 2, 0.25),
                     ha="center", fontsize=7.5, fontweight="bold", color=OI["vermilion"],
                     bbox=dict(boxstyle="round,pad=0.18", facecolor="white", edgecolor=OI["vermilion"], alpha=0.92),
                     arrowprops=dict(arrowstyle="->", color=OI["vermilion"], lw=0.9))

    # Panel (c): BDR vs Bypass Precision & Link->Bypass Flip Rate
    w3 = 0.26
    v_bdr, e_bdr = _vals_errs("bdr")
    v_bp, e_bp = _vals_errs("bypass_p")
    v_flip, e_flip = _vals_errs("flip_link_to_bypass")
    axes[2].bar(x - w3, v_bdr, w3, yerr=e_bdr, capsize=2, label="Bypass Recall (BDR)", color=OI["orange"], alpha=0.9, error_kw={"lw": 0.8})
    axes[2].bar(x, v_bp, w3, yerr=e_bp, capsize=2, label="Bypass Precision", color=OI["purple"], alpha=0.9, error_kw={"lw": 0.8})
    axes[2].bar(x + w3, v_flip, w3, yerr=e_flip, capsize=2, label="Link→Bypass Flip Rate", color=OI["gray"], alpha=0.85, error_kw={"lw": 0.8})
    axes[2].set_title("(c) Bypass Discovery vs. Over-Flipping")
    axes[2].legend(frameon=False, loc="upper right", fontsize=7.8)

    for ax in axes:
        ax.set_xticks(x)
        ax.set_xticklabels(labels, fontsize=7.6)
        ax.set_xlim(-0.58, len(order) - 0.42)
        ax.set_ylim(0, 1.20)
        ax.grid(axis="y", linestyle=":", alpha=0.45)

    fig.suptitle("Held-Out Benchmark Performance (n = 100 items × 3 seeds; Original Reference Labels)", fontsize=12, fontweight="bold", y=1.02)
    fig.tight_layout(w_pad=1.6)
    out = FIG_DIR / "fig2_heldout_arms.png"
    fig.savefig(out, bbox_inches="tight", pad_inches=0.08, facecolor="white")
    plt.close(fig)
    return out


def make_fig3(metrics: dict[str, Any]) -> Path:
    fig = plt.figure(figsize=(12.2, 4.8))
    gs = fig.add_gridspec(2, 2, width_ratios=[1.15, 1.0], hspace=0.45, wspace=0.28)
    ax_left = fig.add_subplot(gs[:, 0])
    ax_rt = fig.add_subplot(gs[0, 1])
    ax_rb = fig.add_subplot(gs[1, 1])

    # Panel (a): Claim-level Notary stage rejections across A3 and A4n
    stages = ["N1", "N2", "N3", "N4", "N5", "N6"]
    a3_fs = metrics["notary_audit"]["A3|gpt-4.1+mistral-large-latest+Notary"]["by_fail_stage"]
    a4_fs = metrics["notary_audit"]["A4n|Qwen/Qwen3-30B-A3B-Instruct-2507"]["by_fail_stage"]

    wrong_a3 = [a3_fs.get(s, {}).get("rejected_wrong_claims", 0) for s in stages]
    right_a3 = [a3_fs.get(s, {}).get("rejected_right_claims", 0) for s in stages]
    wrong_a4 = [a4_fs.get(s, {}).get("rejected_wrong_claims", 0) for s in stages]
    right_a4 = [a4_fs.get(s, {}).get("rejected_right_claims", 0) for s in stages]

    x = np.arange(len(stages))
    w = 0.20
    ax_left.bar(x - 1.5 * w, wrong_a3, w, label="A3: Wrong Rejected (TP)", color=OI["blue"])
    ax_left.bar(x - 0.5 * w, right_a3, w, label="A3: Right Rejected (FP)", color=OI["sky"], hatch="//", edgecolor="#222")
    ax_left.bar(x + 0.5 * w, wrong_a4, w, label="A4n: Wrong Rejected (TP)", color=OI["green"])
    ax_left.bar(x + 1.5 * w, right_a4, w, label="A4n: Right Rejected (FP)", color=OI["orange"], hatch="//", edgecolor="#222")
    ax_left.set_xticks(x)
    ax_left.set_xticklabels(stages)
    ax_left.set_ylabel("Rejected Claims (Held-Out n=100 × 3 Seeds)")
    ax_left.set_title("(a) Notary Stage Attrition: Wrong Catches vs. False Rejects")
    ax_left.set_ylim(0, 18.5)
    ax_left.legend(frameon=False, loc="upper right", fontsize=8)
    ax_left.grid(axis="y", linestyle=":", alpha=0.45)

    # Callout box placed cleanly over N4-N6 open region (no bar/legend overlap)
    ax_left.text(
        0.49,
        0.53,
        "Key Diagnostic:\n• N3 False Rejections: 0 (A3 & A4n)\n• A4n N3 Catches: 15 wrong, 0 right\n• A2+mechN1-4 Acc (0.530)\n  outperforms Full A3 (0.470)",
        transform=ax_left.transAxes,
        fontsize=7.7,
        bbox=dict(boxstyle="round,pad=0.4", facecolor="#F4F6F9", edgecolor=OI["blue"], alpha=0.95),
    )

    # Panel (b-top): N6b Precedent Entailment Audit (199 receipts)
    n6b = metrics["n6b_entailment"]
    gc = n6b["grade_counts"]
    tot = n6b["total_receipts"]
    cats_n6 = ["Tangential\nDomain Hit", "Source\nSelf-Citation", "Direct\nPrecedent"]
    vals_n6 = [gc.get("TANGENTIAL_DOMAIN_HIT", 0), gc.get("SOURCE_SELF_CITATION", 0), gc.get("DIRECT_PRECEDENT", 0)]
    cols_n6 = [OI["orange"], OI["vermilion"], OI["green"]]
    y_n6 = np.arange(len(cats_n6))
    bars = ax_rt.barh(y_n6, vals_n6, color=cols_n6, height=0.6)
    ax_rt.set_yticks(y_n6)
    ax_rt.set_yticklabels(cats_n6, fontsize=8.2)
    ax_rt.set_xlim(0, 242)
    ax_rt.set_xticks([0, 50, 100, 150, 200])
    ax_rt.set_title(f"(b1) N6b Precedent Entailment Audit (n={tot} Receipts)")
    ax_rt.grid(axis="x", linestyle=":", alpha=0.45)
    for bar, v in zip(bars, vals_n6):
        ax_rt.text(v + 4, bar.get_y() + bar.get_height() / 2, f"{v} ({100*v/tot:.2f}%)", va="center", fontsize=8.0, fontweight="bold")

    # Panel (b-bottom): Blind Human Audit per-stratum agreement (n=40)
    ba = metrics["blind_human_audit"]["by_stratum"]
    st_order = [("plausible_trap", "Plausible Trap"), ("verified_link", "Verified Link"), ("uncovered_gap", "Uncovered Gap"), ("systemic_bypass", "Systemic Bypass")]
    st_labels = [lbl for _, lbl in st_order]
    st_rates = [ba[k]["agree"] / ba[k]["n"] for k, _ in st_order]
    st_lo = [st_rates[i] - ba[k]["wilson95"][0] for i, (k, _) in enumerate(st_order)]
    st_hi = [ba[k]["wilson95"][1] - st_rates[i] for i, (k, _) in enumerate(st_order)]
    y_st = np.arange(len(st_order))
    st_cols = [OI["green"], OI["blue"], OI["sky"], OI["vermilion"]]
    ax_rb.barh(y_st, st_rates, xerr=[st_lo, st_hi], capsize=2.8, color=st_cols, height=0.58, error_kw={"lw": 0.95})
    ax_rb.set_yticks(y_st)
    ax_rb.set_yticklabels(st_labels, fontsize=8.2)
    ax_rb.set_xlim(0, 1.22)
    ax_rb.set_xticks([0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax_rb.set_xlabel("Human–Reference Agreement (Wilson 95% CI)")
    ax_rb.set_title("(b2) Blind Human Audit (n=40; 4-cls κ=0.119, bin κ=0.350)")
    ax_rb.grid(axis="x", linestyle=":", alpha=0.45)
    for i, r in enumerate(st_rates):
        ci_hi = r + st_hi[i]
        ax_rb.text(ci_hi + 0.035, i, f"{int(round(r*100))}%", va="center", ha="left", fontsize=8.0, fontweight="bold")

    out = FIG_DIR / "fig3_notary_funnel_and_audits.png"
    fig.savefig(out, bbox_inches="tight", pad_inches=0.08, facecolor="white")
    plt.close(fig)
    return out


def make_fig4(metrics: dict[str, Any]) -> Path:
    atlas = metrics["exploratory_full_matrix_atlas"]
    s1 = metrics["stage1_recall"]["recall_at_k"]["8"]
    r8 = s1["recall"]

    fams = sorted(atlas["by_sl5_family"].keys())
    cats_full = sorted(atlas["by_rand_category"].keys())
    short_cat = {
        "AI-Specific Attack Vectors": "AI-Specific",
        "Bypassing Primary Security System Altogether": "Bypass Primary",
        "Compromising Existing Credentials": "Credentials",
        "Human Intelligence": "HUMINT",
        "Nontrivial Access to Data or Networks": "Nontrivial Net/Data",
        "Running Unauthorized Code": "Unauth. Code",
        "Supply Chain Attacks": "Supply Chain",
        "Unauthorized Physical Access to Systems": "Physical Access",
        "Undermining the Access Control System Itself": "Undermine AC",
    }

    # Build 12 x 9 matrix of RESIDUAL_BYPASS counts (with D+P counts annotated)
    mat_byp = np.zeros((len(fams), len(cats_full)), dtype=int)
    mat_mit = np.zeros((len(fams), len(cats_full)), dtype=int)
    fxc = atlas.get("family_x_category", {})
    for i, fam in enumerate(fams):
        for j, cat in enumerate(cats_full):
            cell = fxc.get(fam, {}).get(cat, {})
            mat_byp[i, j] = int(cell.get("RESIDUAL_BYPASS", 0))
            mat_mit[i, j] = int(cell.get("DIRECT_MITIGATION", 0)) + int(cell.get("PARTIAL_MITIGATION", 0))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.2), gridspec_kw={"width_ratios": [1.55, 1.0]})

    im = ax1.imshow(mat_byp, cmap="YlOrRd", aspect="auto", vmin=0, vmax=max(1, mat_byp.max()))
    ax1.set_xticks(np.arange(len(cats_full)))
    ax1.set_xticklabels([short_cat.get(c, c) for c in cats_full], rotation=32, ha="right", fontsize=8.0)
    ax1.set_yticks(np.arange(len(fams)))
    ax1.set_yticklabels(fams, fontsize=8.5, fontweight="bold")
    ax1.set_xlabel("RAND Attack Vector Category (9 Categories)")
    ax1.set_ylabel("SL5 Control Family (12 Families)")
    ax1.set_title("(a) Exploratory 60×38 Top-8 Atlas: Bypass (B) / Mitigations (M)")
    for i in range(len(fams)):
        for j in range(len(cats_full)):
            b, m = mat_byp[i, j], mat_mit[i, j]
            if b > 0 or m > 0:
                txt_col = "white" if b >= mat_byp.max() * 0.55 else "#111111"
                ax1.text(j, i, f"{b}B/{m}M", ha="center", va="center", fontsize=6.8, color=txt_col, fontweight="bold" if b > 0 else "normal")
    cbar = fig.colorbar(im, ax=ax1, fraction=0.042, pad=0.02)
    cbar.set_label("Post-Quorum RESIDUAL_BYPASS Count", fontsize=8.2)

    # Panel (b): B1-B7 breakdown + relation totals annotation
    b_codes = ["B1", "B2", "B3", "B4", "B5", "B6", "B7"]
    b_names = {
        "B1": "B1 Dual-Use Opt.",
        "B2": "B2 Analog/Phys Seam",
        "B3": "B3 Black-Box Distill.",
        "B4": "B4 Stateless Split",
        "B5": "B5 Hysteresis/Ratchet",
        "B6": "B6 Coercive Crisis",
        "B7": "B7 Supply/Provenance",
    }
    btax = atlas["bypass_taxonomy_counts"]
    b_vals = [int(btax.get(bc, 0)) for bc in b_codes]
    y_b = np.arange(len(b_codes))
    bars = ax2.barh(y_b, b_vals, color=[OI["vermilion"] if v >= 15 else OI["blue"] for v in b_vals], height=0.62)
    ax2.set_yticks(y_b)
    ax2.set_yticklabels([b_names[bc] for bc in b_codes], fontsize=8.3)
    ax2.invert_yaxis()
    ax2.set_xlim(0, max(b_vals) * 1.25)
    ax2.set_xlabel("Post-Quorum RESIDUAL_BYPASS Count (Total = 107)")
    ax2.set_title("(b) Cross-Boundary Seam Breakdown (B1–B7)")
    ax2.grid(axis="x", linestyle=":", alpha=0.45)
    for bar, v in zip(bars, b_vals):
        ax2.text(v + 0.8, bar.get_y() + bar.get_height() / 2, str(v), va="center", fontsize=8.5, fontweight="bold")

    pq = atlas["post_quorum_relations"]
    note = (
        f"Exploratory Top-8 Candidate Atlas (304 / 2,280 pairs)\n"
        f"Post-Quorum (O+M+Q): {pq.get('DIRECT_MITIGATION',0)} DIRECT, {pq.get('PARTIAL_MITIGATION',0)} PARTIAL,\n"
        f"  {pq.get('RESIDUAL_BYPASS',0)} RESIDUAL_BYPASS, {pq.get('UNRELATED',0)} UNRELATED\n"
        f"Caveats: Stage-1 Recall@8 = {r8:.3f}; N6b direct precedent = 1.01%;\n"
        f"  O+M+Q quorum includes 2 generator-family seats."
    )
    ax2.text(
        0.0,
        -0.20,
        note,
        transform=ax2.transAxes,
        fontsize=7.3,
        va="top",
        ha="left",
        bbox=dict(boxstyle="round,pad=0.45", facecolor="#FFF8EB", edgecolor=OI["orange"], linewidth=1.1),
    )

    fig.tight_layout()
    out = FIG_DIR / "fig4_exploratory_atlas.png"
    fig.savefig(out, bbox_inches="tight", pad_inches=0.08, facecolor="white")
    plt.close(fig)
    return out


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    metrics = json.loads(PAPER_DATA.read_text(encoding="utf-8"))
    paths = [
        make_fig1(),
        make_fig2(metrics),
        make_fig3(metrics),
        make_fig4(metrics),
    ]
    report = []
    for p in paths:
        assert p.exists() and p.stat().st_size > 10_000, f"Invalid figure: {p}"
        with Image.open(p) as im:
            w, h = im.size
        report.append({"file": str(p.relative_to(ROOT_DIR)), "bytes": p.stat().st_size, "width": w, "height": h, "aspect": round(w / h, 2)})
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
