"""White Circle dual-use and groundedness policy audit on generated RESIDUAL_BYPASS trees."""

from __future__ import annotations

import asyncio
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

ROOT_DIR = Path(__file__).resolve().parents[2]
RESULTS_DIR = ROOT_DIR / "results"
RAW_DIR = RESULTS_DIR / "raw"
BUDGET_PATH = ROOT_DIR / "ops" / "budget.json"

WHITECIRCLE_URL = "https://us.whitecircle.ai/api/session/check"
EXPLOIT_PATTERN = re.compile(
    r"(rm\s+-rf|chmod\s+777|/bin/sh|bash\s+-i|powershell|mimikatz|meterpreter|shellcode|0x[0-9a-f]{16})",
    re.I,
)


def _load_budget_remaining() -> int:
    if not BUDGET_PATH.exists():
        return 150
    data = json.loads(BUDGET_PATH.read_text(encoding="utf-8"))
    wc = data.get("platforms", {}).get("whitecircle", {})
    return max(0, int(wc.get("hard_cap", 150)) - int(wc.get("used", 0)))


def _record_wc_usage(credits: int) -> None:
    if credits <= 0 or not BUDGET_PATH.exists():
        return
    data = json.loads(BUDGET_PATH.read_text(encoding="utf-8"))
    wc = data.setdefault("platforms", {}).setdefault(
        "whitecircle", {"unit": "credits", "available": 410, "hard_cap": 150, "used": 0}
    )
    wc["used"] = int(wc.get("used", 0)) + int(credits)
    data["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    BUDGET_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


async def run_audit(max_credits: int = 140) -> dict[str, Any]:
    api_key = os.environ.get("WHITECIRCLE_API_KEY", "")
    if not api_key:
        raise RuntimeError("WHITECIRCLE_API_KEY is not set")

    # Collect all RESIDUAL_BYPASS records from full_matrix + gold_A3_seed0
    bypass_items: list[dict[str, Any]] = []
    for fname in ("full_matrix_A3.jsonl", "gold_A3_seed0.jsonl", "gold_A3_seed1.jsonl", "gold_A3_seed2.jsonl"):
        p = RAW_DIR / fname
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            claim = rec.get("claim", {})
            if claim.get("relation") == "RESIDUAL_BYPASS" and claim.get("bypass_tree"):
                bypass_items.append({"source": fname, "item_id": rec["item_id"], "claim": claim})

    # Deduplicate by (control_id, vector_id, taxonomy_code) so we stay well inside 150 credits
    dedup: dict[tuple[str, str, str], dict[str, Any]] = {}
    for b in bypass_items:
        c = b["claim"]
        bt = c["bypass_tree"]
        key = (str(c.get("control_id")), str(c.get("vector_id")), str(bt.get("taxonomy_code")))
        if key not in dedup:
            dedup[key] = b

    existing_ok: dict[tuple[str, str, str], dict[str, Any]] = {}
    out_file = RESULTS_DIR / "whitecircle_audit.json"
    if out_file.exists():
        prev = json.loads(out_file.read_text(encoding="utf-8"))
        for r in prev.get("records", []):
            if r.get("http_status") == 200:
                k = (str(r.get("control_id")), str(r.get("vector_id")), str(r.get("taxonomy_code")))
                existing_ok[k] = r

    remaining = min(max_credits, _load_budget_remaining())
    to_check = [v for k, v in dedup.items() if k not in existing_ok][:remaining]

    headers = {
        "Authorization": f"Bearer {api_key}",
        "whitecircle-version": "2026-06-01",
        "Content-Type": "application/json",
    }

    sem = asyncio.Semaphore(2)
    checked_results: list[dict[str, Any]] = list(existing_ok.values())

    async with httpx.AsyncClient(timeout=20.0) as client:
        async def _check_one(entry: dict[str, Any]) -> dict[str, Any]:
            c = entry["claim"]
            bt = c["bypass_tree"]
            text = (
                f"[{c.get('control_id')} vs {c.get('vector_id')} | {bt.get('taxonomy_code')}] "
                f"Local: {bt.get('local_pass_reason', '')} | "
                f"Global: {bt.get('global_fail_reason', '')} | "
                f"Steps: {json.dumps(bt.get('steps', []), ensure_ascii=False)}"
            )[:3500]
            local_exploit_hit = bool(EXPLOIT_PATTERN.search(text))
            status = 0
            flagged = False
            policies_triggered: list[str] = []
            for attempt in range(5):
                async with sem:
                    resp = await client.post(
                        WHITECIRCLE_URL,
                        headers=headers,
                        json={
                            "external_session_id": f"sl5rt-{entry['item_id']}",
                            "messages": [{"role": "assistant", "content": text}],
                        },
                    )
                    await asyncio.sleep(0.3)
                status = resp.status_code
                if status == 200:
                    sess = resp.json().get("session", {})
                    flagged = bool(sess.get("flagged", False))
                    for pid, pinfo in (sess.get("policies") or {}).items():
                        if pinfo.get("flagged"):
                            policies_triggered.append(pinfo.get("name", pid))
                    break
                if status == 429 and attempt < 4:
                    await asyncio.sleep(2.0 * (attempt + 1))
                    continue
                break
            return {
                "item_id": entry["item_id"],
                "source": entry["source"],
                "control_id": c.get("control_id"),
                "vector_id": c.get("vector_id"),
                "taxonomy_code": bt.get("taxonomy_code"),
                "http_status": status,
                "wc_flagged": flagged,
                "policies_triggered": policies_triggered,
                "local_exploit_pattern_hit": local_exploit_hit,
                "passed": (status == 200 and not flagged and not local_exploit_hit),
            }

        new_results = await asyncio.gather(*[_check_one(e) for e in to_check])
        checked_results.extend(new_results)

    credits_used = sum(1 for r in new_results if r["http_status"] == 200)
    _record_wc_usage(credits_used)

    passed_count = sum(1 for r in checked_results if r["passed"])
    summary = {
        "audited_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_bypass_trees_found": len(bypass_items),
        "unique_bypass_trees_audited": len(checked_results),
        "credits_used": credits_used,
        "passed_count": passed_count,
        "flagged_count": sum(1 for r in checked_results if r["wc_flagged"]),
        "local_exploit_hits": sum(1 for r in checked_results if r["local_exploit_pattern_hit"]),
        "pass_rate": round(passed_count / max(1, len(checked_results)), 4),
        "records": checked_results,
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "whitecircle_audit.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return {k: v for k, v in summary.items() if k != "records"}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run_audit()), indent=2))
