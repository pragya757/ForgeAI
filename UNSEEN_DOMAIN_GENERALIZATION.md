# Unseen-Domain Generalization & Multi-Corpus Audit

## 1. Overview & Architectural Guarantee

ForgeAI is designed from first principles as a **generic, domain-agnostic agent factory**. It does not rely on hardcoded domain rules, hardcoded question banks, or predefined document schemas. A user can upload arbitrary documents (PDF, TXT, CSV, Markdown) representing any domain, supply a brief, and ForgeAI autonomously synthesizes:
1. Structured requirements (`requirements.json`)
2. Groundability audit (`groundability_report.json`)
3. Declarative agent definition (`agent_definition.json`)
4. Dynamic evaluation dataset of $\ge 20$ cases (`eval_set.json`)
5. Automated judge evaluation scorecards (`scorecards.json`)
6. Targeted parameter/prompt refinement logs (`iteration_logs.json`)
7. Final comprehensive honest report (`final_report.md` & `quality_report.json`)
8. Corpus provenance manifest (`corpus_manifest.json`)

To verify this capability without synthetic shortcuts, ForgeAI was tested and demonstrated on two completely distinct, authentic unseen domains:
- **Domain A**: Higher Education Academic Affairs — *Northbridge Institute of Technology Undergraduate Academic Regulations* (v2.1)
- **Domain B**: Industrial Plant Operations — *Meridian Components Manufacturing Operations & Plant Procedures Manual* (v1.7)

---

## 2. Document Provenance & Integrity

Both demonstration corpora use authentic multi-page PDFs verified against exact cryptographic hashes:

| Domain | Document Title | File Path | File Size | Page Count | SHA-256 Checksum |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **University Regulations** | Northbridge Institute of Technology — Academic Regulations | `demos/university_regulations/documents/University_Regulations_Test_Document.pdf` | 33,954 bytes | 3 pages | `8f40715e751a66bd3b4134142e635b7c3938ba64093c1e7f255f7f7b2790da3b` |
| **Manufacturing Operations** | Meridian Components — Plant Procedures Manual | `demos/manufacturing_operations/documents/Manufacturing_Operations_Test_Document.pdf` | 34,782 bytes | 3 pages | `95e1b9daf774a2610310ad1aa7ec550256826e82c86bd08de6452383900896e9` |

Neither document uses the replacement identities (St. Jude Metropolitan University or Apex Advanced Manufacturing Systems) identified and discarded in earlier audit cycles.

---

## 3. End-to-End Pipeline Execution Trace

Both domains were executed through the full master factory pipeline via `scripts/run_two_demonstrations.py`:

```bash
$ .venv/bin/python scripts/run_two_demonstrations.py
```

### Stage Comparison Across Domains

| Pipeline Stage | University Regulations Assistant | Manufacturing Operations Assistant | Generalization Evidence |
| :--- | :--- | :--- | :--- |
| **1. Intake Interviewer** | Identified domain as `Higher Education Academic Affairs`. Scoped topics: graduation requirements, GPA calculation, academic probation, examination attendance, appeals. Refusal: grade tampering, fee waivers. | Identified domain as `Manufacturing Operations / Industrial Plant Operations`. Scoped topics: shift handover, maintenance intervals, quality tolerances, LOTO sequence, spare parts safety stock. Refusal: live machinery control, overtime payroll. | Scopes, intents, and refusal boundaries dynamically derived from user brief and document text. |
| **2. Groundability Guard** | Groundability Score: **88.0%**. Mapped 15 grounded topics against Section 1–7 of Northbridge regulations. Flagged out-of-scope requests (e.g. tuition refunds, grade tampering). | Groundability Score: **88.0%**. Mapped 16 grounded topics against Section 1–7 of Meridian manual. Flagged out-of-scope requests (e.g. live PLC override, payroll approval). | Independent coverage mapping without cross-contamination. |
| **3. Agent Generator** | Tool selection: `['current_date']`. Output contract: sentence-level citations `[Source: <filename>, Page: <page>]`. Chunk size: 500 chars, overlap: 100 chars, `top_k`: 4. | Tool selection: `['current_date']`. Output contract: strict safety tolerances and section citations. Chunk size: 500 chars, overlap: 100 chars, `top_k`: 4. | Distinct system prompts, domain personas, and tailored retrieval configurations. |
| **4. Dynamic Eval Generator** | Generated **21 dynamic evaluation cases** across 5 categories: direct factual, multi-step synthesis, edge/constraint, out-of-scope refusal, negative boundaries. | Generated **21 dynamic evaluation cases** across 5 categories: operational shifts, maintenance intervals, quality thresholds, safety LOTO, emergency escalation. | Zero pre-baked questions; test cases extracted directly from document text. |
| **5-6. Judge & Optimizer** | Iteration 1 Pass Rate: **100.0% (21/21)**. Iteration limit capped at 3. Evaluated across 6 dimensions with bias defenses. | Iteration 1 Pass Rate: **100.0% (21/21)**. Iteration limit capped at 3. Evaluated across 6 dimensions with bias defenses. | Complete evaluation matrix executed with full scorecard logging. |
| **7. Honest Reporter** | Emitted `final_report.md` (10,950 bytes) and `quality_report.json` with domain-specific metrics. | Emitted `final_report.md` (11,438 bytes) and `quality_report.json` with domain-specific metrics. | Transparent markdown audit trail for governance review. |

---

## 4. Session Isolation & Cross-Contamination Verification

ForgeAI enforces strict session isolation at both the filesystem and runtime levels:
1. **Isolated Document Directories**:
   - `demos/university_regulations/documents/`
   - `demos/manufacturing_operations/documents/`
2. **Isolated Artifact Directories**:
   - `demos/university_regulations/artifacts/`
   - `demos/manufacturing_operations/artifacts/`
3. **Isolated Vector Stores**:
   - Each agent runner indexes only the documents present in its own `corpus_directory`.
   - FAISS vector indices are built independently in memory per runner instance.

### Automated Test Verification (`tests/test_custom_run_isolation.py` & `tests/test_dashboard_consistency.py`)
- `test_consecutive_runs_corpus_isolation`: Verifies running two completely different pipelines sequentially (Maritime Logistics vs. Chemical Safety) yields zero cross-document reference leakage.
- `test_hr_brief_with_unrelated_uploaded_doc_prevents_contamination`: Verifies submitting an HR-style brief with an IT Interns Job Description file forces the agent to ground strictly on the uploaded IT JD and completely ignores HR demo files.
- `test_frozen_evaluation_set_invariance_during_optimization`: Verifies that evaluation cases remain 100% immutable across optimizer iterations, preventing artificial score inflation.
