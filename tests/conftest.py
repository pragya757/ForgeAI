import os
import pytest

@pytest.fixture(autouse=True)
def default_mock_llm(monkeypatch):
    # Set default LLM_PROVIDER to mock for automated test suite if not explicitly set
    if "LLM_PROVIDER" not in os.environ:
        monkeypatch.setenv("LLM_PROVIDER", "mock")
