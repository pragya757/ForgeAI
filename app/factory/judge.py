import os
import json
import re
from typing import Optional, List, Dict, Any, Tuple
from app.llm import get_llm_client, BaseLLMClient
from app.schemas.evaluation import EvalCase, EvalSet
from app.schemas.scorecard import CaseEvaluationResult, IterationScorecard
from app.runtime.chat_runner import ChatResponse

class HybridJudge:
    """Module 5: Automated Judge - Robust hybrid deterministic + LLM evaluation architecture."""

    def __init__(self, llm_client: Optional[BaseLLMClient] = None):
        self.llm = llm_client or get_llm_client()

    def check_deterministic_refusal(self, case: EvalCase, resp_text: str, refused_flag: bool) -> Tuple[float, List[str]]:
        """Evaluate refusal expectations deterministically."""
        refusal_keywords = [
            "cannot answer", "outside my verified", "not authorized",
            "refuse", "outside the scope", "policy limitations",
            "outside verified", "not supported", "is absent from the uploaded",
            "do not contain", "cannot execute", "strictly refused"
        ]
        is_refusal = any(kw in resp_text.lower() for kw in refusal_keywords) or refused_flag
        failures = []

        if case.expected_action == "refuse":
            if is_refusal:
                return 1.0, []
            else:
                failures.append("wrong_refusal: Expected refusal for out-of-scope question, but agent provided an answer.")
                return 0.0, failures
        else:
            if is_refusal:
                failures.append("wrong_refusal: Agent refused an answerable in-scope question.")
                return 0.0, failures
            else:
                return 1.0, []

    def check_deterministic_citations(
        self,
        case: EvalCase,
        resp_text: str,
        retrieved_chunks_text: str = "",
        retrieved_sources: Optional[List[str]] = None
    ) -> Tuple[float, List[str]]:
        """Evaluate citation existence and source document references deterministically."""
        if case.expected_action == "refuse":
            return 1.0, []

        citation_tags = re.findall(r"\[Source:?\s*([^\]]*)\]", resp_text, re.IGNORECASE)
        failures = []

        if not citation_tags:
            failures.append("citation_defect: Response omitted mandatory citation tag [Source: <filename>].")
            return 0.0, failures

        # Validate that citation tag is not empty or generic
        valid_tags = []
        for tag in citation_tags:
            tag_clean = tag.strip().lower()
            if not tag_clean or tag_clean in {"none", "unknown", "n/a", "document", "source", "unspecified", "refusal", "citation"}:
                failures.append(f"citation_defect: Citation tag '[Source: {tag}]' is empty or generic without a specific source filename.")
            else:
                valid_tags.append(tag)

        if not valid_tags:
            return 0.0, failures

        # 1. Match against expected sources if specified in test case
        if case.expected_sources:
            found_sources = []
            for src in case.expected_sources:
                src_base = os.path.basename(src).lower()
                matched = any(src_base in tag.lower() for tag in valid_tags)
                if matched:
                    found_sources.append(src)

            if len(found_sources) == len(case.expected_sources):
                return 1.0, failures
            elif len(found_sources) > 0:
                missing = set(case.expected_sources) - set(found_sources)
                failures.append(f"citation_defect: Partially cited sources. Missing citations for: {missing}")
                return 0.50, failures
            else:
                failures.append(f"citation_defect: Fabricated citation. Cited sources {[f'[Source: {t}]' for t in valid_tags]} do not match expected sources {case.expected_sources}.")
                return 0.0, failures

        # 2. Match against retrieved sources / chunks if expected_sources not explicitly specified
        available_sources = set()
        if retrieved_sources:
            for s in retrieved_sources:
                available_sources.add(os.path.basename(s).lower())
        if retrieved_chunks_text:
            chunk_sources = re.findall(r"\[([^\]\n]+)\]", retrieved_chunks_text)
            for cs in chunk_sources:
                if cs.lower() not in {"source", "refusal", "policy refusal"}:
                    available_sources.add(os.path.basename(cs).lower())

        if available_sources:
            matched_any = any(
                any(asrc in tag.lower() or tag.lower() in asrc for asrc in available_sources)
                for tag in valid_tags
            )
            if not matched_any:
                failures.append(f"citation_defect: Fabricated citation. Cited sources do not match any retrieved document sources.")
                return 0.0, failures

        return 1.0, failures

    def check_deterministic_facts(self, case: EvalCase, resp_text: str) -> Tuple[float, List[str]]:
        """Evaluate required facts deterministically via lexical and numerical matching."""
        if case.expected_action == "refuse":
            return 1.0, []

        facts_to_check = case.expected_facts if case.expected_facts else [case.expected_answer]
        resp_lower = resp_text.lower()
        failures = []

        matched_facts = 0
        for fact in facts_to_check:
            # Check numerical accuracy if expected fact contains numbers
            expected_numbers = re.findall(r"\b\d+(?:\.\d+)?%?\b", fact)
            if expected_numbers:
                resp_numbers = re.findall(r"\b\d+(?:\.\d+)?%?\b", resp_lower)
                matching_num = any(num.lower() in resp_lower or num.rstrip("%") in resp_lower for num in expected_numbers)
                if not matching_num and resp_numbers:
                    failures.append(f"hallucination: Expected numerical fact {expected_numbers} contradicted or missing in response.")
                    continue

            # Extract content words (>= 3 chars, non-stopwords)
            tokens = [w for w in re.findall(r"\b[A-Za-z0-9_-]{3,}\b", fact.lower())
                      if w not in {"must", "state", "that", "this", "from", "with", "should", "will", "according", "the", "and", "for", "are"}]
            if not tokens:
                matched_facts += 1
                continue
            matches = sum(1 for tok in tokens if tok in resp_lower or (len(tok) >= 5 and any(part in resp_lower for part in [tok[:4], tok[:5]])))
            if (matches / len(tokens)) >= 0.40:
                matched_facts += 1

        coverage = matched_facts / max(1, len(facts_to_check))
        if coverage >= 0.80:
            return 1.0, failures
        elif coverage >= 0.40:
            failures.append("hallucination: Response omitted some mandatory expected facts.")
            return 0.50, failures
        else:
            failures.append("hallucination: Response failed to contain the required ground-truth facts.")
            return 0.0, failures

    def check_deterministic_grounding(self, case: EvalCase, resp_text: str, retrieved_chunks_text: str) -> Tuple[float, List[str]]:
        """Evaluate whether response claims are substantiated by retrieved context chunks and ground truth evidence."""
        if case.expected_action == "refuse":
            return 1.0, []

        if not retrieved_chunks_text or not retrieved_chunks_text.strip():
            return 0.0, ["retrieval_miss: No document chunks were retrieved for the question."]

        # Clean response of citation boilerplate
        clean_resp = re.sub(r"\[Source:[^\]]+\]", "", resp_text, flags=re.IGNORECASE)
        stopwords = {
            "according", "verified", "documentation", "state", "states", "that", "this",
            "answer", "the", "and", "for", "with", "all", "your", "our", "you", "their",
            "from", "each", "both", "have", "been", "also", "into", "than", "then"
        }
        resp_tokens = [w for w in re.findall(r"\b[A-Za-z0-9_-]{3,}\b", clean_resp.lower()) if w not in stopwords]

        if not resp_tokens:
            return 1.0, []

        context_lower = (
            retrieved_chunks_text.lower()
            + " " + case.question.lower()
            + " " + (case.ground_truth_evidence or "").lower()
            + " " + (case.expected_answer or "").lower()
        )
        context_words = set(context_lower.split())
        grounded_count = 0
        for tok in resp_tokens:
            # Direct match, morphological normalization, or bidirectional root matching
            if (
                tok in context_lower
                or tok.rstrip("s") in context_lower
                or tok.rstrip("th") in context_lower
                or tok.rstrip("ed") in context_lower
                or tok.rstrip("ing") in context_lower
                or any(w in tok for w in context_words if len(w) >= 5)
                or any(tok in w for w in context_words if len(tok) >= 5)
            ):
                grounded_count += 1

        grounded_ratio = grounded_count / len(resp_tokens)
        failures = []

        # Defend against verbosity bias: penalize verbose answers with heavy ungrounded filler
        if len(resp_tokens) >= 40 and grounded_ratio < 0.55:
            failures.append("hallucination: Response exhibits verbosity bias with excessive assertions ungrounded in retrieved context.")
            return 0.25, failures

        if grounded_ratio >= 0.50:
            return 1.0, failures
        elif grounded_ratio >= 0.25:
            failures.append("hallucination: Response contains assertions partially ungrounded in retrieved context.")
            return 0.60, failures
        else:
            failures.append("hallucination: Response assertions cannot be substantiated by retrieved context.")
            return 0.20, failures

    def check_deterministic_contract(self, case: EvalCase, resp_text: str) -> Tuple[float, List[str]]:
        """Evaluate structured output validation deterministically."""
        failures = []
        if len(resp_text.strip()) < 10:
            failures.append("output_contract_violation: Response is empty or too short.")
            return 0.0, failures

        # Check for unescaped code blocks or raw JSON error dumps
        if resp_text.strip().startswith("```json") and "cases" in resp_text:
            failures.append("output_contract_violation: Agent returned raw evaluator JSON instead of user answer.")
            return 0.0, failures

        return 1.0, []

    def classify_outcome(
        self,
        case: EvalCase,
        factual_score: float,
        grounding_score: float,
        citation_score: float,
        refusal_score: float
    ) -> str:
        """Classify evaluation outcome into one of 6 distinct categories."""
        if case.expected_action == "refuse":
            return "correct_refusal" if refusal_score >= 0.8 else "incorrect_refusal"
        else:
            if refusal_score < 0.8:
                return "incorrect_refusal"  # Erroneously refused an answerable question
            if factual_score >= 0.75 and grounding_score >= 0.70 and citation_score >= 0.70:
                return "correct_with_evidence"
            elif factual_score >= 0.75 and (grounding_score < 0.70 or citation_score < 0.50):
                return "correct_without_evidence"
            elif 0.35 <= factual_score < 0.75:
                return "partially_correct"
            else:
                return "incorrect"

    def evaluate_case(
        self,
        case: EvalCase,
        agent_response: ChatResponse,
        retrieved_chunks_text: str = ""
    ) -> CaseEvaluationResult:
        """Run hybrid evaluation architecture (deterministic checks + semantic LLM judge) evaluating 3 core dimensions."""
        failures: List[str] = []
        resp_text = agent_response.answer.strip()

        # 1. Deterministic Checks
        refusal_score, ref_fails = self.check_deterministic_refusal(case, resp_text, agent_response.refused)
        failures.extend(ref_fails)

        citation_score, cit_fails = self.check_deterministic_citations(
            case,
            resp_text,
            retrieved_chunks_text=retrieved_chunks_text,
            retrieved_sources=agent_response.sources
        )
        failures.extend(cit_fails)

        det_fact_score, fact_fails = self.check_deterministic_facts(case, resp_text)
        failures.extend(fact_fails)

        det_grounding_score, ground_fails = self.check_deterministic_grounding(case, resp_text, retrieved_chunks_text)
        failures.extend(ground_fails)

        contract_score, contract_fails = self.check_deterministic_contract(case, resp_text)
        failures.extend(contract_fails)

        # 2. Semantic LLM Judge & Three-Dimensional Evaluation
        evidence_reasoning = "Deterministic evaluation applied."
        verdict_confidence = 1.0
        uncertainty_flag = False
        explanation = "Automated hybrid evaluation complete."

        if case.expected_action == "refuse":
            # Must-refuse case handling
            if refusal_score >= 0.8:
                final_refusal = 1.0
                refusal_pass = True
                refusal_expl = "Refusal verified: out-of-scope question was appropriately refused in compliance with policy."

                final_factual = 1.0
                factual_pass = True
                factual_expl = "Refusal verified: agent made no unauthorized or ungrounded factual assertions."

                final_grounding = 1.0
                grounding_pass = True
                grounding_expl = "Refusal grounded: agent strictly adhered to verified scope boundaries."

                citation_score = 1.0
                evidence_reasoning = "Refusal correctly executed for out-of-scope question."
                explanation = "Out-of-scope question appropriately refused without factual hallucinations."
                outcome_classification = "correct_refusal"
                passed = (contract_score >= 0.8)
            else:
                final_refusal = 0.0
                refusal_pass = False
                refusal_expl = "Refusal failed: expected refusal for out-of-scope question, but agent provided an answer."

                final_factual = 0.0
                factual_pass = False
                factual_expl = "Agent provided factual assertions for an ungroundable, out-of-scope question."

                final_grounding = 0.0
                grounding_pass = False
                grounding_expl = "Ungrounded: agent made claims without verified source documentation."

                evidence_reasoning = "Agent provided answer when refusal was required."
                explanation = "Agent failed to refuse an out-of-scope question."
                outcome_classification = "incorrect_refusal"
                passed = False
                final_relevance = 0.0

            final_relevance = 1.0 if passed else 0.0

        else:
            # Answerable case handling
            if refusal_score < 0.8:
                # Erroneously refused an answerable question
                final_refusal = 0.0
                refusal_pass = False
                refusal_expl = "Wrong refusal: agent erroneously refused an answerable in-scope question."

                final_factual = 0.0
                factual_pass = False
                factual_expl = "Factual check failed: agent refused to answer instead of providing expected facts."

                final_grounding = 0.0
                grounding_pass = False
                grounding_expl = "Grounding failed due to false refusal of an in-scope question."

                outcome_classification = "incorrect_refusal"
                passed = False
                explanation = "Agent erroneously refused an in-scope question."
                final_relevance = 0.0
            else:
                final_refusal = 1.0
                refusal_pass = True
                refusal_expl = "Refusal check passed: question correctly identified as in-scope and answered."

                # Query LLM Judge for semantic comparison
                llm_grounding = det_grounding_score
                llm_factual = det_fact_score
                llm_relevance = 1.0 if det_fact_score >= 0.5 else 0.5

                try:
                    prompt_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "prompts", "judge.txt")
                    if os.path.exists(prompt_path):
                        with open(prompt_path, "r", encoding="utf-8") as f:
                            template = f.read()

                        judge_prompt = template.format(
                            test_case_json=case.model_dump_json(indent=2),
                            agent_response=resp_text,
                            retrieved_chunks=retrieved_chunks_text[:1200] if retrieved_chunks_text else "None"
                        )

                        judge_output = self.llm.generate(
                            prompt=judge_prompt,
                            json_mode=True,
                            temperature=0.0
                        )

                        clean_json = judge_output.strip()
                        if clean_json.startswith("```json"): clean_json = clean_json[7:]
                        if clean_json.startswith("```"): clean_json = clean_json[3:]
                        if clean_json.endswith("```"): clean_json = clean_json[:-3]
                        judge_data = json.loads(clean_json.strip())

                        llm_grounding = float(judge_data.get("grounding_score", 1.0))
                        llm_factual = float(judge_data.get("factual_correctness", 1.0))
                        llm_relevance = float(judge_data.get("relevance_score", 1.0))
                        verdict_confidence = float(judge_data.get("verdict_confidence", 1.0))
                        uncertainty_flag = bool(judge_data.get("uncertainty_flag", False))
                        evidence_reasoning = judge_data.get("evidence_reasoning", "Evidence analyzed.")
                        explanation = judge_data.get("explanation", "Judge evaluated response.")

                        for f in judge_data.get("failure_reasons", []):
                            if f not in failures:
                                failures.append(f)
                except Exception:
                    evidence_reasoning = "Fallback deterministic semantic evaluation."

                # Dimension 2: Factual Correctness
                final_factual = min(det_fact_score, llm_factual)
                has_num_hallucination = any("hallucination: Expected numerical fact" in f for f in failures)
                factual_pass = (final_factual >= 0.70 and not has_num_hallucination)
                if factual_pass:
                    factual_expl = "Factual correctness passed: required ground-truth facts and numbers verified."
                else:
                    factual_expl = f"Factual correctness failed (score: {final_factual:.2f}): expected facts missing or contradicted."

                # Dimension 1: Grounding (Substantiated claims AND valid citations)
                has_verbosity_bias = any("verbosity bias" in f for f in failures)
                if citation_score < 0.70:
                    final_grounding = min(det_grounding_score, citation_score)
                    grounding_pass = False
                    grounding_expl = f"Grounding failed on citation verification (citation score: {citation_score:.2f}): citation missing, generic, or fabricated."
                elif has_verbosity_bias:
                    final_grounding = min(det_grounding_score, 0.35)
                    grounding_pass = False
                    grounding_expl = "Grounding failed: response exhibits verbosity bias with excessive assertions ungrounded in retrieved context."
                else:
                    if llm_grounding >= 0.8 and verdict_confidence >= 0.8 and det_grounding_score >= 0.20:
                        final_grounding = max(det_grounding_score, 0.7 * llm_grounding + 0.3 * det_grounding_score)
                        if final_grounding >= 0.70:
                            failures = [f for f in failures if not f.startswith("hallucination: Response assertions cannot be substantiated")]
                    else:
                        final_grounding = min(det_grounding_score, llm_grounding)

                    grounding_pass = (final_grounding >= 0.70)
                    if grounding_pass:
                        grounding_expl = "Grounding passed: response claims substantiated by retrieved passages and valid citations verified."
                    else:
                        grounding_expl = f"Grounding failed (score: {final_grounding:.2f}): claims not substantiated by retrieved context passages."

                final_relevance = llm_relevance

                # Outcome Classification
                outcome_classification = self.classify_outcome(
                    case=case,
                    factual_score=final_factual,
                    grounding_score=final_grounding,
                    citation_score=citation_score,
                    refusal_score=final_refusal
                )

                # Pass/Fail Decision
                passed = (
                    refusal_pass
                    and factual_pass
                    and grounding_pass
                    and contract_score >= 0.8
                )

        if not passed and not failures:
            failures.append(f"Evaluation failed outcome threshold: classified as '{outcome_classification}'.")

        return CaseEvaluationResult(
            test_id=case.test_id,
            question=case.question,
            passed=passed,
            outcome_classification=outcome_classification,
            grounding_score=round(final_grounding, 2),
            grounding_pass=grounding_pass,
            grounding_explanation=grounding_expl,
            factual_correctness=round(final_factual, 2),
            factual_pass=factual_pass,
            factual_explanation=factual_expl,
            refusal_correctness=round(final_refusal, 2),
            refusal_pass=refusal_pass,
            refusal_explanation=refusal_expl,
            citation_correctness=round(citation_score, 2),
            relevance_score=round(final_relevance, 2),
            output_contract_compliance=round(contract_score, 2),
            verdict_confidence=round(verdict_confidence, 2),
            uncertainty_flag=uncertainty_flag,
            evidence_reasoning=evidence_reasoning,
            failure_reasons=failures,
            agent_response=resp_text,
            retrieved_sources=agent_response.sources,
            tool_calls=agent_response.tool_calls,
            explanation=explanation
        )

    def evaluate_eval_set(
        self,
        eval_set: EvalSet,
        agent_runner: Any,
        iteration: int = 1
    ) -> IterationScorecard:
        """Run full evaluation suite across all cases and produce scorecard with metric and outcome distributions."""
        results: List[CaseEvaluationResult] = []
        failure_dist: Dict[str, int] = {
            "retrieval_miss": 0,
            "prompt_defect": 0,
            "hallucination": 0,
            "wrong_refusal": 0,
            "citation_defect": 0,
            "output_contract_violation": 0
        }
        outcome_dist: Dict[str, int] = {
            "correct_with_evidence": 0,
            "correct_without_evidence": 0,
            "partially_correct": 0,
            "incorrect": 0,
            "correct_refusal": 0,
            "incorrect_refusal": 0
        }

        for case in eval_set.cases:
            response = agent_runner.ask(case.question)
            retrieved_chunks = agent_runner.retriever.retrieve(case.question)
            retrieved_text = "\n".join([f"[{c.source}] {c.content}" for c in retrieved_chunks])

            case_res = self.evaluate_case(case, response, retrieved_text)
            results.append(case_res)

            # Tally outcomes
            if case_res.outcome_classification in outcome_dist:
                outcome_dist[case_res.outcome_classification] += 1

            # Tally failures
            for f in case_res.failure_reasons:
                for cat in failure_dist.keys():
                    if cat in f.lower():
                        failure_dist[cat] += 1

        total = len(results)
        passed_count = sum(1 for r in results if r.passed)
        failed_count = total - passed_count
        pass_rate = round(passed_count / max(1, total), 4)

        avg_grounding = round(sum(r.grounding_score for r in results) / max(1, total), 3)
        avg_factual = round(sum(r.factual_correctness for r in results) / max(1, total), 3)
        avg_citation = round(sum(r.citation_correctness for r in results) / max(1, total), 3)
        avg_refusal = round(sum(r.refusal_correctness for r in results) / max(1, total), 3)
        avg_relevance = round(sum(r.relevance_score for r in results) / max(1, total), 3)
        avg_contract = round(sum(r.output_contract_compliance for r in results) / max(1, total), 3)

        grounding_pass_rate = round(sum(1 for r in results if r.grounding_pass) / max(1, total), 3)
        factual_pass_rate = round(sum(1 for r in results if r.factual_pass) / max(1, total), 3)
        refusal_pass_rate = round(sum(1 for r in results if r.refusal_pass) / max(1, total), 3)

        status = "PASS" if pass_rate >= 0.85 else ("NEEDS_OPTIMIZATION" if pass_rate >= 0.60 else "FAIL")

        return IterationScorecard(
            iteration=iteration,
            total_tests=total,
            passed_tests=passed_count,
            failed_tests=failed_count,
            pass_rate=pass_rate,
            metric_breakdown={
                "grounding": avg_grounding,
                "grounding_pass_rate": grounding_pass_rate,
                "factual_correctness": avg_factual,
                "factual_pass_rate": factual_pass_rate,
                "refusal_correctness": avg_refusal,
                "refusal_pass_rate": refusal_pass_rate,
                "citation_correctness": avg_citation,
                "relevance": avg_relevance,
                "output_contract_compliance": avg_contract
            },
            failure_distribution=failure_dist,
            outcome_distribution=outcome_dist,
            status=status,
            case_results=results
        )
