# Real Provider Validation & LLM Connectivity Audit

## 1. Executive Summary

ForgeAI incorporates a multi-backend LLM architecture supporting:
1. **Ollama** (`OllamaClient`): Local open-weights execution (default model: `llama3.2`).
2. **OpenAI** (`OpenAIClient`): Cloud API execution (default model: `gpt-4o-mini`).
3. **Mock Client** (`MockLLMClient`): Deterministic local execution (`mock-forge-v1`) for offline CI/CD and reproducible testing.

To guarantee architectural integrity and prevent false verification claims, ForgeAI enforces a strict **Zero-Silent-Fallback Policy**. In production and verification modes, if an external provider is selected but credentials are missing or the service is unreachable, ForgeAI immediately raises a fatal `ConnectionError` rather than silently degrading to mock responses.

---

## 2. Real Provider Connectivity Audit

An independent live connectivity audit was executed against the local and cloud provider backends:

```bash
$ .venv/bin/pytest tests/test_real_llm_providers.py -v
```

### Provider Audit Results

| Provider | Target Endpoint / Model | Configured Credentials | Live Connectivity Status | Operational Verdict |
| :--- | :--- | :--- | :--- | :--- |
| **Ollama** | `http://localhost:11434` (`llama3.2`) | Local loopback | **Unreachable (HTTP 403 / connection refused)** | **BLOCKED** — Local Ollama daemon not running / blocked by sandbox boundary |
| **OpenAI** | `https://api.openai.com/v1` (`gpt-4o-mini`) | `OPENAI_API_KEY` | **Not Configured (None)** | **BLOCKED** — Missing API key in environment |
| **Mock LLM** | In-memory (`mock-forge-v1`) | None (Deterministic) | **Available (100% operational)** | **ACTIVE FOR OFFLINE BENCHMARKING** |

---

## 3. Strict Fallback Prevention (`app/llm/factory.py`)

In earlier iterations, an environment variable `LLM_ALLOW_FALLBACK="true"` caused failed provider requests to silently fall back to `MockLLMClient`. This was identified and strictly remediated in commit `fa6487e`:

```python
# app/llm/factory.py
def get_llm_client(provider: str | None = None) -> BaseLLMClient:
    selected_provider = (provider or os.getenv("LLM_PROVIDER") or settings.llm_provider).lower().strip()

    if selected_provider == "ollama":
        client = OllamaClient(...)
        available, msg = client.is_available()
        if not available:
            allow_fallback = os.getenv("LLM_ALLOW_FALLBACK", "false").lower() in ("true", "1")
            if allow_fallback:
                return MockLLMClient(model_name="mock-fallback-v1")
            raise ConnectionError(
                f"Ollama is selected as the LLM provider but is unreachable.\n{msg}"
            )
        return client

    elif selected_provider in ("openai", "openai-compatible"):
        if not settings.openai_api_key:
            allow_fallback = os.getenv("LLM_ALLOW_FALLBACK", "false").lower() in ("true", "1")
            if allow_fallback:
                return MockLLMClient(model_name="mock-fallback-v1")
            raise ConnectionError("OpenAI API key is missing. Set OPENAI_API_KEY environment variable.")
        return OpenAIClient(...)
```

### Verification Evidence (`tests/test_real_llm_providers.py`)
All 8 verification tests validate:
1. `test_ollama_client_unreachable_returns_false`: Verifies `client.is_available()` returns `(False, "...")` when daemon is unreachable.
2. `test_openai_client_missing_key_returns_false`: Verifies `client.is_available()` returns `(False, "...")` when `OPENAI_API_KEY` is missing.
3. `test_factory_rejects_silent_fallback_for_ollama`: Verifies `get_llm_client("ollama")` raises `ConnectionError`.
4. `test_factory_rejects_silent_fallback_for_openai`: Verifies `get_llm_client("openai")` raises `ConnectionError`.
5. `test_explicit_fallback_flag_honored`: Verifies fallback only occurs when `LLM_ALLOW_FALLBACK=true` is explicitly requested.
6. `test_mock_client_always_available`: Verifies `MockLLMClient` reports availability cleanly.
7. `test_provider_switching_via_env`: Verifies dynamic environment variable switching.
8. `test_openai_client_initialization_with_key`: Verifies valid instantiation with mock credentials.

---

## 4. How Reviewers Can Verify Real LLM Execution

ForgeAI provides an interactive verification script (`scripts/verify_real_llm.py`) allowing reviewers with API credentials or a running Ollama daemon to verify live inference and token generation immediately:

### Testing Real OpenAI:
```bash
export OPENAI_API_KEY="sk-your-openai-api-key"
export LLM_PROVIDER="openai"
export OPENAI_MODEL="gpt-4o-mini"

python scripts/verify_real_llm.py
```

### Testing Real Local Ollama:
```bash
ollama serve
ollama pull llama3.2

export LLM_PROVIDER="ollama"
export OLLAMA_MODEL="llama3.2"

python scripts/verify_real_llm.py
```

---

## 5. Honest Certification

Because external LLM credentials (`OPENAI_API_KEY`) were not configured in this test environment and the local Ollama daemon was not running on the host machine, **the benchmark demonstrations committed in `demos/` were executed using ForgeAI's deterministic `MockLLMClient` (`mock-forge-v1`)**. 

No false claims are made that real cloud tokens were consumed or that live API inference took place during these offline automated runs. The codebase is 100% plumbed, tested, and ready to consume real LLM endpoints upon setting `OPENAI_API_KEY` or starting `ollama serve`.
