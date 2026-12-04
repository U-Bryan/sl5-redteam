"""Detached CPU Modal runner for SL5-RedTeam gold and full_matrix benchmarks."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
from pathlib import Path

import modal

app = modal.App("sl5-redteam-runner")

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install(
        "anthropic>=0.40.0",
        "openai>=1.50.0",
        "mistralai>=1.2.0",
        "tavily-python>=0.5.0",
        "pydantic>=2.7.0",
        "rapidfuzz>=3.9.0",
        "httpx>=0.27.0",
        "requests>=2.32.0",
    )
    .env({"PYTHONPATH": "/root/app"})
    .add_local_dir("sl5rt", remote_path="/root/app/sl5rt")
    .add_local_dir("data", remote_path="/root/app/data")
    .add_local_dir("ops", remote_path="/root/app/ops")
)

runs_volume = modal.Volume.from_name("sl5rt-runs", create_if_missing=True)
keys_secret = modal.Secret.from_name("sl5rt-keys")


def _prepare_env() -> Path:
    os.chdir("/root/app")
    if "/root/app" not in sys.path:
        sys.path.insert(0, "/root/app")
    Path("/vol/results/raw").mkdir(parents=True, exist_ok=True)
    Path("/root/app/results").mkdir(parents=True, exist_ok=True)
    raw_link = Path("/root/app/results/raw")
    if not raw_link.exists():
        raw_link.symlink_to("/vol/results/raw")
    return Path("/vol/results")


@app.function(
    image=image,
    secrets=[keys_secret],
    volumes={"/vol/results": runs_volume},
    timeout=3600,
    cpu=2.0,
)
def run_gold_remote(
    arms: str = "A0,A1,A2,A3,A4",
    seeds: int = 3,
    temperature: float = 0.3,
) -> dict:
    """Run N=120 gold benchmark on Modal CPU container."""
    import argparse

    vol_dir = _prepare_env()
    from sl5rt.run_benchmark import main_async
    args = argparse.Namespace(
        mode="gold",
        arms=arms,
        seeds=seeds,
        temperature=temperature,
        top_k=8,
    )
    summary = asyncio.run(main_async(args))
    shutil.copy("/root/app/ops/budget.json", vol_dir / "budget_gold.json")
    (vol_dir / "summary_gold.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    runs_volume.commit()
    return summary


@app.function(
    image=image,
    secrets=[keys_secret],
    volumes={"/vol/results": runs_volume},
    timeout=7200,
    cpu=2.0,
)
def run_full_matrix_remote(top_k: int = 8) -> dict:
    """Run full 60x38 candidate retrieval + A3 Notary (zero Anthropic calls) on Modal."""
    import argparse

    vol_dir = _prepare_env()
    from sl5rt.run_benchmark import main_async
    args = argparse.Namespace(
        mode="full_matrix",
        arms="A3",
        seeds=1,
        temperature=0.0,
        top_k=top_k,
    )
    summary = asyncio.run(main_async(args))
    shutil.copy("/root/app/ops/budget.json", vol_dir / "budget_full_matrix.json")
    (vol_dir / "summary_full_matrix.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    runs_volume.commit()
    return summary


@app.local_entrypoint()
def main(
    mode: str = "check",
    arms: str = "A0,A1,A2,A3,A4",
    seeds: int = 3,
    temperature: float = 0.3,
    top_k: int = 8,
) -> None:
    if mode == "check":
        print("Modal app sl5-redteam-runner ready (modes: gold, full_matrix).")
        return
    if mode == "gold":
        res = run_gold_remote.remote(arms=arms, seeds=seeds, temperature=temperature)
        print(json.dumps(res, indent=2))
    elif mode == "full_matrix":
        res = run_full_matrix_remote.remote(top_k=top_k)
        print(json.dumps(res, indent=2))
    else:
        raise ValueError(f"Unsupported mode: {mode}")
