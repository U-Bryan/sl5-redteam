"""Fetch, cache, inspect, and parse SL5 and RAND canonical corpora."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import requests
from pypdf import PdfReader

from sl5rt.ingest.tavily_cache import CachedTavilyClient

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_CACHE_DIR = ROOT_DIR / "raw_cache"
PDF_CACHE_DIR = RAW_CACHE_DIR / "pdf"
TEXT_CACHE_DIR = RAW_CACHE_DIR / "text"
DATA_DIR = ROOT_DIR / "data"

SL5_SITE_URL = "https://standard.sl5.org/"
SL5_ARXIV_HTML_URL = "https://arxiv.org/html/2605.08449v1"
SL5_ARXIV_PDF_URL = "https://arxiv.org/pdf/2605.08449"
SL5_STANDARD_PDF_URL = "https://standard.sl5.org/SL5-Standard.pdf"
RAND_PDF_URL = (
    "https://www.rand.org/content/dam/rand/pubs/research_reports/RRA2800/"
    "RRA2849-1/RAND_RRA2849-1.pdf"
)

BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

SL5_FAMILY_NAMES: dict[str, str] = {
    "AC": "Access Control",
    "CM": "Configuration Management",
    "IA": "Identification and Authentication",
    "IR": "Incident Response",
    "PE": "Physical and Environmental Protection",
    "PM": "Program Management",
    "PS": "Personnel Security",
    "RA": "Risk Assessment",
    "SA": "System and Services Acquisition",
    "SR": "Supply Chain Risk Management",
    "SC": "System and Communications Protection",
    "SI": "System and Information Integrity",
}

# Primary stream and secondary intersecting streams grounded in SL5 Section 1.2 & Section 3.
SL5_STREAM_MAP: dict[str, tuple[str, list[str]]] = {
    "AC-2": ("machine", ["machine", "personnel", "network"]),
    "AC-2(13)": ("personnel", ["personnel", "machine"]),
    "AC-3": ("machine", ["machine", "network"]),
    "AC-3(2)": ("machine", ["machine", "personnel"]),
    "AC-4": ("network", ["network", "machine", "supply_chain"]),
    "AC-4(9)": ("supply_chain", ["supply_chain", "network", "machine"]),
    "AC-4(15)": ("network", ["network", "machine"]),
    "CM-7": ("machine", ["machine", "network"]),
    "CM-7(5)": ("machine", ["machine", "supply_chain"]),
    "IA-3": ("machine", ["machine", "network", "physical"]),
    "IR-4": ("machine", ["machine", "network", "personnel"]),
    "PE-2": ("physical", ["physical", "personnel"]),
    "PE-2(3)": ("physical", ["physical", "personnel"]),
    "PE-3": ("physical", ["physical"]),
    "PE-3(8)": ("physical", ["physical"]),
    "PE-19": ("physical", ["physical", "machine"]),
    "PE-19(1)": ("physical", ["physical", "machine"]),
    "PM-12": ("personnel", ["personnel", "machine", "physical"]),
    "PS-2": ("personnel", ["personnel"]),
    "PS-3": ("personnel", ["personnel"]),
    "PS-6": ("personnel", ["personnel"]),
    "RA-3": ("machine", ["machine", "network", "physical", "personnel", "supply_chain"]),
    "SA-4": ("supply_chain", ["supply_chain", "machine"]),
    "SA-11": ("supply_chain", ["supply_chain", "machine"]),
    "SA-17": ("machine", ["machine", "supply_chain"]),
    "SA-20": ("supply_chain", ["supply_chain", "machine"]),
    "SA-21": ("personnel", ["personnel", "supply_chain"]),
    "SR-3": ("supply_chain", ["supply_chain"]),
    "SR-3(1)": ("supply_chain", ["supply_chain"]),
    "SR-3(3)": ("supply_chain", ["supply_chain"]),
    "SR-5": ("supply_chain", ["supply_chain"]),
    "SR-5(2)": ("supply_chain", ["supply_chain"]),
    "SR-6": ("supply_chain", ["supply_chain"]),
    "SR-9": ("supply_chain", ["supply_chain", "physical", "machine"]),
    "SR-9(1)": ("supply_chain", ["supply_chain", "machine"]),
    "SR-10": ("supply_chain", ["supply_chain", "physical"]),
    "SR-11": ("supply_chain", ["supply_chain", "machine"]),
    "SR-13": ("supply_chain", ["supply_chain"]),
    "SC-7": ("network", ["network"]),
    "SC-7(10)": ("network", ["network", "physical"]),
    "SC-7(21)": ("network", ["network", "machine"]),
    "SC-8": ("network", ["network"]),
    "SC-8(1)": ("network", ["network", "machine"]),
    "SC-8(5)": ("physical", ["physical", "network"]),
    "SC-12": ("machine", ["machine", "network"]),
    "SC-13": ("machine", ["machine", "network"]),
    "SC-15": ("physical", ["physical", "machine"]),
    "SC-15(3)": ("physical", ["physical"]),
    "SC-28": ("machine", ["machine"]),
    "SC-28(3)": ("machine", ["machine"]),
    "SC-29": ("network", ["network", "machine", "supply_chain"]),
    "SC-32": ("machine", ["machine", "network"]),
    "SC-49": ("machine", ["machine"]),
    "SI-3": ("machine", ["machine", "network"]),
    "SI-3(10)": ("machine", ["machine", "supply_chain"]),
    "SI-4": ("network", ["network", "machine"]),
    "SI-7": ("machine", ["machine", "supply_chain"]),
    "SI-7(9)": ("machine", ["machine"]),
    "SI-7(10)": ("machine", ["machine"]),
    "SI-7(15)": ("machine", ["machine"]),
}

# Canonical 38 RAND attack vectors from Table 5.1 & Table 5.2 (Nevo et al., 2024).
RAND_CANONICAL_VECTORS: list[dict[str, Any]] = [
    # 1. Running Unauthorized Code (4)
    {
        "vector_id": "RAND-01",
        "category": "Running Unauthorized Code",
        "title": "Exploiting vulnerabilities for which a patch exists (attacking non-updated software)",
        "heading_aliases": [
            "Exploiting Vulnerabilities for Which a Patch Exists (Attacking Non-Updated Software)",
        ],
        "attack_surface": "machine",
        "surfaces": ["machine", "network"],
        "oc": {"OC1": 3, "OC2": 4, "OC3": 4, "OC4": 5, "OC5": 5},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-02",
        "category": "Running Unauthorized Code",
        "title": "Exploiting reported but not (fully) patched vulnerabilities",
        "heading_aliases": [
            "Exploiting Reported but Not (Fully) Patched Vulnerabilities",
        ],
        "attack_surface": "machine",
        "surfaces": ["machine", "network"],
        "oc": {"OC1": 2, "OC2": 2, "OC3": 3, "OC4": 4, "OC5": 5},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-03",
        "category": "Running Unauthorized Code",
        "title": "Finding and exploiting individual zero-days",
        "heading_aliases": ["Finding and Exploiting Individual Zero-Days"],
        "attack_surface": "machine",
        "surfaces": ["machine", "network"],
        "oc": {"OC1": 1, "OC2": 2, "OC3": 4, "OC4": 5, "OC5": 5},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-04",
        "category": "Running Unauthorized Code",
        "title": "Direct access to zero-days at scale",
        "heading_aliases": ["Direct Access to Zero-Days at Scale"],
        "attack_surface": "machine",
        "surfaces": ["machine", "network"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 2, "OC4": 4, "OC5": 5},
        "rapidly_changing": False,
    },
    # 2. Compromising Existing Credentials (4)
    {
        "vector_id": "RAND-05",
        "category": "Compromising Existing Credentials",
        "title": "Social engineering",
        "heading_aliases": ["Social Engineering"],
        "attack_surface": "personnel",
        "surfaces": ["personnel", "network"],
        "oc": {"OC1": 3, "OC2": 4, "OC3": 5, "OC4": 5, "OC5": 5},
        "rapidly_changing": True,
    },
    {
        "vector_id": "RAND-06",
        "category": "Compromising Existing Credentials",
        "title": "Password brute-forcing and cracking",
        "heading_aliases": ["Password Brute-Forcing and Cracking"],
        "attack_surface": "network",
        "surfaces": ["network", "machine"],
        "oc": {"OC1": 2, "OC2": 2, "OC3": 3, "OC4": 3, "OC5": 4},
        "rapidly_changing": True,
    },
    {
        "vector_id": "RAND-07",
        "category": "Compromising Existing Credentials",
        "title": "Exploitation of exposed credentials",
        "heading_aliases": ["Exploitation of Exposed Credentials"],
        "attack_surface": "network",
        "surfaces": ["network", "machine", "personnel"],
        "oc": {"OC1": 3, "OC2": 3, "OC3": 4, "OC4": 5, "OC5": 5},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-08",
        "category": "Compromising Existing Credentials",
        "title": "Expanding illegitimate access (e.g., escalating privileges)",
        "heading_aliases": ["Expanding Illegitimate Access (e.g., Escalating Privileges)"],
        "attack_surface": "machine",
        "surfaces": ["machine", "network"],
        "oc": {"OC1": 2, "OC2": 3, "OC3": 5, "OC4": 5, "OC5": 5},
        "rapidly_changing": False,
    },
    # 3. Undermining the Access Control System Itself (4)
    {
        "vector_id": "RAND-09",
        "category": "Undermining the Access Control System Itself",
        "title": "Encryption/authentication vulnerabilities (in the access control system)",
        "heading_aliases": [
            "Encryption/Authentication Vulnerabilities (in the Access Control System)",
        ],
        "attack_surface": "machine",
        "surfaces": ["machine", "network"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 2, "OC4": 3, "OC5": 3},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-10",
        "category": "Undermining the Access Control System Itself",
        "title": "Intentional backdoors in algorithms, protocols, or products (in the access control system)",
        "heading_aliases": [
            "Intentional Backdoors in Algorithms, Protocols, or Products (in the Access Control System)",
        ],
        "attack_surface": "supply_chain",
        "surfaces": ["supply_chain", "machine", "network"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 1, "OC4": 2, "OC5": 2},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-11",
        "category": "Undermining the Access Control System Itself",
        "title": "Code vulnerabilities (in the access control system)",
        "heading_aliases": ["Code Vulnerabilities (in the Access Control System)"],
        "attack_surface": "machine",
        "surfaces": ["machine", "network"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 2, "OC4": 3, "OC5": 4},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-12",
        "category": "Undermining the Access Control System Itself",
        "title": "Access to secret material undermining a protocol",
        "heading_aliases": ["Access to Secret Material Undermining a Protocol"],
        "attack_surface": "machine",
        "surfaces": ["machine", "personnel", "network"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 2, "OC4": 2, "OC5": 3},
        "rapidly_changing": False,
    },
    # 4. Bypassing Primary Security System Altogether (3)
    {
        "vector_id": "RAND-13",
        "category": "Bypassing Primary Security System Altogether",
        "title": "Incorrect configuration or security policy implementation",
        "heading_aliases": ["Incorrect Configuration or Security Policy Implementation"],
        "attack_surface": "machine",
        "surfaces": ["machine", "network", "physical"],
        "oc": {"OC1": 2, "OC2": 2, "OC3": 3, "OC4": 3, "OC5": 3},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-14",
        "category": "Bypassing Primary Security System Altogether",
        "title": "Additional (less secure) copies of sensitive data",
        "heading_aliases": ["Additional (Less Secure) Copies of Sensitive Data"],
        "attack_surface": "machine",
        "surfaces": ["machine", "network", "physical"],
        "oc": {"OC1": 2, "OC2": 2, "OC3": 3, "OC4": 5, "OC5": 5},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-15",
        "category": "Bypassing Primary Security System Altogether",
        "title": "Alternative (less secure) authentication or access schemes",
        "heading_aliases": ["Alternative (Less Secure) Authentication or Access Schemes"],
        "attack_surface": "machine",
        "surfaces": ["machine", "network", "personnel"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 2, "OC4": 3, "OC5": 4},
        "rapidly_changing": False,
    },
    # 5. AI-Specific Attack Vectors (5)
    {
        "vector_id": "RAND-16",
        "category": "AI-Specific Attack Vectors",
        "title": "Discovering existing vulnerabilities in the ML stack",
        "heading_aliases": [
            "Discovering Existing Vulnerabilities in the Machine Learning Stack",
            "Discovering Existing Vulnerabilities in the ML Stack",
        ],
        "attack_surface": "machine",
        "surfaces": ["machine", "supply_chain"],
        "oc": {"OC1": 1, "OC2": 2, "OC3": 4, "OC4": 4, "OC5": 5},
        "rapidly_changing": True,
    },
    {
        "vector_id": "RAND-17",
        "category": "AI-Specific Attack Vectors",
        "title": "Intentional ML supply chain compromise",
        "heading_aliases": [
            "Intentional Machine Learning Supply Chain Compromise",
            "Intentional ML Supply Chain Compromise",
        ],
        "attack_surface": "supply_chain",
        "surfaces": ["supply_chain", "machine"],
        "oc": {"OC1": 1, "OC2": 2, "OC3": 4, "OC4": 5, "OC5": 5},
        "rapidly_changing": True,
    },
    {
        "vector_id": "RAND-18",
        "category": "AI-Specific Attack Vectors",
        "title": "Prompt-triggered code execution",
        "heading_aliases": ["Prompt-Triggered Code Execution"],
        "attack_surface": "inference_api",
        "surfaces": ["inference_api", "machine", "network"],
        "oc": {"OC1": 2, "OC2": 3, "OC3": 4, "OC4": 4, "OC5": 4},
        "rapidly_changing": True,
    },
    {
        "vector_id": "RAND-19",
        "category": "AI-Specific Attack Vectors",
        "title": "Model extraction",
        "heading_aliases": ["Model Extraction"],
        "attack_surface": "inference_api",
        "surfaces": ["inference_api", "network"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 1, "OC4": 2, "OC5": 3},
        "rapidly_changing": True,
    },
    {
        "vector_id": "RAND-20",
        "category": "AI-Specific Attack Vectors",
        "title": "Model distillation",
        "heading_aliases": ["Model Distillation"],
        "attack_surface": "inference_api",
        "surfaces": ["inference_api", "network"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 2, "OC4": 2, "OC5": 3},
        "rapidly_changing": True,
    },
    # 6. Nontrivial Access to Data or Networks (3)
    {
        "vector_id": "RAND-21",
        "category": "Nontrivial Access to Data or Networks",
        "title": "Digital access to air-gapped networks",
        "heading_aliases": ["Digital Access to Air-Gapped Networks"],
        "attack_surface": "network",
        "surfaces": ["network", "physical", "machine"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 2, "OC4": 2, "OC5": 4},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-22",
        "category": "Nontrivial Access to Data or Networks",
        "title": "Side-channel attacks (including through leaked emanations; i.e., TEMPEST attacks)",
        "heading_aliases": [
            "Side-Channel Attacks (Including Through Leaked Emanations; i.e., TEMPEST Attacks)",
        ],
        "attack_surface": "physical",
        "surfaces": ["physical", "machine"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 1, "OC4": 2, "OC5": 3},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-23",
        "category": "Nontrivial Access to Data or Networks",
        "title": "Eavesdropping and wiretaps",
        "heading_aliases": ["Eavesdropping and Wiretaps"],
        "attack_surface": "physical",
        "surfaces": ["physical", "network"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 2, "OC4": 4, "OC5": 5},
        "rapidly_changing": False,
    },
    # 7. Unauthorized Physical Access to Systems (7)
    {
        "vector_id": "RAND-24",
        "category": "Unauthorized Physical Access to Systems",
        "title": "Direct physical access to sensitive systems",
        "heading_aliases": ["Direct Physical Access to Sensitive Systems"],
        "attack_surface": "physical",
        "surfaces": ["physical"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 3, "OC4": 3, "OC5": 4},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-25",
        "category": "Unauthorized Physical Access to Systems",
        "title": "Malicious placement of portable devices",
        "heading_aliases": ["Malicious Placement of Portable Devices"],
        "attack_surface": "physical",
        "surfaces": ["physical", "machine"],
        "oc": {"OC1": 2, "OC2": 2, "OC3": 4, "OC4": 4, "OC5": 4},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-26",
        "category": "Unauthorized Physical Access to Systems",
        "title": "Physical access to devices in other locations",
        "heading_aliases": ["Physical Access to Devices in Other Locations"],
        "attack_surface": "physical",
        "surfaces": ["physical", "network", "machine"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 3, "OC4": 4, "OC5": 5},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-27",
        "category": "Unauthorized Physical Access to Systems",
        "title": "Evasion of physical access control systems",
        "heading_aliases": ["Evasion of Physical Access Control Systems"],
        "attack_surface": "physical",
        "surfaces": ["physical"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 1, "OC4": 3, "OC5": 5},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-28",
        "category": "Unauthorized Physical Access to Systems",
        "title": "Penetration of physical hardware security",
        "heading_aliases": ["Penetration of Physical Hardware Security"],
        "attack_surface": "physical",
        "surfaces": ["physical", "machine"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 1, "OC4": 2, "OC5": 3},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-29",
        "category": "Unauthorized Physical Access to Systems",
        "title": "Armed break-in",
        "heading_aliases": ["Armed Break-In"],
        "attack_surface": "physical",
        "surfaces": ["physical"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 1, "OC4": 2, "OC5": 4},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-30",
        "category": "Unauthorized Physical Access to Systems",
        "title": "Military takeover",
        "heading_aliases": ["Military Takeover"],
        "attack_surface": "physical",
        "surfaces": ["physical"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 1, "OC4": 1, "OC5": 2},
        "rapidly_changing": False,
    },
    # 8. Supply Chain Attacks (3)
    {
        "vector_id": "RAND-31",
        "category": "Supply Chain Attacks",
        "title": "Services and equipment the organization uses",
        "heading_aliases": ["Services and Equipment the Organization Uses"],
        "attack_surface": "supply_chain",
        "surfaces": ["supply_chain", "machine", "physical"],
        "oc": {"OC1": 1, "OC2": 2, "OC3": 4, "OC4": 5, "OC5": 5},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-32",
        "category": "Supply Chain Attacks",
        "title": "Code and infrastructure incorporated into the codebase",
        "heading_aliases": ["Code and Infrastructure Incorporated into the Codebase"],
        "attack_surface": "supply_chain",
        "surfaces": ["supply_chain", "machine"],
        "oc": {"OC1": 1, "OC2": 2, "OC3": 4, "OC4": 5, "OC5": 5},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-33",
        "category": "Supply Chain Attacks",
        "title": "Vendors with access to information",
        "heading_aliases": ["Vendors with Access to Information"],
        "attack_surface": "supply_chain",
        "surfaces": ["supply_chain", "personnel", "network"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 2, "OC4": 3, "OC5": 4},
        "rapidly_changing": False,
    },
    # 9. Human Intelligence (5)
    {
        "vector_id": "RAND-34",
        "category": "Human Intelligence",
        "title": "Bribes and cooperation",
        "heading_aliases": ["Bribes and Cooperation"],
        "attack_surface": "personnel",
        "surfaces": ["personnel"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 4, "OC4": 4, "OC5": 5},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-35",
        "category": "Human Intelligence",
        "title": "Extortion",
        "heading_aliases": ["Extortion"],
        "attack_surface": "personnel",
        "surfaces": ["personnel"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 4, "OC4": 4, "OC5": 5},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-36",
        "category": "Human Intelligence",
        "title": "Candidate placement",
        "heading_aliases": ["Candidate Placement"],
        "attack_surface": "personnel",
        "surfaces": ["personnel"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 1, "OC4": 3, "OC5": 5},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-37",
        "category": "Human Intelligence",
        "title": "Organizational leverage attacks",
        "heading_aliases": ["Organizational Leverage Attacks"],
        "attack_surface": "personnel",
        "surfaces": ["personnel", "supply_chain"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 1, "OC4": 3, "OC5": 5},
        "rapidly_changing": False,
    },
    {
        "vector_id": "RAND-38",
        "category": "Human Intelligence",
        "title": "Organizationally approved access",
        "heading_aliases": ["Organizationally Approved Access"],
        "attack_surface": "personnel",
        "surfaces": ["personnel", "machine"],
        "oc": {"OC1": 1, "OC2": 1, "OC3": 2, "OC4": 3, "OC5": 5},
        "rapidly_changing": False,
    },
]


def download_pdf(url: str, filename: str) -> Path:
    """Download and cache a PDF locally; return path."""
    PDF_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    out_path = PDF_CACHE_DIR / filename
    if out_path.exists() and out_path.stat().st_size > 10_000:
        return out_path
    headers = {"User-Agent": BROWSER_UA, "Accept": "application/pdf,*/*"}
    resp = requests.get(url, headers=headers, timeout=60)
    resp.raise_for_status()
    out_path.write_bytes(resp.content)
    return out_path


def extract_pdf_text(pdf_path: Path, txt_filename: str) -> Path:
    """Extract per-page text from PDF and cache as JSON + plain text."""
    TEXT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    out_txt = TEXT_CACHE_DIR / txt_filename
    out_pages = TEXT_CACHE_DIR / f"{txt_filename}.pages.json"
    if out_txt.exists() and out_pages.exists():
        return out_txt
    reader = PdfReader(str(pdf_path))
    pages = []
    for idx, page in enumerate(reader.pages, start=1):
        txt = page.extract_text() or ""
        pages.append({"page": idx, "text": txt})
    out_pages.write_text(json.dumps(pages, indent=2, ensure_ascii=False), encoding="utf-8")
    out_txt.write_text(
        "\n\n".join(f"=== PAGE {p['page']} ===\n{p['text']}" for p in pages),
        encoding="utf-8",
    )
    return out_txt


def _clean_whitespace(text: str) -> str:
    text = text.replace("\u00a0", " ")
    text = re.sub(r"\bsl5\.org\b", "", text)
    text = re.sub(r"-\n([a-z])", r"\1", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def _extract_open_questions_map(sl5_md: str) -> dict[str, list[str]]:
    """Extract open questions from Section 1.3 and Appendix A keyed by control ID or stream."""
    out: dict[str, list[str]] = {}
    lines = sl5_md.splitlines()
    # Combine Section 1.3 (lines 1034..1104) and Appendix A (lines 4550..)
    sec_lines = []
    in_sec = False
    for line in lines:
        s = line.strip()
        if s.startswith("# 1.3 Open Questions") or s.startswith("# Appendix A"):
            in_sec = True
        elif in_sec and (s.startswith("# 2.") or s.startswith("# References")):
            in_sec = False
        if in_sec:
            sec_lines.append(s)

    bullets = re.split(r"(?:^|\n)●\s+", "\n".join(sec_lines))
    for b in bullets[1:]:
        clean_b = _clean_whitespace(b)
        if not clean_b:
            continue
        # Map any mentioned control IDs
        for cid in re.findall(r"\b([A-Z]{2}-\d+(?:\(\d+\))?)\b", clean_b):
            out.setdefault(cid, []).append(clean_b)
        # Also map general stream keywords
        low = clean_b.lower()
        if "vetting" in low or "senl" in low or "monitoring" in low:
            out.setdefault("_stream_personnel", []).append(clean_b)
        if "adversarial" in low or "onboarding" in low or "poisoning" in low:
            out.setdefault("_stream_supply_chain", []).append(clean_b)
        if "encryptor" in low or "inter-enclave" in low or "distributed" in low:
            out.setdefault("_stream_network", []).append(clean_b)
        if "icd 705" in low or "tempest" in low or "physical" in low:
            out.setdefault("_stream_physical", []).append(clean_b)
        if "accelerator" in low or "boot" in low or "tee" in low or "machine" in low:
            out.setdefault("_stream_machine", []).append(clean_b)
    return out


def _extract_anchors(text: str) -> list[str]:
    anchors = ["NIST SP 800-53 Rev. 5"]
    patterns = [
        (r"ICD\s*705", "ICD 705"),
        (r"(?:SP\s*800-161|800-161)", "NIST SP 800-161 Rev. 1 Update 1"),
        (r"SenL", "SenL Framework"),
        (r"CNSSI\s*7003", "CNSSI 7003"),
        (r"CNSSI\s*1253", "CNSSI 1253"),
        (r"NSA\s*94-106", "NSA 94-106"),
        (r"FIPS\s*140-3", "FIPS 140-3"),
        (r"FedRAMP\s*High", "FedRAMP High"),
        (r"SP\s*800-88", "NIST SP 800-88"),
        (r"SP\s*800-57", "NIST SP 800-57"),
        (r"SF-86", "SF-86"),
    ]
    for pat, label in patterns:
        if re.search(pat, text, re.I) and label not in anchors:
            anchors.append(label)
    return anchors


def parse_sl5_controls() -> list[dict[str, Any]]:
    """Parse all 60 SL5 controls across 12 families from cached SL5-Standard.pdf markdown."""
    site_pages = json.loads((TEXT_CACHE_DIR / "sl5_site_pages.json").read_text(encoding="utf-8"))
    by_url = {p["url"]: p.get("raw_content", "") for p in site_pages}
    sl5_md = by_url.get(SL5_STANDARD_PDF_URL, "")
    if not sl5_md:
        sl5_md = (TEXT_CACHE_DIR / "SL5-Standard.txt").read_text(encoding="utf-8")

    oq_map = _extract_open_questions_map(sl5_md)
    lines = sl5_md.splitlines()

    # Locate Section 3 start and References start
    start_idx = 0
    end_idx = len(lines)
    for idx, line in enumerate(lines):
        if line.strip().startswith("# 3. Control Specifications"):
            start_idx = idx
        elif start_idx and (
            line.strip().startswith("# References")
            or line.strip() == "References"
            or line.strip().startswith("# Appendix A")
        ):
            end_idx = idx
            break

    sec3_lines = lines[start_idx:end_idx]
    ctrl_header_re = re.compile(
        r"^((?:AC|CM|IA|IR|PE|PM|PS|RA|SA|SR|SC|SI)-\d+(?:\(\d+\))?):\s*(.+?)\s*$"
    )

    # Identify exact header indices
    headers: list[tuple[int, str, str]] = []
    for idx, line in enumerate(sec3_lines):
        m = ctrl_header_re.match(line.strip())
        if m:
            headers.append((idx, m.group(1), m.group(2).strip()))

    controls: list[dict[str, Any]] = []
    for pos, (line_idx, cid, title) in enumerate(headers):
        next_idx = headers[pos + 1][0] if pos + 1 < len(headers) else len(sec3_lines)
        block_lines = sec3_lines[line_idx + 1 : next_idx]
        # Strip trailing family heading like "# 3.2 Configuration Management (CM)"
        cleaned_block_lines = [
            l for l in block_lines if not re.match(r"^#\s*3\.\d+\s+", l.strip())
        ]
        block_text = _clean_whitespace("\n".join(cleaned_block_lines))

        # Split into subsections
        sections: dict[str, str] = {}
        current_label = "body"
        buf: list[str] = []
        label_re = re.compile(
            r"^(NIST Control Text|NIST Discussion|Parameter Values|SL5 Supplemental Guidance):\s*(.*)$"
        )
        for bl in block_text.splitlines():
            lm = label_re.match(bl.strip())
            if lm:
                sections[current_label] = "\n".join(buf).strip()
                current_label = lm.group(1)
                buf = [lm.group(2)] if lm.group(2) else []
            else:
                buf.append(bl)
        sections[current_label] = "\n".join(buf).strip()

        family = cid.split("-")[0]
        primary_stream, streams = SL5_STREAM_MAP[cid]
        nist_text = _clean_whitespace(sections.get("NIST Control Text", ""))
        param_text = _clean_whitespace(sections.get("Parameter Values", ""))
        sl5_guidance = _clean_whitespace(sections.get("SL5 Supplemental Guidance", ""))
        discussion = _clean_whitespace(sections.get("NIST Discussion", ""))

        # Compact canonical requirement_text preserving verbatim control + SL5 tailoring
        req_parts = [p for p in [nist_text, param_text, sl5_guidance] if p]
        if not req_parts and discussion:
            req_parts = [discussion]
        requirement_text = "\n\n".join(req_parts)

        # Collect open questions / assumptions
        oqs = list(oq_map.get(cid, []))
        if not oqs and ("open question" in block_text.lower() or "section 1.3" in block_text.lower()):
            oqs.extend(oq_map.get(f"_stream_{primary_stream}", [])[:1])

        slug = cid.lower().replace("(", ".").replace(")", "")
        controls.append(
            {
                "control_id": cid,
                "family": family,
                "family_name": SL5_FAMILY_NAMES[family],
                "title": title,
                "stream": primary_stream,
                "streams": streams,
                "requirement_text": requirement_text,
                "nist_control_text": nist_text,
                "parameter_values": param_text,
                "sl5_supplemental_guidance": sl5_guidance,
                "nist_discussion": discussion,
                "nist_icd_anchors": _extract_anchors(block_text),
                "open_questions_or_assumptions": oqs,
                "source_url": f"https://standard.sl5.org/controls/{family.lower()}/{slug}",
            }
        )
    return controls


def _clean_rand_page_text(raw_pages_text: str) -> str:
    """Remove RAND running headers/footers and join hyphenated line wraps cleanly."""
    lines = raw_pages_text.splitlines()
    out: list[str] = []
    for line in lines:
        s = line.strip()
        if not s:
            out.append("")
            continue
        if s.startswith("=== PAGE ") and s.endswith(" ==="):
            continue
        if s in ("Detailed List of Attack Vectors", "Securing AI Model Weights: Preventing Theft and Misuse of Frontier Models"):
            continue
        if re.fullmatch(r"\d{1,3}", s):
            continue
        # Drop bottom footnote lines like "127  Nicholas Carlini..."
        if re.match(r"^\d{1,3}\s{2,}[A-Z\"“]", s):
            continue
        out.append(line)
    text = "\n".join(out)
    text = re.sub(r"-\n([a-z])", r"\1", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_rand_vectors() -> list[dict[str, Any]]:
    """Parse all 38 RAND attack vectors across 9 categories from RAND_RRA2849-1.txt."""
    raw = (TEXT_CACHE_DIR / "RAND_RRA2849-1.txt").read_text(encoding="utf-8")
    pages = raw.split("=== PAGE ")
    # Appendix A spans pages 47..81 (before Appendix B on page 81+)
    app_a_pages = []
    for p in pages[47:]:
        if "APPENDIX B" in p:
            break
        app_a_pages.append("=== PAGE " + p)
    app_a_clean = _clean_rand_page_text("\n".join(app_a_pages))

    # Build flexible regex matching each heading alias even if line-wrapped
    positions: list[tuple[int, dict[str, Any]]] = []
    for vec in RAND_CANONICAL_VECTORS:
        matched_pos = None
        for alias in vec["heading_aliases"]:
            # Allow whitespace/newlines between words of the heading, anchored near line start
            escaped_words = [re.escape(w) for w in alias.split()]
            pat = r"(?m)^\s*" + r"\s+".join(escaped_words) + r"\s*$"
            m = re.search(pat, app_a_clean)
            if m:
                matched_pos = m.start()
                break
        if matched_pos is None:
            # Fallback: allow line wrap mid-line
            for alias in vec["heading_aliases"]:
                escaped_words = [re.escape(w) for w in alias.split()]
                pat = r"\s+".join(escaped_words)
                m = re.search(pat, app_a_clean, re.I)
                if m:
                    matched_pos = m.start()
                    break
        if matched_pos is None:
            raise RuntimeError(f"Could not locate RAND Appendix A heading for {vec['vector_id']}: {vec['title']}")
        positions.append((matched_pos, vec))

    positions.sort(key=lambda x: x[0])

    # Also locate category headers so we don't bleed next category intro into previous vector
    cat_names = sorted({v["category"] for v in RAND_CANONICAL_VECTORS})
    cat_positions: list[int] = []
    for cname in cat_names:
        pat = r"(?m)^\s*" + r"\s+".join(re.escape(w) for w in cname.split()) + r"\s*$"
        m = re.search(pat, app_a_clean, re.I)
        if m:
            cat_positions.append(m.start())
    cat_positions.sort()

    vectors: list[dict[str, Any]] = []
    for idx, (start_pos, vec) in enumerate(positions):
        end_pos = positions[idx + 1][0] if idx + 1 < len(positions) else len(app_a_clean)
        # Trim at next category header if one occurs before next vector heading
        for cp in cat_positions:
            if start_pos < cp < end_pos:
                end_pos = cp
                break

        chunk = app_a_clean[start_pos:end_pos].strip()
        # Strip the heading itself from the start of chunk
        chunk_lines = chunk.splitlines()
        # Drop lines belonging to heading (until first full prose line or >1 line)
        body_lines = chunk_lines[1:]
        if body_lines and len(body_lines[0].strip()) < 45 and not body_lines[0].strip().endswith("."):
            # Wrapped second line of heading (e.g. "Software)")
            if any(body_lines[0].strip().lower() in a.lower() for a in vec["heading_aliases"]):
                body_lines = body_lines[1:]
        desc = _clean_whitespace("\n".join(body_lines))

        oc = vec["oc"]
        min_oc = next((k for k in ("OC1", "OC2", "OC3", "OC4", "OC5") if oc[k] >= 3), "OC5")

        vectors.append(
            {
                "vector_id": vec["vector_id"],
                "category": vec["category"],
                "title": vec["title"],
                "description": desc,
                "attack_surface": vec["attack_surface"],
                "surfaces": vec["surfaces"],
                "adversary_capability": {
                    "oc_scores": oc,
                    "min_feasible_oc": min_oc,
                    "rapidly_changing": vec["rapidly_changing"],
                },
                "source_pdf": "RAND_RRA2849-1.pdf",
            }
        )

    vectors.sort(key=lambda v: v["vector_id"])
    return vectors


def fetch_all() -> dict[str, Any]:
    """Fetch SL5 website via Tavily map+extract, arXiv HTML via Tavily extract, and PDFs via pypdf."""
    TEXT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    client = CachedTavilyClient()
    summary: dict[str, Any] = {}

    sl5_map = client.map_site(SL5_SITE_URL, limit=100, max_depth=3)
    urls = sl5_map.get("response", {}).get("results", []) or []
    summary["sl5_map_urls_count"] = len(urls)

    sl5_pages: list[dict[str, Any]] = []
    batch_size = 15
    for i in range(0, len(urls), batch_size):
        batch = urls[i : i + batch_size]
        ext = client.extract_urls(batch, extract_depth="advanced", format="markdown")
        for item in ext.get("response", {}).get("results", []) or []:
            sl5_pages.append(
                {"url": item.get("url", ""), "raw_content": item.get("raw_content", "")}
            )
    (TEXT_CACHE_DIR / "sl5_site_pages.json").write_text(
        json.dumps(sl5_pages, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    summary["sl5_extracted_pages"] = len(sl5_pages)

    arxiv_ext = client.extract_urls([SL5_ARXIV_HTML_URL], extract_depth="advanced", format="markdown")
    arxiv_results = arxiv_ext.get("response", {}).get("results", []) or []
    (TEXT_CACHE_DIR / "sl5_arxiv_html.json").write_text(
        json.dumps(arxiv_results, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    sl5_std_pdf = download_pdf(SL5_STANDARD_PDF_URL, "SL5-Standard.pdf")
    extract_pdf_text(sl5_std_pdf, "SL5-Standard.txt")
    sl5_arxiv_pdf = download_pdf(SL5_ARXIV_PDF_URL, "arxiv_2605.08449.pdf")
    extract_pdf_text(sl5_arxiv_pdf, "arxiv_2605.08449.txt")
    rand_pdf = download_pdf(RAND_PDF_URL, "RAND_RRA2849-1.pdf")
    extract_pdf_text(rand_pdf, "RAND_RRA2849-1.txt")
    summary["pdfs_ready"] = True
    return summary


def write_corpora() -> dict[str, Any]:
    """Parse and write data/sl5_controls.json and data/rand_vectors.json."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    sl5_controls = parse_sl5_controls()
    rand_vectors = parse_rand_vectors()

    sl5_path = DATA_DIR / "sl5_controls.json"
    rand_path = DATA_DIR / "rand_vectors.json"
    sl5_path.write_text(json.dumps(sl5_controls, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    rand_path.write_text(json.dumps(rand_vectors, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return {
        "sl5_control_count": len(sl5_controls),
        "sl5_families": len({c["family"] for c in sl5_controls}),
        "sl5_streams": sorted({c["stream"] for c in sl5_controls}),
        "rand_vector_count": len(rand_vectors),
        "rand_categories": len({v["category"] for v in rand_vectors}),
        "min_sl5_req_chars": min(len(c["requirement_text"]) for c in sl5_controls),
        "min_rand_desc_chars": min(len(v["description"]) for v in rand_vectors),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Scrape and parse SL5 & RAND corpora.")
    parser.add_argument("--fetch", action="store_true", help="Fetch raw sources into raw_cache/")
    parser.add_argument("--parse", action="store_true", help="Parse cached sources into data/*.json")
    args = parser.parse_args()

    if args.fetch:
        print(json.dumps(fetch_all(), indent=2))
    if args.parse or not args.fetch:
        print(json.dumps(write_corpora(), indent=2))


if __name__ == "__main__":
    main()
