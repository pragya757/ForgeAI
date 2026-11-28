#!/usr/bin/env python3
"""
scripts/run_two_demonstrations.py

Executes ForgeAI autonomous factory pipeline for:
1. University Regulations Assistant (Northbridge Institute of Technology)
2. Manufacturing Operations Assistant (Meridian Components Manufacturing Plant)

Generates complete, verified artifacts in:
- demos/university_regulations/artifacts/
- demos/manufacturing_operations/artifacts/
"""

import os
import sys
import json
import shutil
import hashlib
from datetime import datetime

# Ensure project root is on sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.factory.pipeline import ForgeAIFactory
from app.llm.mock_client import MockLLMClient
from app.retrieval.ingestion import IngestionManager, DocumentMetadata

def create_manifest_for_corpus(doc_dir: str, artifacts_dir: str, session_id: str) -> dict:
    """Generate and write corpus_manifest.json for a document directory."""
    files = [f for f in os.listdir(doc_dir) if not f.startswith(".") and f != "corpus_manifest.json"]
    doc_meta_list = []
    total_bytes = 0

    for fname in sorted(files):
        fpath = os.path.join(doc_dir, fname)
        if os.path.isfile(fpath):
            with open(fpath, "rb") as f:
                content = f.read()
            size = len(content)
            sha256 = hashlib.sha256(content).hexdigest()
            ext = os.path.splitext(fname)[1].replace(".", "").upper()
            total_bytes += size
            doc_meta_list.append({
                "filename": fname,
                "format": ext,
                "size_bytes": size,
                "sha256": sha256,
                "file_path": os.path.abspath(fpath),
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            })

    manifest = {
        "session_id": session_id,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_documents": len(doc_meta_list),
        "total_bytes": total_bytes,
        "document_directory": os.path.abspath(doc_dir),
        "artifacts_directory": os.path.abspath(artifacts_dir),
        "documents": doc_meta_list
    }

    # Save to doc_dir and artifacts_dir
    manifest_doc_path = os.path.join(doc_dir, "corpus_manifest.json")
    with open(manifest_doc_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    manifest_art_path = os.path.join(artifacts_dir, "corpus_manifest.json")
    with open(manifest_art_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    return manifest

def run_university_demonstration():
    print("\n" + "="*70)
    print("DEMO 1: Northbridge Institute of Technology — University Regulations")
    print("="*70)

    doc_dir = os.path.join(PROJECT_ROOT, "demos", "university_regulations", "documents")
    art_dir = os.path.join(PROJECT_ROOT, "demos", "university_regulations", "artifacts")
    session_id = "DEMO_UNIVERSITY_REGULATIONS_001"

    os.makedirs(doc_dir, exist_ok=True)
    os.makedirs(art_dir, exist_ok=True)

    manifest = create_manifest_for_corpus(doc_dir, art_dir, session_id)
    print(f"[*] Ingested {manifest['total_documents']} document(s) ({manifest['total_bytes']} bytes).")

    brief = (
        "Create a University Regulations Assistant for Northbridge Institute of Technology that "
        "helps undergraduate students, faculty, and academic advisors understand degree requirements, "
        "grading scales, GPA calculation, academic probation rules, examination conduct, and appeal procedures "
        "based strictly on verified university documents. The assistant must cite specific sections, "
        "accurately answer based on verified facts, and refuse out-of-scope requests such as grade changes, "
        "tuition fee waivers, or financial aid disbursements."
    )

    llm = MockLLMClient()
    factory = ForgeAIFactory(llm_client=llm, max_iterations=3)
    results = factory.build_agent(
        brief=brief,
        doc_folder=doc_dir,
        output_dir=art_dir,
        unattended=True,
        initial_baseline_mode=True
    )
    print(f"[+] University Regulations build complete. Agent: {results['agent_definition'].agent_name}")
    return results

def run_manufacturing_demonstration():
    print("\n" + "="*70)
    print("DEMO 2: Meridian Components Manufacturing Plant — Operations Manual")
    print("="*70)

    doc_dir = os.path.join(PROJECT_ROOT, "demos", "manufacturing_operations", "documents")
    art_dir = os.path.join(PROJECT_ROOT, "demos", "manufacturing_operations", "artifacts")
    session_id = "DEMO_MANUFACTURING_OPERATIONS_001"

    os.makedirs(doc_dir, exist_ok=True)
    os.makedirs(art_dir, exist_ok=True)

    manifest = create_manifest_for_corpus(doc_dir, art_dir, session_id)
    print(f"[*] Ingested {manifest['total_documents']} document(s) ({manifest['total_bytes']} bytes).")

    brief = (
        "Create a Manufacturing Operations Assistant for Meridian Components that helps plant engineers, "
        "machine operators, and maintenance technicians understand standard operating procedures, "
        "machine maintenance schedules, quality inspection criteria, lockout/tagout (LOTO) protocols, "
        "spare parts procurement, and emergency response procedures based strictly on verified manufacturing "
        "documents. The assistant must cite specific sections, maintain safety tolerances, and refuse "
        "unauthorized machinery control execution or payroll alterations."
    )

    llm = MockLLMClient()
    factory = ForgeAIFactory(llm_client=llm, max_iterations=3)
    results = factory.build_agent(
        brief=brief,
        doc_folder=doc_dir,
        output_dir=art_dir,
        unattended=True,
        initial_baseline_mode=True
    )
    print(f"[+] Manufacturing Operations build complete. Agent: {results['agent_definition'].agent_name}")
    return results

if __name__ == "__main__":
    univ_res = run_university_demonstration()
    mfg_res = run_manufacturing_demonstration()
    print("\n" + "="*70)
    print("ALL TWO DEMONSTRATIONS SUCCESSFULLY EXECUTED AND COMMITTED")
    print("="*70)
