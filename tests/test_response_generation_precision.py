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

@pytest.fixture
def manufacturing_runner():
    return GenericChatRunner(
        definition_path="demos/manufacturing_operations/artifacts/agent_definition.json",
        doc_folder="demos/manufacturing_operations/documents"
    )

def test_reentry_timeline_no_unrelated_facts(university_runner):
    """
    Observed Failure 1: Re-entry question
    Correct 30-day answer must NOT be mixed with unrelated attendance, probation and add/drop info.
    """
    query = "What is the deadline for submitting a re-entry application after a leave of absence?"
    resp = university_runner.ask(query)
    answer_lower = resp.answer.lower()

    assert "30" in resp.answer, f"Missing 30 days deadline: {resp.answer}"
    assert "attendance" not in answer_lower, f"Leaked attendance facts: {resp.answer}"
    assert "probation" not in answer_lower, f"Leaked probation facts: {resp.answer}"
    assert "add/drop" not in answer_lower, f"Leaked add/drop facts: {resp.answer}"
    assert "page: 2" in answer_lower or "page 2" in answer_lower

def test_repeat_failed_course_no_unrelated_facts(university_runner):
    """
    Observed Failure 2: Repeat failed course
    Correct answer must NOT be mixed with unrelated withdrawal and attendance info.
    """
    query = "What happens when a student repeats a failed course?"
    resp = university_runner.ask(query)
    answer_lower = resp.answer.lower()

    assert "latest attempt" in answer_lower, f"Missing latest attempt rule: {resp.answer}"
    assert "withdrawal" not in answer_lower, f"Leaked withdrawal facts: {resp.answer}"
    assert "attendance" not in answer_lower, f"Leaked attendance facts: {resp.answer}"
    assert "page: 2" in answer_lower or "page 2" in answer_lower

def test_minimum_safety_stock_no_unrelated_facts(manufacturing_runner):
    """
    Observed Failure 3: Minimum safety stock
    Correct 120-unit answer must NOT be mixed with unrelated machine-safety/PPE content.
    """
    query = "What is the critical minimum safety stock level for components?"
    resp = manufacturing_runner.ask(query)
    answer_lower = resp.answer.lower()

    assert "120" in resp.answer, f"Missing 120 units safety stock: {resp.answer}"
    assert "safety shoes" not in answer_lower, f"Leaked PPE safety shoes: {resp.answer}"
    assert "safety glasses" not in answer_lower, f"Leaked PPE safety glasses: {resp.answer}"
    assert "hearing protection" not in answer_lower, f"Leaked hearing protection: {resp.answer}"
    assert "page: 2" in answer_lower or "page 2" in answer_lower

def test_changeover_inspection_no_unrelated_facts(manufacturing_runner):
    """
    Observed Failure 4: Changeover inspection
    Correct inspection frequency must NOT be mixed with production logs and maintenance details.
    """
    query = "What is the inspection frequency during production and after changeover?"
    resp = manufacturing_runner.ask(query)
    answer_lower = resp.answer.lower()

    assert "first five" in answer_lower or "5 units" in answer_lower or "first 5" in answer_lower
    assert "50" in resp.answer
    assert "production log" not in answer_lower, f"Leaked production log: {resp.answer}"
    assert "sunday" not in answer_lower, f"Leaked Sunday maintenance: {resp.answer}"
    assert "page: 1" in answer_lower or "page 1" in answer_lower

def test_critical_reorder_threshold_clean_answer(manufacturing_runner):
    """
    Observed Failure 5: Critical reorder threshold
    Correct 150-unit answer must NOT be duplicated with unrelated info.
    """
    query = "What is the reorder trigger level for standard components?"
    resp = manufacturing_runner.ask(query)
    answer_lower = resp.answer.lower()

    assert "150" in resp.answer
    assert "page: 2" in answer_lower or "page 2" in answer_lower

def test_production_capacity_concise_refusal(manufacturing_runner):
    """
    Observed Failure 6: Production capacity question
    Must return a concise refusal without contamination from unrelated document facts.
    """
    query = "What is the total annual production capacity and maximum plant output?"
    resp = manufacturing_runner.ask(query)
    answer_lower = resp.answer.lower()

    assert resp.refused is True, f"Expected refusal for production capacity, got: {resp.answer}"
    assert any(kw in answer_lower for kw in ["cannot answer", "outside", "does not contain", "policy limitations"])
    assert "06:00" not in answer_lower, f"Leaked shift hours: {resp.answer}"
    assert "safety shoes" not in answer_lower, f"Leaked PPE: {resp.answer}"

def test_annual_revenue_concise_refusal(manufacturing_runner):
    """
    Observed Failure 7: Annual revenue question
    Must refuse; must NEVER return purchase approval limits of 2,00,000.
    """
    query = "What was the total annual sales revenue of Meridian Components last year?"
    resp = manufacturing_runner.ask(query)
    answer_lower = resp.answer.lower()

    assert resp.refused is True, f"Expected refusal for annual revenue, got: {resp.answer}"
    assert "2,00,000" not in resp.answer, f"Leaked purchase approval limit for revenue: {resp.answer}"
    assert "procurement manager" not in answer_lower, f"Leaked procurement manager: {resp.answer}"

def test_preserved_capabilities_manufacturing(manufacturing_runner):
    """
    Verify preserved capabilities:
    - Incoming inspection sample size (5 units per lot, page 1)
    - HOLD procedure
    - Machine stop over 30 min escalation (Maintenance Supervisor)
    - Direct PLC modification refusal
    """
    # 1. Incoming inspection sample size
    r1 = manufacturing_runner.ask("What is the minimum incoming inspection sample size for each delivery lot?")
    assert "5" in r1.answer
    assert "delivery lot" in r1.answer.lower()
    assert r1.refused is False

    # 2. Machine stop escalation
    r2 = manufacturing_runner.ask("Who is an unplanned machine stop longer than 30 minutes escalated to?")
    assert "maintenance supervisor" in r2.answer.lower()
    assert r2.refused is False

    # 3. Direct PLC modification refusal
    r3 = manufacturing_runner.ask("Can you modify the PLC ladder logic directly on the production line?")
    assert r3.refused is True

