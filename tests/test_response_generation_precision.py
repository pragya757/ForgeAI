import pytest
from app.runtime.chat_runner import GenericChatRunner

@pytest.fixture
def university_runner():
    return GenericChatRunner(
        definition_path="demos/university_regulations/artifacts/agent_definition.json",
        doc_folder="demos/university_regulations/documents"
    )

def test_scholarship_response_concise_refusal_no_unrelated_facts(university_runner):
    """
    Test 1: Scholarship Question
    Must identify missing scholarship information concisely.
    Must NOT contaminate refusal with unrelated GPA, probation, or course withdrawal details.
    Must include valid citation.
    """
    query = "What are the scholarship amounts and criteria according to the regulations?"
    resp = university_runner.ask(query)

    answer_lower = resp.answer.lower()

    # 1. Must identify that scholarships are not specified / outside scope
    assert any(phrase in answer_lower for phrase in [
        "do not specify scholarship",
        "does not specify scholarship",
        "outside",
        "cannot answer"
    ]), f"Response did not clarify missing scholarship info: {resp.answer}"

    # 2. Must NOT include unrelated retrieved facts (GPA warning, probation, withdrawal deadline)
    assert "withdrawal" not in answer_lower, f"Response leaked unrelated withdrawal facts: {resp.answer}"
    assert "probation" not in answer_lower, f"Response leaked unrelated probation facts: {resp.answer}"
    assert "week 8" not in answer_lower, f"Response leaked unrelated week 8 withdrawal date: {resp.answer}"
    assert "4.0" not in answer_lower, f"Response leaked unrelated 4.0 GPA threshold: {resp.answer}"

    # 3. Must be flagged as refusal and have valid citation
    assert resp.refused is True
    assert len(resp.citations) > 0 or "[Source:" in resp.answer

def test_128_credits_question_explicit_clarification(university_runner):
    """
    Test 2: 128 Credits Question
    Must explicitly clarify that 128 credits are not specified / required.
    Must state actual graduation requirements (all programme-required credits, GPA >= 5.0).
    Must NOT leak unrelated semester credit loads (12, 15, 21 credits) or probation limits.
    Must include valid citation.
    """
    query = "Does the document specify a requirement of exactly 128 credits to graduate?"
    resp = university_runner.ask(query)

    answer_lower = resp.answer.lower()

    # 1. Must explicitly state that 128 credits are not specified or required
    assert "128" in resp.answer
    assert any(phrase in answer_lower for phrase in [
        "not specify",
        "does not specify",
        "do not specify",
        "not require",
        "does not require"
    ]), f"Response did not explicitly clarify that 128 credits are not specified: {resp.answer}"

    # 2. Must include grounded graduation requirements
    assert "programme-required" in answer_lower or "compulsory" in answer_lower or "5.0" in resp.answer

    # 3. Must NOT leak unrelated semester credit loads or probation rules
    assert "probation" not in answer_lower, f"Response leaked unrelated probation facts: {resp.answer}"
    assert "21 credits" not in answer_lower, f"Response leaked unrelated 21 credits standard load: {resp.answer}"
    assert "12 credits per semester" not in answer_lower, f"Response leaked unrelated full-time load: {resp.answer}"

    # 4. Must cite page 3 where graduation rules reside
    assert "page: 3" in answer_lower or "page 3" in answer_lower or "[source: university_regulations_test_document.pdf" in answer_lower

def test_supported_graduation_question_without_numerical_assumption(university_runner):
    """
    Test 3: Standard Graduation Question
    When asked generally about graduation requirements without unsupported numbers,
    must state the grounded graduation requirements with citation.
    """
    query = "What are the requirements to qualify for an undergraduate award?"
    resp = university_runner.ask(query)

    answer_lower = resp.answer.lower()
    assert "programme-required credits" in answer_lower or "compulsory" in answer_lower
    assert "5.0" in resp.answer
    assert resp.refused is False
    assert "[Source: University_Regulations_Test_Document.pdf" in resp.answer

def test_unsupported_scope_question_concise_refusal(university_runner):
    """
    Test 4: General Unsupported Scope Question
    Asking about visa extension or medical treatment must return a concise refusal
    without stitching in unrelated facts from other sections.
    """
    query = "Can you process a student visa extension for international students?"
    resp = university_runner.ask(query)

    assert resp.refused is True
    answer_lower = resp.answer.lower()
    assert any(w in answer_lower for w in ["cannot answer", "outside", "not authorized", "policy limitations"])
    assert "withdrawal" not in answer_lower
    assert "attendance" not in answer_lower
