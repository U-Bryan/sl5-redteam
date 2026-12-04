"""Compile paper_package/PAPER.md + figures into publication-grade paper_package/PAPER.pdf via xelatex."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from pypdf import PdfReader

ROOT_DIR = Path(__file__).resolve().parents[1]
PKG_DIR = ROOT_DIR / "paper_package"
PAPER_MD = PKG_DIR / "PAPER.md"
PAPER_TEX = PKG_DIR / "PAPER.tex"
PAPER_PDF = PKG_DIR / "PAPER.pdf"

CITE_MAP = {
    "@nevo2024rand": "Nevo et al., 2024",
    "@thiergart2026sl5": "Thiergart et al., 2026",
    "@nist80053r5": "NIST SP 800-53r5, 2020",
    "@nist800161r1": "NIST SP 800-161r1, 2024",
    "@icd705": "ODNI ICD 705, 2010",
    "@young2014stpasec": "Young & Leveson, 2014",
    "@uzoatu2026notary": "Uzoatu, 2026",
    "@holm1979simple": "Holm, 1979",
    "@fleiss1971measuring": "Fleiss, 1971",
    "@cohen1960coefficient": "Cohen, 1960",
}


def _replace_citations(text: str) -> str:
    def _sub(m: re.Match[str]) -> str:
        inner = m.group(1)
        parts = [CITE_MAP.get(p.strip(), p.strip().lstrip("@")) for p in inner.split(";")]
        return "(" + "; ".join(parts) + ")"
    return re.sub(r"\[(@[^\]]+)\]", _sub, text)


def _escape_tex_plain(s: str) -> str:
    s = s.replace("\\", r"\textbackslash{}")
    for ch, rep in (
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
        ("~", r"\textasciitilde{}"),
        ("^", r"\textasciicircum{}"),
    ):
        s = s.replace(ch, rep)
    s = s.replace("->", r"$\rightarrow$")
    s = s.replace("≥", r"$\ge$")
    s = s.replace("≤", r"$\le$")
    s = s.replace("×", r"$\times$")
    s = s.replace("Δ", r"$\Delta$")
    s = s.replace("κ", r"$\kappa$")
    s = s.replace("α", r"$\alpha$")
    s = s.replace("↓", r"$\downarrow$")
    s = s.replace("↑", r"$\uparrow$")
    s = s.replace("—", "---")
    s = s.replace("–", "--")
    return s


def _inline_md_to_tex(text: str) -> str:
    """Convert inline Markdown (**bold**, *italic*, `code`, $math$, citations) to LaTeX."""
    text = _replace_citations(text)
    # Protect inline math ($...$) and inline code (`...`) first
    tokens: list[str] = []

    def _stash_math(m: re.Match[str]) -> str:
        idx = len(tokens)
        inner = m.group(1).replace("–", "-")
        tokens.append(f"${inner}$")
        return f"@@TOK{idx}@@"

    def _stash_code(m: re.Match[str]) -> str:
        idx = len(tokens)
        code = _escape_tex_plain(m.group(1)).replace("/", r"/\allowbreak ")
        tokens.append(r"\texttt{\small " + code + "}")
        return f"@@TOK{idx}@@"

    text = re.sub(r"`([^`\n]+?)`", _stash_code, text)
    text = re.sub(r"\$([^$\n]+?)\$", _stash_math, text)

    def _stash_link(m: re.Match[str]) -> str:
        idx = len(tokens)
        lbl = _escape_tex_plain(m.group(1)).replace("/", r"/\allowbreak ")
        tokens.append(r"\href{" + m.group(2) + "}{" + lbl + "}")
        return f"@@TOK{idx}@@"

    def _stash_bare_url(m: re.Match[str]) -> str:
        idx = len(tokens)
        tokens.append(r"\url{" + m.group(1) + "}")
        return f"@@TOK{idx}@@"

    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", _stash_link, text)
    text = re.sub(r"(?<![\{\(])(https?://[^\s\),]+)", _stash_bare_url, text)


    # Now handle **bold** and *italic* using stashes
    def _stash_bold(m: re.Match[str]) -> str:
        idx = len(tokens)
        tokens.append(r"\textbf{" + _escape_tex_plain(m.group(1)) + "}")
        return f"@@TOK{idx}@@"

    def _stash_italic(m: re.Match[str]) -> str:
        idx = len(tokens)
        tokens.append(r"\emph{" + _escape_tex_plain(m.group(1)) + "}")
        return f"@@TOK{idx}@@"

    text = re.sub(r"\*\*([^*]+?)\*\*", _stash_bold, text)
    text = re.sub(r"\*([^*]+?)\*", _stash_italic, text)

    # Escape remaining plain text
    out = _escape_tex_plain(text)
    # Restore tokens (multi-pass in case bold contained stashed code/math)
    for _ in range(3):
        for idx, tok in enumerate(tokens):
            out = out.replace(f"@@TOK{idx}@@", tok)
            out = out.replace(f"@@TOK\\_{idx}@@", tok)
    return out


def _render_table(table_lines: list[str]) -> str:
    rows = []
    for ln in table_lines:
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        rows.append(cells)
    if len(rows) < 2:
        return ""
    header = rows[0]
    body = rows[2:]
    ncols = len(header)
    colspec = "l" + "c" * (ncols - 1)
    lines = [
        r"\begin{table}[htbp]",
        r"\centering",
        r"\small",
        r"\resizebox{\textwidth}{!}{%",
        rf"\begin{{tabular}}{{{colspec}}}",
        r"\toprule",
        " & ".join(r"\textbf{" + _inline_md_to_tex(c) + "}" for c in header) + r" \\",
        r"\midrule",
    ]
    for row in body:
        padded = row + [""] * (ncols - len(row))
        lines.append(" & ".join(_inline_md_to_tex(c) for c in padded[:ncols]) + r" \\")
    lines += [
        r"\bottomrule",
        r"\end{tabular}%",
        r"}",
        r"\end{table}",
        "",
    ]
    return "\n".join(lines)


def md_to_latex(md_text: str) -> str:
    raw_lines = md_text.splitlines()
    title = "SL5-RedTeam"
    meta_lines: list[str] = []
    body_start = 0

    for i, ln in enumerate(raw_lines):
        if ln.startswith("# "):
            title = ln[2:].strip()
        elif ln.startswith("**Author:**") or ln.startswith("**Track:**") or ln.startswith("**Repository:**") or ln.startswith("**Datasets:**"):
            meta_lines.append(ln.strip())
        elif ln.strip() == "---":
            body_start = i + 1
            break

    out: list[str] = [
        r"\documentclass[11pt,letterpaper]{article}",
        r"\usepackage[margin=0.82in]{geometry}",
        r"\usepackage{booktabs}",
        r"\usepackage{graphicx}",
        r"\usepackage{amsmath,amssymb}",
        r"\usepackage{hyperref}",
        r"\usepackage{xcolor}",
        r"\usepackage{enumitem}",
        r"\setlength{\parskip}{0.45em}",
        r"\setlength{\parindent}{0pt}",
        r"\hypersetup{colorlinks=true,linkcolor=blue!60!black,urlcolor=blue!60!black,citecolor=blue!60!black}",
        r"\setlist{nosep,leftmargin=1.4em}",
        r"\setlength{\emergencystretch}{3em}",
        r"\let\origunderscore\_",
        r"\renewcommand{\_}{\origunderscore\penalty200\relax}",
        r"\makeatletter",
        r"\g@addto@macro\ttfamily{\hyphenchar\font=`\-\relax}",
        r"\makeatother",
        r"\begin{document}",
        r"\begin{center}",
        r"{\LARGE\bfseries " + _inline_md_to_tex(title) + r"}\\[0.7em]",
    ]
    for ml in meta_lines:
        if ml.startswith("**Datasets:**"):
            parts = [p.strip() for p in ml.removeprefix("**Datasets:**").split("·")]
            boxed = r" $\cdot$ ".join(
                r"\mbox{" + _inline_md_to_tex(p).replace(r"/\allowbreak ", "/") + "}" for p in parts
            )
            out.append(r"{\small \textbf{Datasets:} " + boxed + r"}\\[0.2em]")
        else:
            out.append(r"{\small " + _inline_md_to_tex(ml).replace(r"/\allowbreak ", "/") + r"}\\[0.2em]")
    out += [r"\end{center}", r"\vspace{0.3em}", r"\hrule", r"\vspace{0.6em}"]

    lines = raw_lines[body_start:]
    i = 0
    in_itemize = False
    in_enumerate = False

    def _close_lists() -> None:
        nonlocal in_itemize, in_enumerate
        if in_itemize:
            out.append(r"\end{itemize}")
            in_itemize = False
        if in_enumerate:
            out.append(r"\end{enumerate}")
            in_enumerate = False

    while i < len(lines):
        ln = lines[i].rstrip()
        s = ln.strip()

        if not s:
            _close_lists()
            out.append("")
            i += 1
            continue

        if s == "---":
            _close_lists()
            i += 1
            continue

        # Markdown table
        if s.startswith("|") and i + 1 < len(lines) and lines[i + 1].strip().startswith("|---"):
            _close_lists()
            tbl = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                tbl.append(lines[i])
                i += 1
            out.append(_render_table(tbl))
            continue

        # Image + optional italic caption on next line
        img_m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", s)
        if img_m:
            _close_lists()
            alt, path = img_m.group(1), img_m.group(2)
            caption = alt
            if i + 1 < len(lines) and lines[i + 1].strip().startswith("*") and lines[i + 1].strip().endswith("*"):
                caption = lines[i + 1].strip().strip("*")
                i += 1
            out += [
                r"\begin{figure}[htbp]",
                r"\centering",
                rf"\includegraphics[width=0.98\textwidth]{{{path}}}",
                r"\caption{" + _inline_md_to_tex(caption) + "}",
                r"\end{figure}",
                "",
            ]
            i += 1
            continue

        # Headings
        if s.startswith("## "):
            _close_lists()
            htext = s[3:].strip()
            if htext.lower() == "abstract":
                out.append(r"\section*{Abstract}")
            elif htext.lower() == "references":
                out.append(r"\section*{References}")
            else:
                htext_clean = re.sub(r"^\d+\.\s+", "", htext)
                out.append(r"\section{" + _inline_md_to_tex(htext_clean) + "}")
            i += 1
            continue

        if s.startswith("### "):
            _close_lists()
            htext = re.sub(r"^\d+\.\d+\s+", "", s[4:].strip())
            out.append(r"\subsection{" + _inline_md_to_tex(htext) + "}")
            i += 1
            continue

        # Bullet list
        if s.startswith("- "):
            if in_enumerate:
                out.append(r"\end{enumerate}")
                in_enumerate = False
            if not in_itemize:
                out.append(r"\begin{itemize}")
                in_itemize = True
            out.append(r"\item " + _inline_md_to_tex(s[2:].strip()))
            i += 1
            continue

        # Numbered list
        num_m = re.match(r"^\d+\.\s+(.+)$", s)
        if num_m:
            if in_itemize:
                out.append(r"\end{itemize}")
                in_itemize = False
            if not in_enumerate:
                out.append(r"\begin{enumerate}")
                in_enumerate = True
            out.append(r"\item " + _inline_md_to_tex(num_m.group(1).strip()))
            i += 1
            continue

        _close_lists()
        out.append(_inline_md_to_tex(s))
        i += 1

    _close_lists()
    out.append(r"\end{document}")
    return "\n".join(out) + "\n"


def compile_and_verify() -> dict[str, object]:
    tex_src = md_to_latex(PAPER_MD.read_text(encoding="utf-8"))
    PAPER_TEX.write_text(tex_src, encoding="utf-8")

    for run in range(2):
        proc = subprocess.run(
            ["/home/bryan/.local/bin/xelatex", "-interaction=nonstopmode", "-halt-on-error", "PAPER.tex"],
            cwd=str(PKG_DIR),
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"xelatex failed on pass {run+1}:\n{proc.stdout[-1500:]}\n{proc.stderr[-500:]}")

    assert PAPER_PDF.exists() and PAPER_PDF.stat().st_size > 100_000, "PDF missing or too small"
    reader = PdfReader(str(PAPER_PDF))
    num_pages = len(reader.pages)
    full_text = "\n".join(p.extract_text() or "" for p in reader.pages)
    image_count = sum(len(list(p.images)) for p in reader.pages)

    # Check zero raw Markdown/LaTeX syntax leakage
    bad_artifacts = [tok for tok in ("## ", "### ", "**", "[@", "@@TOK", "```") if tok in full_text]
    assert num_pages >= 6, f"Expected >=6 pages, got {num_pages}"
    assert image_count >= 4, f"Expected >=4 embedded figures, got {image_count}"
    assert not bad_artifacts, f"Raw markup leaked into PDF text: {bad_artifacts}"

    # Clean auxiliary LaTeX files
    for ext in (".aux", ".log", ".out"):
        aux = PKG_DIR / f"PAPER{ext}"
        if aux.exists():
            aux.unlink()

    return {
        "pdf_path": str(PAPER_PDF.relative_to(ROOT_DIR)),
        "bytes": PAPER_PDF.stat().st_size,
        "pages": num_pages,
        "embedded_images": image_count,
        "bad_artifacts": bad_artifacts,
    }


if __name__ == "__main__":
    print(json.dumps(compile_and_verify(), indent=2))
