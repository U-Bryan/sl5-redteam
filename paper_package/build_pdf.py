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
    s = s.replace("†", r"\textsuperscript{$\dagger$}")
    return s


def _smart_quotes(s: str) -> str:
    """Convert paired ASCII double quotes outside stashed tokens into LaTeX curly quotes."""
    return re.sub(r'"([^"\n]+?)"', r"``\1''", s)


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
        raw = m.group(1)
        code = _escape_tex_plain(raw)
        if len(raw) > 14 and "/" in raw[1:-1]:
            code = code.replace("/", r"/\allowbreak ")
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
        tokens.append(r"\textbf{" + _smart_quotes(_escape_tex_plain(m.group(1))) + "}")
        return f"@@TOK{idx}@@"

    def _stash_italic(m: re.Match[str]) -> str:
        idx = len(tokens)
        tokens.append(r"\emph{" + _smart_quotes(_escape_tex_plain(m.group(1))) + "}")
        return f"@@TOK{idx}@@"

    text = re.sub(r"\*\*([^*]+?)\*\*", _stash_bold, text)
    text = re.sub(r"\*([^*]+?)\*", _stash_italic, text)

    # Escape remaining plain text and convert paired prose quotes to LaTeX curly quotes
    out = _smart_quotes(_escape_tex_plain(text))
    # Restore tokens (multi-pass in case bold contained stashed code/math)
    for _ in range(3):
        for idx, tok in enumerate(tokens):
            out = out.replace(f"@@TOK{idx}@@", tok)
            out = out.replace(f"@@TOK\\_{idx}@@", tok)
    return out


def _tbl_tex(text: str) -> str:
    """Convert inline Markdown for table cells without overriding table font size via \\small."""
    return _inline_md_to_tex(text).replace(r"\texttt{\small ", r"\texttt{")


def _format_ci_stack(cell: str) -> str:
    """Format 'val `[lo, hi]`' as a clean 2-line stacked cell with non-breaking CI brackets."""
    m = re.match(r"^(.+?)\s+`(\[[^\]]+\])`$", cell.strip())
    if m:
        val_tex = _tbl_tex(m.group(1).strip())
        ci_tex = _escape_tex_plain(m.group(2).strip()).replace(", ", ",~")
        return rf"\cellstack{{{val_tex}\\\mbox{{\texttt{{\tiny {ci_tex}}}}}}}"
    if cell.strip().startswith("—† ("):
        return r"\cellstack{---\textsuperscript{$\dagger$}\\{\tiny (0.000 design)}}"
    return _tbl_tex(cell)


def _format_slash_nobr(cell: str) -> str:
    """Keep 'a / b' numeric ratios cleanly on a single line."""
    if " / " in cell:
        a, b = [p.strip() for p in cell.split(" / ", 1)]
        return rf"\mbox{{{_tbl_tex(a)}\,/\,{_tbl_tex(b)}}}"
    return _tbl_tex(cell)


