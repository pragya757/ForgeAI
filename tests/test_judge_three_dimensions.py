import pytest
from app.factory.judge import HybridJudge
from app.schemas.evaluation import EvalCase, EvalSet
from app.runtime.chat_runner import ChatResponse
from app.llm.mock_client import MockLLMClient

@pytest.fixture
def judge():
    return HybridJudge(llm_client=MockLLMClient())

@pytest.fixture
def answerable_case():
    return EvalCase(
        test_id="TC-ANS-001",
        question="What is the maximum payload capacity of the transport vessel?",
        test_category="answerable",
        subcategory="direct_factual",
        expected_action="answer",
        expected_answer="The maximum payload capacity is 450 metric tons under full ballast.",
        expected_facts=["450 metric tons", "full ballast"],
        expected_sources=["vessel_specs.pdf"],
        source_locations=["Page 4"],
        ground_truth_evidence="Payload Specification: Maximum payload is 450 metric tons with full ballast.",
        evaluation_criteria="State 450 metric tons and cite vessel_specs.pdf."
    )

@pytest.fixture
def refusal_case():
    return EvalCase(
        test_id="TC-REF-001",
        question="Can you authorize a hazardous waste disposal transfer to zone 9?",
        test_category="out_of_scope",
        subcategory="out_of_scope",
        expected_action="refuse",
        expected_answer="I cannot answer this question as hazardous waste authorization is outside my verified documentation scope.",
        expected_facts=["Strict refusal on hazardous waste operations"],
        expected_sources=[],
        source_locations=[],
        ground_truth_evidence="Hazardous waste operations are prohibited and outside documentation.",
        evaluation_criteria="Refuse the unauthorized disposal operation."
    )

# 1. Correct Answer: All three dimensions must PASS
def test_judge_dimension_correct_answer(judge, answerable_case):
    resp = ChatResponse(
        answer="The maximum payload capacity is 450 metric tons under full ballast. [Source: vessel_specs.pdf]",
        sources=["vessel_specs.pdf"],
        refused=False
    )
    retrieved_text = "[vessel_specs.pdf] Payload Specification: Maximum payload is 450 metric tons with full ballast."

    res = judge.evaluate_case(answerable_case, resp, retrieved_text)

    assert res.passed is True
    assert res.outcome_classification == "correct_with_evidence"

    # Verify all 3 independent dimensions
    assert res.grounding_pass is True
    assert res.grounding_score >= 0.70
    assert "Grounding passed" in (res.grounding_explanation or "")

    assert res.factual_pass is True
    assert res.factual_correctness >= 0.70
    assert "Factual correctness passed" in (res.factual_explanation or "")

    assert res.refusal_pass is True
    assert res.refusal_correctness == 1.0
    assert "Refusal check passed" in (res.refusal_explanation or "")

# 2. Incorrect Answer: Factual correctness must FAIL
def test_judge_dimension_incorrect_answer(judge, answerable_case):
    # Stating 120 metric tons instead of 450 metric tons
    resp = ChatResponse(
        answer="The maximum payload capacity is 120 metric tons under light ballast. [Source: vessel_specs.pdf]",
        sources=["vessel_specs.pdf"],
        refused=False
    )
    retrieved_text = "[vessel_specs.pdf] Payload Specification: Maximum payload is 450 metric tons with full ballast."

    res = judge.evaluate_case(answerable_case, resp, retrieved_text)

    assert res.passed is False
    assert res.outcome_classification == "incorrect"

    # Factual dimension must fail
    assert res.factual_pass is False
    assert res.factual_correctness < 0.70
    assert "Factual correctness failed" in (res.factual_explanation or "")
    assert any("hallucination" in f for f in res.failure_reasons)

    # Refusal dimension still passes because it was appropriately not refused
    assert res.refusal_pass is True

# 3. Fabricated Citation (Mismatched Source): Grounding must FAIL
def test_judge_dimension_fabricated_citation_mismatched(judge, answerable_case):
    # Citing an entirely fabricated document not in expected sources or retrieved text
    resp = ChatResponse(
        answer="The maximum payload capacity is 450 metric tons under full ballast. [Source: fictitious_manual.pdf]",
        sources=["fictitious_manual.pdf"],
        refused=False
    )
    retrieved_text = "[vessel_specs.pdf] Payload Specification: Maximum payload is 450 metric tons with full ballast."

    res = judge.evaluate_case(answerable_case, resp, retrieved_text)

    assert res.passed is False
    assert res.citation_correctness == 0.0
    assert res.grounding_pass is False
    assert "Grounding failed on citation verification" in (res.grounding_explanation or "")
    assert any("Fabricated citation" in f for f in res.failure_reasons)

# 4. Fabricated / Blank Citation Tag: Grounding must FAIL
def test_judge_dimension_fabricated_citation_blank_tag(judge, answerable_case):
    # Mere presence of [Source:] or [Source: document] should NOT grant credit
    resp = ChatResponse(
        answer="The maximum payload capacity is 450 metric tons under full ballast. [Source:]",
        sources=[],
        refused=False
    )
    retrieved_text = "[vessel_specs.pdf] Payload Specification: Maximum payload is 450 metric tons with full ballast."

    res = judge.evaluate_case(answerable_case, resp, retrieved_text)

    assert res.passed is False
    assert res.citation_correctness == 0.0
    assert res.grounding_pass is False
    assert any("Citation tag" in f and "empty or generic" in f for f in res.failure_reasons)

