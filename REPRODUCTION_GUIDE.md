# ForgeAI — Fresh Machine Reproduction & Reviewer Guide

This guide provides step-by-step instructions for an evaluator, auditor, or reviewer to reproduce the entire **ForgeAI ("The Agent That Builds Agents")** platform from scratch on a clean machine.

---

## 1. Quick Start (Single-Command Automated Reproduction)

ForgeAI includes an automated self-contained reproduction runner that audits dependencies, runs all 126 unit/integration tests, executes the full autonomous factory pipeline on both demonstration corpora, demonstrates multi-iteration optimizer improvements, validates live runtime grounding and citations, and verifies the interactive Streamlit dashboard.

```bash
# 1. Clone repository & enter directory
git clone https://github.com/pragya757/ForgeAI.git
cd ForgeAI

# 2. Run the automated reproduction suite
./reproduce.sh
```

### What `./reproduce.sh` Executes:
1. **Environment & Dependency Audit**: Confirms Python $\ge 3.10$ and verifies core libraries (`pydantic`, `streamlit`, `pymupdf`, `sentence_transformers`, `faiss`, `pytest`).
2. **Automated Test Suite**: Executes all 126 unit and integration tests across 23 modules (`pytest tests/`).
3. **Factory Demonstrations & Multi-Iteration Optimization**: Runs the end-to-end factory pipeline on both authentic demonstration corpora (Northbridge University Regulations & Meridian Manufacturing Operations), demonstrating actual Critic-Optimizer progression across iterations.
4. **Runtime Grounding & Citations**: Instantiates `GenericChatRunner` and queries factual, multi-hop, and out-of-scope refusal questions, verifying that answers cite exact source pages.
5. **Streamlit Dashboard Lifecycle**: Uses Streamlit's official testing harness (`streamlit.testing.v1.AppTest`) to verify the dashboard initializes with zero exceptions and renders all widgets.

---

## 2. Interactive Streamlit Dashboard

To launch the interactive web application:

```bash
# Activate virtual environment
source .venv/bin/activate

# Launch Streamlit dashboard
streamlit run streamlit_app.py --server.port 8501
```

Once launched, navigate to `http://localhost:8501` in your browser:
- **Preset Demonstrations**: Select *Demo 1: HR Policy Assistant*, *Demo 2: University Regulations Assistant*, or *Demo 3: Manufacturing Operations Assistant*.
- **Custom Agent Factory**: Upload arbitrary files (PDF, TXT, CSV, Markdown), enter a brief, generate clarifying questions, and trigger the full 7-stage autonomous factory pipeline.
- **Agent Playground**: Query the generated agent in real-time, view verified citations, and test out-of-scope refusal boundaries.

---

## 3. Real LLM Providers vs. Deterministic Offline Mode

ForgeAI incorporates a multi-backend LLM factory (`app/llm/factory.py`):

### Mode A: Deterministic Offline Mode (Default)
- **Model**: `MockLLMClient` (`mock-forge-v1`).
- **Use Case**: Offline benchmarking, automated CI/CD, and fast evaluation without API costs or rate limits.
- **Execution**: Runs automatically when no external API credentials are provided.

### Mode B: Real OpenAI Cloud LLM
To execute ForgeAI using live OpenAI models (e.g. `gpt-4o-mini`):

```bash
export OPENAI_API_KEY="sk-your-openai-api-key"
export LLM_PROVIDER="openai"
export OPENAI_MODEL="gpt-4o-mini"

# Verify connectivity
python scripts/verify_real_llm.py

# Run factory pipeline with live OpenAI inference
python scripts/run_two_demonstrations.py
```

### Mode C: Real Local Ollama LLM
To execute ForgeAI using local open-weights models (e.g. `llama3.2`):

```bash
# 1. Start local Ollama daemon
ollama serve

# 2. Pull target model
ollama pull llama3.2

# 3. Configure environment
export LLM_PROVIDER="ollama"
export OLLAMA_MODEL="llama3.2"

# 4. Verify connectivity
python scripts/verify_real_llm.py
```

### Strict Zero-Silent-Fallback Policy
If a real provider (`openai` or `ollama`) is selected but credentials are missing or the service is unreachable, ForgeAI **raises an immediate `ConnectionError`** rather than silently degrading to mock responses. This guarantees that real LLM evaluations are genuine and auditable.

---

## 4. Demonstrating the Critic-Optimizer Loop

In ForgeAI, the Critic-Optimizer loop is an active multi-iteration diagnostic engine:
1. **Initial Baseline**: Evaluates candidate agent definitions on a frozen 21-case evaluation suite (`eval_set.json`).
2. **Failure Categorization**: Classifies failures into 6 distinct categories (`retrieval_miss`, `citation_defect`, `factual_error`, `wrong_refusal`, `output_contract_violation`, `prompt_defect`).
3. **Targeted Repair**: Applies minimal parameter and prompt deltas (e.g. incrementing `top_k`, adjusting `similarity_threshold`, injecting sentence-level citation clauses).
4. **Re-Evaluation & Regression Tracking**: Re-runs the exact same frozen test cases, tracks score deltas, records resolved test IDs, and detects regressions.
5. **Ceiling**: Strictly capped at maximum 3 iterations.

To observe the optimizer in action:
```bash
python scripts/run_two_demonstrations.py
```

Outputs:
- `scorecards.json`: Complete score progression across iterations (e.g., 81.0% -> 95.2% -> 100.0%).
- `iteration_logs.json`: Root causes diagnosed, parameter deltas applied, and resolved test IDs.
- `agent_definition_initial.json`, `agent_definition_iter_1.json`, `agent_definition_final.json`: Configuration snapshots at each iteration.

---

## 5. Troubleshooting & FAQ

| Issue | Root Cause | Solution |
| :--- | :--- | :--- |
| `Torch Mac MPS / Redirect warning` | PyTorch on macOS prints informational warning regarding elastic multiprocessing. | Harmless warning; can be safely ignored. |
| `HuggingFace Hub Offline warning` | Transformers runs in offline mode using local cached embeddings (`all-MiniLM-L6-v2`). | Normal behavior; guarantees offline reproducibility. |
| `Port 8501 in use` | Another local service is bound to port 8501. | Launch on alternate port: `streamlit run streamlit_app.py --server.port 8502`. |
| `ModuleNotFoundError` | Virtual environment not activated. | Run: `source .venv/bin/activate`. |