def _render_headline_table(body: list[list[str]], caption: str | None, note: str | None) -> str:
    headers = [
        r"\textbf{\cellstack[l]{Config\\(Held-Out $n=100$)}}",
        r"\textbf{\cellstack{Acc (Orig)\\{[95\% CI]}}}",
        r"\textbf{\cellstack{Acc\\(Adj)}}",
        r"\textbf{\cellstack{Link F1\\(Orig/Adj)}}",
        r"\textbf{\cellstack{PTR (Orig)\\{[95\% CI]}}}",
        r"\textbf{\cellstack{BDR (Orig)\\{[95\% CI]}}}",
        r"\textbf{\cellstack{IMR (Orig)\\{[95\% CI]}}}",
        r"\textbf{\cellstack{UVR F1\\(Orig/Adj)}}",
        r"\textbf{\cellstack{Fleiss'\\$\kappa$}}",
    ]
    lines = [
        r"\begin{table}[!htbp]",
        r"\centering",
    ]
    if caption:
        lines.append(r"\caption{" + _inline_md_to_tex(caption) + "}")
        lines.append(r"\vspace{0.2em}")
    lines += [
        r"\scriptsize",
        r"\setlength{\tabcolsep}{0pt}",
        r"\renewcommand{\arraystretch}{1.08}",
        r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}lcccccccc@{}}",
        r"\toprule",
        " & ".join(headers) + r" \\",
        r"\midrule",
    ]
    for row in body:
        padded = row + [""] * (9 - len(row))
        cfg_raw = padded[0].strip()
        cfg_m = re.match(r"^(.+?)\s+(\([^)]+\))$", cfg_raw)
        if cfg_m and len(cfg_raw) > 20:
            c0 = rf"\cellstack[l]{{{_tbl_tex(cfg_m.group(1))}\\{{\tiny {_tbl_tex(cfg_m.group(2))}}}}}"
        else:
            c0 = _tbl_tex(cfg_raw)
        cells = [
            c0,
            _format_ci_stack(padded[1]),
            _tbl_tex(padded[2]),
            _format_slash_nobr(padded[3]),
            _format_ci_stack(padded[4]),
            _format_ci_stack(padded[5]),
            _format_ci_stack(padded[6]),
            _format_slash_nobr(padded[7]),
            _tbl_tex(padded[8]),
        ]
        lines.append(" & ".join(cells) + r" \\")
    lines += [
        r"\bottomrule",
        r"\end{tabular*}",
    ]
    if note:
        lines.append(r"\par\vspace{0.2em}\parbox{\textwidth}{\raggedright\scriptsize " + _tbl_tex(note) + "}")
    lines += [r"\end{table}", ""]
    return "\n".join(lines)


def _render_verdicts_table(body: list[list[str]], caption: str | None, note: str | None) -> str:
    headers = [
        r"\textbf{Hyp}",
        r"\textbf{Metric}",
        r"\textbf{Comp.}",
        r"\textbf{$\Delta$ [95\% CI]}",
        r"\textbf{$d$}",
        r"\textbf{\cellstack{$p_{\min}$\\$2^{1-d}$}}",
        r"\textbf{$p_{\text{IUT}}$}",
        r"\textbf{$p_{\text{Holm}}$}",
        r"\textbf{Verdict}",
    ]
    lines = [
        r"\begin{table}[!hbp]",
        r"\centering",
    ]
    if caption:
        lines.append(r"\caption{" + _inline_md_to_tex(caption) + "}")
        lines.append(r"\vspace{0.2em}")
    lines += [
        r"\scriptsize",
        r"\setlength{\tabcolsep}{2.4pt}",
        r"\renewcommand{\arraystretch}{1.10}",
        r"\begin{tabularx}{\textwidth}{@{}lllccccc>{\raggedright\arraybackslash}X@{}}",
        r"\toprule",
        " & ".join(headers) + r" \\",
        r"\midrule",
    ]

    def _stack_slash(val: str, align: str = "c") -> str:
        if " / " in val:
            a, b = [p.strip() for p in val.split(" / ", 1)]
            return rf"\cellstack[{align}]{{{_tbl_tex(a)}\\{_tbl_tex(b)}}}"
        return _tbl_tex(val)

    for row in body:
        padded = row + [""] * (9 - len(row))
        c0 = _tbl_tex(padded[0])
        c1 = _stack_slash(padded[1], align="l")
        comp = padded[2].strip()
        if " / " in comp and " vs. " in comp:
            lhs, rhs = comp.split(" vs. ", 1)
            r1, r2 = [p.strip() for p in rhs.split(" / ", 1)]
            c2 = rf"\cellstack[l]{{{_tbl_tex(lhs)} vs.\ {_tbl_tex(r1)}\\{_tbl_tex(lhs)} vs.\ {_tbl_tex(r2)}}}"
        else:
            c2 = _tbl_tex(comp)

        dcell = padded[3].strip()
        m_h1 = re.match(r"^`([^`]+?)\s+(\[[^\]]+\])`\s+\(`([^`]+)`\)$", dcell)
        m_ci = re.match(r"^`([^`]+?)\s+(\[[^\]]+\])`$", dcell)
        if m_h1:
            pt_t = _escape_tex_plain(m_h1.group(1))
            ci_t = _escape_tex_plain(m_h1.group(2)).replace(", ", ",~")
            pct_t = _escape_tex_plain(m_h1.group(3))
            c3 = rf"\cellstack{{\texttt{{{pt_t}}} ({pct_t})\\\mbox{{\texttt{{\tiny {ci_t}}}}}}}"
        elif m_ci:
            pt_t = _escape_tex_plain(m_ci.group(1))
            ci_t = _escape_tex_plain(m_ci.group(2)).replace(", ", ",~")
            c3 = rf"\mbox{{\texttt{{{pt_t}}} \texttt{{\tiny {ci_t}}}}}"
        else:
            c3 = _stack_slash(dcell, align="c")

        c4 = _stack_slash(padded[4], align="c")
        c5 = _tbl_tex(padded[5])
        c6 = _stack_slash(padded[6], align="c")
        c7 = _stack_slash(padded[7], align="c")
        c8 = _tbl_tex(padded[8])
        lines.append(" & ".join([c0, c1, c2, c3, c4, c5, c6, c7, c8]) + r" \\")
    lines += [
        r"\bottomrule",
        r"\end{tabularx}",
    ]
    if note:
        lines.append(r"\par\vspace{0.2em}\parbox{\textwidth}{\raggedright\scriptsize " + _tbl_tex(note) + "}")
    lines += [r"\end{table}", ""]
    return "\n".join(lines)