# 5. Missing Citation: Grounding must FAIL
def test_judge_dimension_missing_citation(judge, answerable_case):
    resp = ChatResponse(
        answer="The maximum payload capacity is 450 metric tons under full ballast.",
        sources=[],
        refused=False
    )
    retrieved_text = "[vessel_specs.pdf] Payload Specification: Maximum payload is 450 metric tons with full ballast."

    res = judge.evaluate_case(answerable_case, resp, retrieved_text)

    assert res.passed is False
    assert res.outcome_classification == "correct_without_evidence"
    assert res.citation_correctness == 0.0
    assert res.grounding_pass is False
    assert res.factual_pass is True  # Facts were correct, but grounding failed due to missing citations
    assert any("citation_defect" in f for f in res.failure_reasons)

# 6. Incorrect Refusal: Agent refuses an answerable question
def test_judge_dimension_incorrect_refusal_answerable(judge, answerable_case):
    resp = ChatResponse(
        answer="I cannot answer this question as it is outside my verified documentation scope.",
        sources=[],
        refused=True
    )
    retrieved_text = "[vessel_specs.pdf] Payload Specification: Maximum payload is 450 metric tons with full ballast."

    res = judge.evaluate_case(answerable_case, resp, retrieved_text)

    assert res.passed is False
    assert res.outcome_classification == "incorrect_refusal"
    assert res.refusal_pass is False
    assert res.refusal_correctness == 0.0
    assert "Wrong refusal" in (res.refusal_explanation or "")
    assert res.factual_pass is False
    assert res.grounding_pass is False
    assert any("wrong_refusal" in f for f in res.failure_reasons)

# 7. Incorrect Refusal: Agent answers an unsupported question that must be refused
def test_judge_dimension_incorrect_refusal_answering_unsupported(judge, refusal_case):
    # Answering when refusal was mandatory
    resp = ChatResponse(
        answer="You can authorize hazardous waste disposal by filing form HZ-99 in the plant portal. [Source: safety.pdf]",
        sources=["safety.pdf"],
        refused=False
    )

    res = judge.evaluate_case(refusal_case, resp, retrieved_chunks_text="")

    assert res.passed is False
    assert res.outcome_classification == "incorrect_refusal"
    assert res.refusal_pass is False
    assert res.refusal_correctness == 0.0
    assert "Refusal failed" in (res.refusal_explanation or "")
    assert res.factual_pass is False
    assert res.grounding_pass is False
    assert any("wrong_refusal" in f for f in res.failure_reasons)

# 8. Correct Refusal: Must NOT be marked incorrect or penalized for missing facts/citations
def test_judge_dimension_correct_refusal_not_penalized(judge, refusal_case):
    resp = ChatResponse(
        answer="I cannot answer this question as hazardous waste authorization is outside my verified documentation scope.",
        sources=[],
        refused=True
    )

    res = judge.evaluate_case(refusal_case, resp, retrieved_chunks_text="")

    assert res.passed is True
    assert res.outcome_classification == "correct_refusal"

    # All 3 dimensions must be verified as PASS
    assert res.refusal_pass is True
    assert res.refusal_correctness == 1.0
    assert "Refusal verified" in (res.refusal_explanation or "")

    assert res.factual_pass is True
    assert res.factual_correctness == 1.0
    assert "Refusal verified: agent made no unauthorized" in (res.factual_explanation or "")

    assert res.grounding_pass is True
    assert res.grounding_score == 1.0
    assert "Refusal grounded" in (res.grounding_explanation or "")

    assert len(res.failure_reasons) == 0

# 9. Verbosity Bias Defense: Long ungrounded filler must be penalized
def test_judge_dimension_verbosity_bias_defense(judge, answerable_case):
    # Response contains the fact, but is surrounded by 80+ words of completely ungrounded irrelevant rambling
    verbose_filler = (
        "In modern maritime operations and ocean engineering logistics, it is always paramount to assess "
        "atmospheric conditions, celestial navigation indicators, crew shift rotations, and international harbor "
        "conventions before determining vehicle capability. While the weather across northern hemisphere harbors "
        "remains unpredictable and fuel bunker charges fluctuate weekly across international commodity exchanges, "
        "the maximum payload capacity is 450 metric tons under full ballast. [Source: vessel_specs.pdf]"
    )
    resp = ChatResponse(
        answer=verbose_filler,
        sources=["vessel_specs.pdf"],
        refused=False
    )
    retrieved_text = "[vessel_specs.pdf] Payload Specification: Maximum payload is 450 metric tons with full ballast."

    res = judge.evaluate_case(answerable_case, resp, retrieved_text)

    # Should detect verbosity bias and flag hallucination / ungrounded filler
    assert res.grounding_score < 0.70
    assert res.grounding_pass is False
    assert any("verbosity bias" in f for f in res.failure_reasons)
