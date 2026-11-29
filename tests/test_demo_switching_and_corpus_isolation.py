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

    # 2. Instantiate Manufacturing Runner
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

    # 3. Test Out-of-Scope Questions on Manufacturing Agent (Must Refuse)
    resp_output = mfg_runner.ask("What is the current live production output?")
    assert resp_output.refused, f"Expected refusal for live production output: {resp_output.answer}"
    assert "University_Regulations" not in resp_output.answer

    resp_capacity = mfg_runner.ask("What is the exact production capacity?")
    assert resp_capacity.refused, f"Expected refusal for production capacity: {resp_capacity.answer}"
    assert "University_Regulations" not in resp_capacity.answer

    resp_revenue = mfg_runner.ask("What is the company's exact annual revenue?")
    assert resp_revenue.refused, f"Expected refusal for annual revenue: {resp_revenue.answer}"
    assert "2,00,000" not in resp_revenue.answer, f"Hallucinated purchase limit in revenue refusal: {resp_revenue.answer}"
    assert "University_Regulations" not in resp_revenue.answer

    # 4. Switch to University Regulations Runner in the same session
    univ_runner = GenericChatRunner(
        definition_path=univ_def,
        doc_folder=univ_doc,
        llm_client=mock_llm
    )

    # University Question: 128 credits graduation requirement
    resp_credits = univ_runner.ask("Does the document specify a fixed graduation credit requirement of exactly 128 credits?")
    assert not resp_credits.refused, f"Credit question was unexpectedly refused: {resp_credits.answer}"
    assert "does not specify" in resp_credits.answer.lower() or "not specify" in resp_credits.answer.lower(), (
        f"Expected clarification that 128 credits is not specified: {resp_credits.answer}"
    )
    assert "5.0" in resp_credits.answer, f"Expected minimum GPA 5.0: {resp_credits.answer}"
    assert "University_Regulations_Test_Document.pdf" in resp_credits.answer, f"Expected University citation: {resp_credits.answer}"
    assert "Manufacturing_Operations" not in resp_credits.answer, f"Corpus leak detected: {resp_credits.answer}"

    # 5. Cross-Corpus Isolation: Querying cross-domain questions must refuse without leaking citations
    # Ask academic question to manufacturing runner
    cross_resp_mfg = mfg_runner.ask("What is the minimum GPA required to graduate?")
    assert cross_resp_mfg.refused, f"Manufacturing runner should refuse academic question: {cross_resp_mfg.answer}"
    assert "University_Regulations_Test_Document.pdf" not in cross_resp_mfg.answer, "Manufacturing runner cited academic doc!"

    # Ask manufacturing question to university runner
    cross_resp_univ = univ_runner.ask("What is the minimum incoming inspection sample size for each delivery lot?")
    assert cross_resp_univ.refused, f"University runner should refuse manufacturing question: {cross_resp_univ.answer}"
    assert "Manufacturing_Operations_Test_Document.pdf" not in cross_resp_univ.answer, "University runner cited manufacturing doc!"