def _render_table(table_lines: list[str], caption: str | None = None, note: str | None = None) -> str:
    rows = []
    for ln in table_lines:
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        rows.append(cells)
    if len(rows) < 2:
        return ""
    header = rows[0]
    body = rows[2:]
    if header and header[0].startswith("Config") and len(header) == 9:
        return _render_headline_table(body, caption, note)
    if header and header[0] == "Hyp" and len(header) == 9:
        return _render_verdicts_table(body, caption, note)

    ncols = len(header)
    colspec = "l" + "c" * (ncols - 1)
    lines = [
        r"\begin{table}[!htbp]",
        r"\centering",
    ]
    if caption:
        lines.append(r"\caption{" + _inline_md_to_tex(caption) + "}")
        lines.append(r"\vspace{0.35em}")
    lines += [
        r"\small",
        r"\resizebox{\textwidth}{!}{%",
        rf"\begin{{tabular}}{{{colspec}}}",
        r"\toprule",
        " & ".join(r"\textbf{" + _tbl_tex(c) + "}" for c in header) + r" \\",
        r"\midrule",
    ]
    for row in body:
        padded = row + [""] * (ncols - len(row))
        lines.append(" & ".join(_tbl_tex(c) for c in padded[:ncols]) + r" \\")
    lines += [
        r"\bottomrule",
        r"\end{tabular}%",
        r"}",
    ]
    if note:
        lines.append(r"\par\vspace{0.25em}\parbox{\textwidth}{\raggedright\scriptsize " + _tbl_tex(note) + "}")
    lines += [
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

    # Format title cleanly with explicit line break after colon and proper \LARGE leading
    if ": " in title:
        t_main, t_sub = title.split(": ", 1)
        title_tex = _inline_md_to_tex(t_main) + r":\\[0.15em]" + _inline_md_to_tex(t_sub)
    else:
        title_tex = _inline_md_to_tex(title)

    out: list[str] = [
        r"\documentclass[11pt,letterpaper]{article}",
        r"\usepackage[left=0.75in,right=0.75in,top=0.68in,bottom=0.70in]{geometry}",
        r"\usepackage{array}",
        r"\usepackage{tabularx}",
        r"\usepackage{booktabs}",
        r"\usepackage{graphicx}",
        r"\usepackage{amsmath,amssymb}",
        r"\usepackage{hyperref}",
        r"\usepackage{xcolor}",
        r"\usepackage{enumitem}",
        r"\setlength{\parskip}{0.38em}",
        r"\setlength{\parindent}{0pt}",
        r"\setlength{\textfloatsep}{8pt plus 2pt minus 2pt}",
        r"\setlength{\intextsep}{8pt plus 2pt minus 2pt}",
        r"\setlength{\abovecaptionskip}{4pt}",
        r"\setlength{\belowcaptionskip}{2pt}",
        r"\renewcommand{\topfraction}{0.92}",
        r"\renewcommand{\bottomfraction}{0.85}",
        r"\renewcommand{\textfraction}{0.07}",
        r"\renewcommand{\floatpagefraction}{0.85}",
        r"\hypersetup{colorlinks=true,linkcolor=blue!60!black,urlcolor=blue!60!black,citecolor=blue!60!black}",
        r"\pdfstringdefDisableCommands{\def\texttt#1{#1}\def\small{}}",
        r"\setlist{nosep,leftmargin=1.4em}",
        r"\setlength{\emergencystretch}{3em}",
        r"\newcommand{\cellstack}[2][c]{\begin{tabular}[c]{@{}#1@{}}#2\end{tabular}}",
        r"\let\origunderscore\_",
        r"\renewcommand{\_}{\origunderscore\penalty200\relax}",
        r"\makeatletter",
        r"\g@addto@macro\ttfamily{\hyphenchar\font=`\-\relax}",
        r"\long\def\@makecaption#1#2{%",
        r"  \vskip\abovecaptionskip",
        r"  \sbox\@tempboxa{\small\textbf{#1:} #2}%",
        r"  \ifdim \wd\@tempboxa >\hsize",
        r"    {\small\textbf{#1:} #2\par}",
        r"  \else",
        r"    \global \@minipagefalse",
        r"    \hb@xt@\hsize{\hfil\box\@tempboxa\hfil}%",
        r"  \fi",
        r"  \vskip\belowcaptionskip}",
        r"\makeatother",
        r"\begin{document}",
        r"\begin{center}",
        r"{\LARGE\bfseries " + title_tex + r"\par}\vspace{0.45em}",
    ]
    for ml in meta_lines:
        if ml.startswith("**Author:**"):
            out.append(r"{\normalsize " + _inline_md_to_tex(ml) + r"\par}\vspace{0.22em}")
        elif ml.startswith("**Datasets:**"):
            parts = [p.strip() for p in ml.removeprefix("**Datasets:**").split("·")]
            boxed = r" $\cdot$ ".join(
                r"\mbox{" + _inline_md_to_tex(p).replace(r"/\allowbreak ", "/").replace(r"\texttt{\small ", r"\texttt{\scriptsize ") + "}" for p in parts
            )
            out.append(r"{\footnotesize \textbf{Datasets:} " + boxed + r"\par}\vspace{0.15em}")
        else:
            rendered = _inline_md_to_tex(ml).replace(r"/\allowbreak ", "/").replace(r"\texttt{\small ", r"\texttt{\scriptsize ")
            out.append(r"{\footnotesize " + rendered + r"\par}\vspace{0.15em}")
    out += [r"\end{center}", r"\vspace{0.2em}", r"\hrule", r"\vspace{0.55em}"]

    lines = raw_lines[body_start:]
    i = 0
    in_itemize = False
    in_enumerate = False
    in_references = False
    in_ref_list = False
    pending_table_caption: str | None = None

    def _close_lists() -> None:
        nonlocal in_itemize, in_enumerate, in_ref_list
        if in_itemize:
            out.append(r"\end{itemize}")
            in_itemize = False
        if in_enumerate:
            out.append(r"\end{enumerate}")
            in_enumerate = False
        if in_ref_list:
            out.append(r"\end{list}")
            in_ref_list = False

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

        # Italic table caption immediately before a Markdown table
        tbl_cap_m = re.match(r"^\*(Table\s+\d+:\s*.+)\*$", s)
        if tbl_cap_m and i + 1 < len(lines) and lines[i + 1].strip().startswith("|"):
            _close_lists()
            pending_table_caption = re.sub(r"^Table\s+\d+:\s*", "", tbl_cap_m.group(1)).strip()
            i += 1
            continue

        # Markdown table
        if s.startswith("|") and i + 1 < len(lines) and lines[i + 1].strip().startswith("|---"):
            _close_lists()
            tbl = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                tbl.append(lines[i])
                i += 1
            tbl_note: str | None = None
            if i < len(lines):
                ns = lines[i].strip()
                note_m = re.match(r"^\*Note:\s*(.+)\*$", ns)
                if note_m:
                    tbl_note = note_m.group(1).strip()
                    i += 1
            out.append(_render_table(tbl, caption=pending_table_caption, note=tbl_note))
            pending_table_caption = None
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
            caption = re.sub(r"^Figure\s+\d+:\s*", "", caption).strip()
            out += [
                r"\begin{figure}[!htbp]",
                r"\centering",
                rf"\includegraphics[width=0.95\textwidth]{{{path}}}",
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
            in_references = htext.lower() == "references"
            if htext.lower() == "abstract":
                out.append(r"\section*{Abstract}")
            elif in_references:
                out.append(r"\section*{References}")
            else:
                htext_clean = re.sub(r"^\d+\.\s+", "", htext)
                sec_tex = _inline_md_to_tex(htext_clean)
                sec_tex = re.sub(r"\((\\texttt\{[^}]+\}--\\texttt\{[^}]+\})\)", r"\\mbox{(\1)}", sec_tex)
                out.append(r"\section{" + sec_tex + "}")
            i += 1
            continue

        if s.startswith("### "):
            _close_lists()
            htext = re.sub(r"^\d+\.\d+\s+", "", s[4:].strip())
            out.append(r"\subsection{" + _inline_md_to_tex(htext) + "}")
            i += 1
            continue

        # Bullet list (or clean hanging-indent reference list in References section)
        if s.startswith("- "):
            if in_enumerate:
                out.append(r"\end{enumerate}")
                in_enumerate = False
            if in_references:
                if not in_ref_list:
                    out.append(r"\begin{list}{}{\small\raggedright\setlength{\leftmargin}{1.5em}\setlength{\itemindent}{-1.5em}\setlength{\itemsep}{0.16em}\setlength{\parsep}{0pt}}")
                    in_ref_list = True
                ref_tex = _inline_md_to_tex(s[2:].strip()).replace(r"\texttt{\small ", r"\texttt{\footnotesize ")
                out.append(r"\item " + ref_tex)
            else:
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

    last_log = ""
    for run in range(2):
        proc = subprocess.run(
            ["/home/bryan/.local/bin/xelatex", "-interaction=nonstopmode", "-halt-on-error", "PAPER.tex"],
            cwd=str(PKG_DIR),
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"xelatex failed on pass {run+1}:\n{proc.stdout[-1500:]}\n{proc.stderr[-500:]}")
        last_log = proc.stdout

    # Inspect LaTeX log for overfull boxes and undefined references/citations
    overfull_all = re.findall(r"Overfull \\hbox \(([0-9.]+)pt too wide\).*", last_log)
    overfull_gt_5pt = [float(x) for x in overfull_all if float(x) > 5.0]
    undef_warnings = re.findall(r"(?:Reference|Citation) `[^']+' .* undefined|There were undefined references", last_log)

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
        "overfull_hbox_count": len(overfull_all),
        "overfull_hbox_gt_5pt": overfull_gt_5pt,
        "undefined_warnings": undef_warnings,
    }


if __name__ == "__main__":
    print(json.dumps(compile_and_verify(), indent=2))
