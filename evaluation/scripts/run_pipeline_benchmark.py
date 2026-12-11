"""Benchmark the evidence pipeline without Neo4j or ground truth."""

import json
import sys
import time
import hashlib
import platform
import subprocess
import threading
import traceback

from pathlib import Path
from collections import Counter

import psutil

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT))

from src.integration.evidence_pipeline import EvidencePipeline
from src.graph.graph_builder import (
    prepare_document_nodes,
    prepare_damage_nodes
)

from metrics import latency_metrics


MANIFEST = ROOT / "evaluation/datasets/manifest.json"

OUTPUT = ROOT / "results/evaluation/pipeline"

PROCESS = psutil.Process()


def sha256(path):

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def write_json(path, payload):

    path.write_text(
        json.dumps(
            payload,
            indent=2,
            ensure_ascii=False
        ) + "\n",
        encoding="utf-8"
    )


def memory_mib():

    return PROCESS.memory_info().rss / 1024**2


def main():

    if OUTPUT.exists():

        raise FileExistsError(
            "Benchmark output already exists. "
            "Refusing to overwrite results."
        )

    manifest = json.loads(
        MANIFEST.read_text(encoding="utf-8")
    )

    entries = manifest["claims"]

    assert len(entries) == 60

    assert len({
        item["claim_id"] for item in entries
    }) == 60

    # Validate every source before starting the benchmark.

    for entry in entries:

        source = (ROOT / entry["source_ref"]).resolve()

        assert source.is_relative_to(
            ROOT / "data/evaluation"
        )

        assert entry["is_synthetic"] is True

        for filename, digest in entry["files"].items():

            assert Path(filename).name == filename

            path = source.parent / filename

            assert not path.is_symlink()
            assert path.is_file()
            assert sha256(path) == digest

    OUTPUT.mkdir(parents=True)

    stores_dir = OUTPUT / "evidence_stores"
    stores_dir.mkdir()

    records = []
    failures = []

    source_counts = Counter()
    consistency_counts = Counter()
    document_status_counts = Counter()
    issue_counts = Counter()
    readiness_counts = Counter()

    latencies = []

    initial_memory = memory_mib()
    memory_samples = [initial_memory]

    stop_monitor = threading.Event()

    def monitor_memory():

        while not stop_monitor.wait(0.02):

            memory_samples.append(memory_mib())

    monitor = threading.Thread(
        target=monitor_memory,
        daemon=True
    )

    monitor.start()

    print("=" * 70)
    print("VERICLAIM INDEPENDENT PIPELINE BENCHMARK")
    print("=" * 70)

    benchmark_start = time.perf_counter()

    try:

        start = time.perf_counter()

        pipeline = EvidencePipeline()

        initialization_ms = (
            time.perf_counter() - start
        ) * 1000

        for index, entry in enumerate(entries, start=1):

            claim_id = entry["claim_id"]

            source = ROOT / entry["source_ref"]

            claim = json.loads(
                source.read_text(encoding="utf-8")
            )

            assert claim["claim_id"] == claim_id

            start = time.perf_counter()

            try:

                store, documents = pipeline.process(
                    claim=claim,
                    source_ref=entry["source_ref"],
                    is_synthetic=True
                )

                pipeline.validator.validate_store(store)

                evidences = store["evidences"]

                ids = {
                    evidence["evidence_id"]
                    for evidence in evidences
                }

                assert len(ids) == len(evidences)

                document_nodes = prepare_document_nodes(
                    store
                )

                damage_nodes = prepare_damage_nodes(
                    store
                )

                latency_ms = (
                    time.perf_counter() - start
                ) * 1000

                latencies.append(latency_ms)

                counts = Counter(
                    evidence["source_type"]
                    for evidence in evidences
                )

                source_counts.update(counts)

                status = store["consistency"]["status"]

                consistency_counts[status] += 1

                issues = store["consistency"]["issues"]

                issue_counts.update(issues)

                for document in documents:

                    document_status_counts[
                        document.get("status", "unspecified")
                    ] += 1

                readiness = {
                    "R01_evidence_available": {
                        "ev-form-incident-date",
                        "ev-pdf-estimate-date"
                    }.issubset(ids),

                    "R02_evidence_available": {
                        "ev-form-declared-amount",
                        "ev-pdf-estimate-amount"
                    }.issubset(ids),

                    "R03_declaration_available": (
                        "ev-form-declared-damage" in ids
                    ),

                    "R03_damage_nodes_available": (
                        len(damage_nodes) > 0
                    ),

                    "R04_document_candidates_available": (
                        len({
                            node["document_id"]
                            for node in document_nodes
                        }) >= 2
                    )
                }

                for name, available in readiness.items():

                    readiness_counts[name] += int(available)

                record = {
                    "claim_id": claim_id,
                    "status": "success",
                    "latency_ms": latency_ms,
                    "evidence_count": len(evidences),
                    "evidence_types": dict(counts),
                    "processed_documents": len(documents),
                    "document_nodes": len(document_nodes),
                    "damage_nodes": len(damage_nodes),
                    "consistency": status,
                    "issues": issues,
                    "evidence_readiness": readiness
                }

                records.append(record)

                write_json(
                    stores_dir / f"{claim_id}.json",
                    {
                        "evidence_store": store,
                        "document_results": documents,
                        "document_nodes": document_nodes,
                        "damage_nodes": damage_nodes
                    }
                )

                print(
                    f"[{index:02d}/60] {claim_id} | "
                    f"Evidence: {len(evidences):2d} | "
                    f"PDF: {len(documents)} | "
                    f"{status:<12} | "
                    f"{latency_ms:.2f} ms"
                )

            except Exception as error:

                failures.append({
                    "claim_id": claim_id,
                    "error_type": type(error).__name__,
                    "error": str(error),
                    "traceback": traceback.format_exc()
                })

                print(
                    f"[{index:02d}/60] {claim_id} | "
                    f"FAILED: {error}"
                )

    finally:

        stop_monitor.set()
        monitor.join()

    elapsed = time.perf_counter() - benchmark_start

    memory_samples.append(memory_mib())

    summary = {
        "experiment": "independent_evidence_pipeline",
        "git_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            text=True
        ).strip(),
        "architecture": platform.machine(),
        "manifest_sha256": sha256(MANIFEST),
        "is_synthetic": True,
        "ground_truth_accessed": False,
        "neo4j_accessed": False,
        "total_claims": len(entries),
        "successful_claims": len(records),
        "failed_claims": len(failures),
        "success_rate": len(records) / len(entries),
        "total_evidences": sum(source_counts.values()),
        "evidence_distribution": dict(source_counts),
        "processed_documents": sum(
            record["processed_documents"]
            for record in records
        ),
        "document_status_distribution": dict(
            document_status_counts
        ),
        "consistency_distribution": dict(
            consistency_counts
        ),
        "evidence_readiness": dict(readiness_counts),
        "issue_distribution": dict(issue_counts),
        "initialization_ms": initialization_ms,
        "latency": (
            latency_metrics(latencies)
            if latencies else None
        ),
        "first_successful_claim_latency_ms": (
            latencies[0] if latencies else None
        ),
        "total_runtime_seconds": elapsed,
        "successful_claims_per_second": (
            len(records) / elapsed
        ),
        "memory": {
            "initial_rss_mib": initial_memory,
            "peak_sampled_rss_mib": max(memory_samples),
            "final_rss_mib": memory_mib(),
            "sampling_interval_ms": 20
        }
    }

    write_json(OUTPUT / "summary.json", summary)
    write_json(OUTPUT / "records.json", records)
    write_json(OUTPUT / "failures.json", failures)

    print("\n" + "=" * 70)
    print("PIPELINE BENCHMARK SUMMARY")
    print("=" * 70)

    print(json.dumps(summary, indent=2))

    print("\nResults saved:", OUTPUT)

    print("Ground truth accessed: NO")
    print("Neo4j accessed: NO")

    print("\nPIPELINE BENCHMARK: COMPLETED")

    if failures:

        raise SystemExit(1)


if __name__ == "__main__":
    main()
