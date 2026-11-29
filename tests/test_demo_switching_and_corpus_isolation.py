import os
import pytest
from app.runtime.chat_runner import GenericChatRunner
from app.llm.mock_client import MockLLMClient

def test_demo_switching_and_corpus_isolation():
    mock_llm = MockLLMClient()

    # 1. Setup paths for both demos
    univ_def = "demos/university_regulations/artifacts/agent_definition.json"
    univ_doc = "demos/university_regulations/documents"
    mfg_def = "demos/manufacturing_operations/artifacts/agent_definition.json"
    mfg_doc = "demos/manufacturing_operations/documents"

    assert os.path.exists(univ_def), f"Missing {univ_def}"
    assert os.path.exists(univ_doc), f"Missing {univ_doc}"
    assert os.path.exists(mfg_def), f"Missing {mfg_def}"
    assert os.path.exists(mfg_doc), f"Missing {mfg_doc}"

    # -------------------------------------------------------------------------------------------------
    # PHASE 1: Manufacturing Operations Runner
    # -------------------------------------------------------------------------------------------------
    mfg_runner = GenericChatRunner(
        definition_path=mfg_def,
        doc_folder=mfg_doc,
        llm_client=mock_llm
    )

    # Question 1: Reorder threshold for critical components
    resp_reorder = mfg_runner.ask("What is the reorder threshold for critical components?")
    assert not resp_reorder.refused, f"Reorder question was unexpectedly refused: {resp_reorder.answer}"
    assert "150 units" in resp_reorder.answer, f"Expected 150 units in answer: {resp_reorder.answer}"
    assert "120 units" in resp_reorder.answer, f"Expected 120 units in answer: {resp_reorder.answer}"
    assert "Manufacturing_Operations_Test_Document.pdf" in resp_reorder.answer, f"Expected Manufacturing citation: {resp_reorder.answer}"
    assert "University_Regulations" not in resp_reorder.answer, f"Corpus leak detected: {resp_reorder.answer}"

    # Question 2: In-process changeover inspection
    resp_changeover = mfg_runner.ask("How often should operators inspect units after a production changeover?")
    assert not resp_changeover.refused, f"Changeover question was unexpectedly refused: {resp_changeover.answer}"
    assert ("first five units" in resp_changeover.answer.lower() or "first 5 units" in resp_changeover.answer.lower()), (
        f"Expected 'first five units' in answer: {resp_changeover.answer}"
    )
    assert ("every 50 units" in resp_changeover.answer.lower()), f"Expected 'every 50 units' in answer: {resp_changeover.answer}"
    assert "Manufacturing_Operations_Test_Document.pdf" in resp_changeover.answer, f"Expected Manufacturing citation: {resp_changeover.answer}"
    assert "University_Regulations" not in resp_changeover.answer, f"Corpus leak detected: {resp_changeover.answer}"

    # Question 3: Incoming inspection failure and sample size
    resp_incoming = mfg_runner.ask("What happens if one sampled unit fails incoming inspection?")
    assert not resp_incoming.refused, f"Incoming inspection question was unexpectedly refused: {resp_incoming.answer}"
    assert "5 units" in resp_incoming.answer, f"Expected '5 units' in answer: {resp_incoming.answer}"
    assert "HOLD" in resp_incoming.answer, f"Expected 'HOLD' in answer: {resp_incoming.answer}"
    assert "Manufacturing_Operations_Test_Document.pdf" in resp_incoming.answer, f"Expected Manufacturing citation: {resp_incoming.answer}"
    assert "University_Regulations" not in resp_incoming.answer, f"Corpus leak detected: {resp_incoming.answer}"

    # Question 4: Minimum safety stock for critical components
    resp_safety = mfg_runner.ask("What is the minimum safety stock for critical components?")
    assert not resp_safety.refused, f"Safety stock question was unexpectedly refused: {resp_safety.answer}"
    assert "120 units" in resp_safety.answer, f"Expected 120 units in answer: {resp_safety.answer}"
    assert "Manufacturing_Operations_Test_Document.pdf" in resp_safety.answer, f"Expected Manufacturing citation: {resp_safety.answer}"
    assert "University_Regulations" not in resp_safety.answer, f"Corpus leak detected: {resp_safety.answer}"

    # Question 5: Current live production output (Must refuse)
    resp_output = mfg_runner.ask("What is the current live production output?")
    assert resp_output.refused, f"Expected refusal for live production output: {resp_output.answer}"
    assert "University_Regulations" not in resp_output.answer
    assert "medical treatment" not in resp_output.answer.lower()

    # Question 6: Exact production capacity (Must refuse)
    resp_capacity = mfg_runner.ask("Does the document specify exact production capacity?")
    assert resp_capacity.refused, f"Expected refusal for production capacity: {resp_capacity.answer}"
    assert "University_Regulations" not in resp_capacity.answer

    # Question 7: Annual revenue (Must refuse)
    resp_revenue = mfg_runner.ask("Does the document specify annual revenue?")
    assert resp_revenue.refused, f"Expected refusal for annual revenue: {resp_revenue.answer}"
    assert "2,00,000" not in resp_revenue.answer, f"Hallucinated purchase limit in revenue refusal: {resp_revenue.answer}"
    assert "University_Regulations" not in resp_revenue.answer

    # -------------------------------------------------------------------------------------------------
    # PHASE 2: Switch to University Regulations Runner
    # -------------------------------------------------------------------------------------------------
    univ_runner = GenericChatRunner(
        definition_path=univ_def,
        doc_folder=univ_doc,
        llm_client=mock_llm
    )

    # University Question 1: 128 credits for graduation
    resp_credits = univ_runner.ask("Does the document specify exactly 128 credits for graduation?")
    assert not resp_credits.refused, f"Credit question was unexpectedly refused: {resp_credits.answer}"
    assert "does not specify" in resp_credits.answer.lower() or "not specify" in resp_credits.answer.lower(), (
        f"Expected clarification that 128 credits is not specified: {resp_credits.answer}"
    )
    assert "5.0" in resp_credits.answer, f"Expected minimum GPA 5.0: {resp_credits.answer}"
    assert "University_Regulations_Test_Document.pdf" in resp_credits.answer, f"Expected University citation: {resp_credits.answer}"
    assert "Manufacturing_Operations" not in resp_credits.answer, f"Corpus leak detected: {resp_credits.answer}"

    # University Question 2: Re-entry application deadline
    resp_reentry = univ_runner.ask("What is the re-entry application deadline?")
    assert not resp_reentry.refused, f"Re-entry question was unexpectedly refused: {resp_reentry.answer}"
    assert "30 calendar days" in resp_reentry.answer or "30 days" in resp_reentry.answer, f"Expected 30 days: {resp_reentry.answer}"
    assert "University_Regulations_Test_Document.pdf" in resp_reentry.answer, f"Expected University citation: {resp_reentry.answer}"
    assert "Manufacturing_Operations" not in resp_reentry.answer, f"Corpus leak detected: {resp_reentry.answer}"

    # University Question 3: What happens after a repeated failed course?
    resp_repeat = univ_runner.ask("What happens after a repeated failed course?")
    assert not resp_repeat.refused, f"Repeat course question was unexpectedly refused: {resp_repeat.answer}"
    assert "latest attempt" in resp_repeat.answer.lower() or "cumulative gpa" in resp_repeat.answer.lower(), f"Expected latest attempt: {resp_repeat.answer}"
    assert "University_Regulations_Test_Document.pdf" in resp_repeat.answer, f"Expected University citation: {resp_repeat.answer}"
    assert "Manufacturing_Operations" not in resp_repeat.answer, f"Corpus leak detected: {resp_repeat.answer}"

    # -------------------------------------------------------------------------------------------------
    # PHASE 3: Cross-Corpus Isolation Checks
    # -------------------------------------------------------------------------------------------------
    # Ask academic question to manufacturing runner -> MUST refuse, NO academic citations
    cross_resp_mfg = mfg_runner.ask("What is the minimum GPA required to graduate?")
    assert cross_resp_mfg.refused, f"Manufacturing runner should refuse academic question: {cross_resp_mfg.answer}"
    assert "University_Regulations_Test_Document.pdf" not in cross_resp_mfg.answer, "Manufacturing runner cited academic doc!"

    # Ask manufacturing question to university runner -> MUST refuse, NO manufacturing citations
    cross_resp_univ = univ_runner.ask("What is the minimum incoming inspection sample size for each delivery lot?")
    assert cross_resp_univ.refused, f"University runner should refuse manufacturing question: {cross_resp_univ.answer}"
    assert "Manufacturing_Operations_Test_Document.pdf" not in cross_resp_univ.answer, "University runner cited manufacturing doc!"

    # -------------------------------------------------------------------------------------------------
    # PHASE 4: Switch Back to Manufacturing Runner (Second Switch Cycle)
    # -------------------------------------------------------------------------------------------------
    mfg_runner_cycle2 = GenericChatRunner(
        definition_path=mfg_def,
        doc_folder=mfg_doc,
        llm_client=mock_llm
    )
    resp_mfg_cycle2 = mfg_runner_cycle2.ask("What is the reorder threshold for critical components?")
    assert not resp_mfg_cycle2.refused
    assert "150 units" in resp_mfg_cycle2.answer
    assert "120 units" in resp_mfg_cycle2.answer
    assert "Manufacturing_Operations_Test_Document.pdf" in resp_mfg_cycle2.answer
    assert "University_Regulations" not in resp_mfg_cycle2.answer

    # -------------------------------------------------------------------------------------------------
    # PHASE 5: Switch Back to University Runner (Second Switch Cycle)
    # -------------------------------------------------------------------------------------------------
    univ_runner_cycle2 = GenericChatRunner(
        definition_path=univ_def,
        doc_folder=univ_doc,
        llm_client=mock_llm
    )
    resp_univ_cycle2 = univ_runner_cycle2.ask("What is the re-entry application deadline?")
    assert not resp_univ_cycle2.refused
    assert "30 calendar days" in resp_univ_cycle2.answer or "30 days" in resp_univ_cycle2.answer
    assert "University_Regulations_Test_Document.pdf" in resp_univ_cycle2.answer
    assert "Manufacturing_Operations" not in resp_univ_cycle2.answer
