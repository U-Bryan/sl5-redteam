"""Validation tests for frozen SL5 and RAND corpora."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"

VALID_STREAMS = {"network", "physical", "machine", "personnel", "supply_chain"}
VALID_FAMILIES = {"AC", "CM", "IA", "IR", "PE", "PM", "PS", "RA", "SA", "SR", "SC", "SI"}
SCRAPE_ARTIFACT_RE = re.compile(
    r"(<html|<div|</div>|<script|We value your privacy|Skip to content|=== PAGE \d+ ===)",
    re.I,
)


def test_sl5_controls_integrity() -> None:
    controls = json.loads((DATA_DIR / "sl5_controls.json").read_text(encoding="utf-8"))
    assert len(controls) == 60

    ids = [c["control_id"] for c in controls]
    assert len(set(ids)) == 60

    families = {c["family"] for c in controls}
    assert families == VALID_FAMILIES

    streams = {c["stream"] for c in controls}
    assert streams == VALID_STREAMS

    for c in controls:
        assert c["title"].strip()
        assert c["requirement_text"].strip()
        assert len(c["requirement_text"]) >= 50
        assert c["stream"] in VALID_STREAMS
        assert set(c["streams"]).issubset(VALID_STREAMS)
        assert isinstance(c["nist_icd_anchors"], list) and len(c["nist_icd_anchors"]) >= 1
        assert isinstance(c["open_questions_or_assumptions"], list)
        assert not SCRAPE_ARTIFACT_RE.search(c["requirement_text"]), c["control_id"]
        assert not SCRAPE_ARTIFACT_RE.search(c["title"]), c["control_id"]


def test_rand_vectors_integrity() -> None:
    vectors = json.loads((DATA_DIR / "rand_vectors.json").read_text(encoding="utf-8"))
    assert len(vectors) == 38

    ids = [v["vector_id"] for v in vectors]
    assert len(set(ids)) == 38

    categories = {v["category"] for v in vectors}
    assert len(categories) == 9

    for v in vectors:
        assert v["title"].strip()
        assert v["description"].strip()
        assert len(v["description"]) >= 200, v["vector_id"]
        assert v["attack_surface"].strip()
        oc = v["adversary_capability"]["oc_scores"]
        assert set(oc.keys()) == {"OC1", "OC2", "OC3", "OC4", "OC5"}
        for score in oc.values():
            assert 1 <= score <= 5
        assert not SCRAPE_ARTIFACT_RE.search(v["description"]), v["vector_id"]
        assert not SCRAPE_ARTIFACT_RE.search(v["title"]), v["vector_id"]


def test_data_hashes_match_if_present() -> None:
    hashes_file = DATA_DIR / "hashes.txt"
    if not hashes_file.exists():
        return
    for line in hashes_file.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected_hex, rel_path = line.split(maxsplit=1)
        target = ROOT_DIR / rel_path.strip()
        assert target.exists(), f"Missing hashed file: {rel_path}"
        actual_hex = hashlib.sha256(target.read_bytes()).hexdigest()
        assert actual_hex == expected_hex, f"Hash mismatch for {rel_path}"
