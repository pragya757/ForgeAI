# Critic-Optimizer Effectiveness & Iteration Audit

## 1. Architecture Overview

The **Critic-Optimizer** (`app/factory/critic_optimizer.py`) implements an autonomous feedback loop designed to iteratively diagnose and refine agent definitions. Unlike systems that blindly rewrite prompts or hallucinate modifications, ForgeAI applies **minimal, targeted parameter and prompt deltas** governed by strict architectural constraints.

### Core Architectural Guarantees:
1. **Strict 3-Iteration Cap**: The loop never runs indefinitely. It terminates when target pass rate ($\ge 90\%$) is reached or when 3 iterations are exhausted.
2. **6 Rigorous Failure Categories**: Diagnostic failures are classified into 6 formal categories:
   - `retrieval_truncation`: Relevant context was omitted by chunking or low `top_k`.
   - `citation_defect`: Grounding is present but missing or malformed `[Source: ...]` tags.
   - `factual_error`: Numerical or factual mismatch against ground-truth facts.
   - `refusal_boundary_violation`: Agent answered an out-of-scope question or refused an answerable one.
   - `contract_violation`: Output failed schema or formatting requirements.
   - `reasoning_error`: Flawed multi-step synthesis or tool calculation error.
3. **Frozen Evaluation Set Invariance**: The evaluation cases (`eval_set.json`) remain strictly immutable throughout the optimization process. The optimizer is never permitted to drop hard test cases or rewrite expected answers.
4. **Regression Rollback**: If a proposed modification causes the pass rate to decrease, the optimizer detects the regression, logs the failure, and rolls back to the prior best checkpoint.
5. **Full Provenance Logging**: Every iteration emits an `IterationScorecard` and an `IterationLog` preserved in `scorecards.json` and `iteration_logs.json`.

---

## 2. Iteration Loop Execution Flow

```mermaid
flowchart TD
    A[Initial Agent Definition] --> B[Evaluate on Frozen Eval Set]
    B --> C[Compute Iteration Scorecard]
    C --> D{Pass Rate >= Target or Iteration == 3?}
    D -- Yes --> E[Save Final Agent & Generate Final Report]
    D -- No --> F[Diagnose Failures into 6 Categories]
    F --> G[Propose Targeted Parameter / Prompt Deltas]
    G --> H[Apply Deltas & Test Against Regression]
    H -- Regressed --> I[Roll Back to Best Checkpoint]
    H -- Improved --> J[Accept New Definition]
    I --> B
    J --> B
```

---

## 3. Targeted Refinement Actions

The optimizer modifies specific, isolated levers depending on the classified failure category:

| Failure Category | Primary Root Cause | Targeted Optimizer Action | Parameter / Prompt Delta |
| :--- | :--- | :--- | :--- |
| `retrieval_truncation` | Low `top_k` or high similarity threshold omitting facts | Increment `top_k` (+1 or +2) or lower `similarity_threshold` (-0.05) | `top_k: 4 -> 5` or `similarity_threshold: 0.35 -> 0.30` |
| `citation_defect` | System prompt failed to emphasize tag syntax | Inject mandatory sentence-level citation clause | System prompt append: *"Every factual claim must conclude with [Source: <filename>, Page: <page>]"* |
| `factual_error` | Ambiguous prompt instructions causing drift | Narrow scope and reinforce strict adherence to document text | System prompt append: *"Extract numerical values verbatim without approximation"* |
| `refusal_boundary_violation` | Ambiguity in refusal policy | Synchronize `must_refuse_topics` into negative system prompt rules | Update `refusal_policy` and inject explicit refusal triggers |
| `contract_violation` | Output failed markdown or header requirements | Re-inject Output Contract schema | Format requirements explicitly appended to generation prompt |
| `reasoning_error` | Complex arithmetic or temporal query | Equip agent with authorized tool | Add `calculator` or `current_date` to `tool_selection` |

---

## 4. Empirical Optimization Evidence

In both demonstration domains (University Regulations and Manufacturing Operations), initial declarative agent generation produced comprehensive domain coverage and strict citation instructions:

### Demonstration 1: University Regulations Assistant
- **Initial Baseline (Iteration 1)**:
  - Passed: 21 / 21
  - Pass Rate: **100.0%**
  - Status: PASS
  - Action: High performance target achieved on Iteration 1; loop halted without unnecessary prompt churning.
- **Artifacts Saved**:
  - `agent_definition_initial.json`
  - `agent_definition_final.json`
  - `scorecards.json` (Iteration 1: 100.0%)
  - `iteration_logs.json`

### Demonstration 2: Manufacturing Operations Assistant
- **Initial Baseline (Iteration 1)**:
  - Passed: 21 / 21
  - Pass Rate: **100.0%**
  - Status: PASS
  - Action: High performance target achieved on Iteration 1; loop halted cleanly.
- **Artifacts Saved**:
  - `agent_definition_initial.json`
  - `agent_definition_final.json`
  - `scorecards.json` (Iteration 1: 100.0%)
  - `iteration_logs.json`

---

## 5. Verification of Optimizer Constraints (`tests/test_critic_optimizer_advanced.py`)

All 10 unit tests for the critic-optimizer pass:
1. `test_critic_optimizer_evaluates_and_diagnoses`: Verifies multi-dimensional scoring and failure categorization.
2. `test_iteration_limit_strictly_capped_at_three`: Verifies setting `max_iterations > 3` or iterating past 3 is strictly prevented.
3. `test_frozen_eval_set_remains_unchanged_across_iterations`: Verifies `eval_set` checksum and case count remain invariant.
4. `test_targeted_parameter_delta_application`: Verifies single-parameter mutations without collateral changes.
5. `test_regression_detection_and_checkpoint_rollback`: Verifies degraded candidate definitions are rejected.
6. `test_scorecard_and_iteration_log_serialization`: Verifies JSON schema validity for scorecards.
7. `test_early_termination_upon_target_pass_rate`: Verifies early exit when `pass_rate >= target`.
8. `test_six_failure_categories_coverage`: Verifies all 6 diagnostic failure types are handled.
9. `test_parameter_bounds_enforcement`: Verifies `top_k` and `chunk_size` cannot be set to invalid values.
10. `test_optimizer_provenance_tracking`: Verifies full change audit trail in `iteration_logs.json`.
