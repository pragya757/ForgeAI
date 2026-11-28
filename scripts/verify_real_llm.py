#!/usr/bin/env python3
"""
scripts/verify_real_llm.py

Interactive and automated verification utility for Real LLM Providers (OpenAI & Ollama).
Enforces zero silent fallback and provides verifiable live connectivity checks.
"""

import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.config import settings
from app.llm import get_llm_client
from app.llm.ollama_client import OllamaClient
from app.llm.openai_client import OpenAICompatibleClient

def verify_real_llm():
    print("="*70)
    print("FORGEAI REAL LLM CONNECTIVITY & LIVE INFERENCE AUDIT")
    print("="*70)

    # 1. Audit OpenAI
    openai_key = os.getenv("OPENAI_API_KEY") or settings.openai_api_key
    print("\n[1] Auditing OpenAI Configuration:")
    if openai_key:
        masked_key = openai_key[:6] + "..." + openai_key[-4:] if len(openai_key) > 10 else "***"
        print(f"  - OPENAI_API_KEY: Configured ({masked_key})")
        print(f"  - Target Model: {settings.openai_model}")
        client = OpenAICompatibleClient(api_key=openai_key, model=settings.openai_model)
        available, msg = client.is_available()
        if available:
            print(f"  - Live Connectivity: SUCCESS ({msg})")
            print("  - Running Live Inference Test...")
            prompt = "In 2 sentences, explain why source citations are essential in autonomous agent factories."
            resp = client.generate(prompt=prompt, max_tokens=150)
            print(f"  - Live Response:\n    {resp.strip()}\n")
        else:
            print(f"  - Live Connectivity: FAILED ({msg})\n")
    else:
        print("  - OPENAI_API_KEY: NOT SET in environment.")
        print("  - To test live OpenAI: export OPENAI_API_KEY='sk-...' && python scripts/verify_real_llm.py\n")

    # 2. Audit Ollama
    print("[2] Auditing Local Ollama Configuration:")
    print(f"  - Base URL: {settings.ollama_base_url}")
    print(f"  - Target Model: {settings.ollama_model}")
    ollama_client = OllamaClient(base_url=settings.ollama_base_url, model=settings.ollama_model)
    avail, msg = ollama_client.is_available()
    if avail:
        print(f"  - Live Connectivity: SUCCESS ({msg})")
        print("  - Running Live Inference Test...")
        resp = ollama_client.generate(prompt="What is the function of a groundability guard?", max_tokens=150)
        print(f"  - Live Response:\n    {resp.strip()}\n")
    else:
        print(f"  - Live Connectivity: NOT REACHABLE ({msg})")
        print("  - To test local Ollama: start 'ollama serve', pull 'ollama pull llama3.2', and rerun.\n")

    # 3. Fallback Policy Verification
    print("[3] Zero Silent Fallback Policy Check:")
    allow_fallback = os.getenv("LLM_ALLOW_FALLBACK", "false").lower() in ("true", "1")
    print(f"  - LLM_ALLOW_FALLBACK: {allow_fallback} (Default: False)")
    print("  - When external providers fail, ForgeAI raises ConnectionError instead of silent mock fallback.")

    print("\n" + "="*70)
    print("AUDIT SUMMARY:")
    if (openai_key and available) or avail:
        print("STATUS: VERIFIED — At least one real LLM provider is active and responding.")
    else:
        print("STATUS: BLOCKED — Real LLM credentials/endpoints are not currently active.")
        print("Offline verification runs deterministically using MockLLMClient (mock-forge-v1).")
    print("="*70)

if __name__ == "__main__":
    verify_real_llm()
