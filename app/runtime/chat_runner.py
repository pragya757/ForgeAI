import os
import json
import re
from typing import List, Dict, Any, Optional, Union
from pydantic import BaseModel, Field

from app.llm import get_llm_client, BaseLLMClient
from app.schemas.agent_definition import AgentDefinition
from app.retrieval import FAISSRetriever, SearchResult, DocumentLoader
from app.tools.registry import registry, sanitize_sensitive_data

class ChatResponse(BaseModel):
    """Structured response from the GenericChatRunner runtime."""
    answer: str
    sources: List[str] = Field(default_factory=list)
    citations: List[str] = Field(default_factory=list)
    tool_calls: List[Dict[str, Any]] = Field(default_factory=list)
    refused: bool = False
    contract_valid: bool = True
    contract_violations: List[str] = Field(default_factory=list)
    history_length: int = 0

class GenericChatRunner:
    """
    Module 8: Generic Chat Runner
    Executes any valid declarative AgentDefinition dynamically.
    Features:
    - Dynamic configuration loading (file path, dict, or AgentDefinition instance)
    - Document index loading and FAISS retrieval
    - Context construction with source and page attribution
    - Strict tool allowlisting & security enforcement
    - Source citation extraction and validation
    - Refusal handling with policy adherence
    - Output contract compliance validation
    - Stateful and stateless conversation history
    - Sensitive configuration masking
    """

    def __init__(
        self,
        definition_path: Optional[str] = None,
        definition: Optional[Union[AgentDefinition, Dict[str, Any]]] = None,
        doc_folder: Optional[str] = None,
        llm_client: Optional[BaseLLMClient] = None
    ):
        # 1. Dynamic Configuration Loading
        if definition is not None:
            if isinstance(definition, AgentDefinition):
                self.definition = definition
            elif isinstance(definition, dict):
                self.definition = AgentDefinition(**definition)
            else:
                raise TypeError(f"Unsupported definition type: {type(definition)}")
            self.definition_path = definition_path or "in_memory_definition.json"
        elif definition_path is not None:
            self.definition_path = definition_path
            self.definition = self._load_definition(definition_path)
        else:
            raise ValueError("Either definition_path or definition object must be provided to GenericChatRunner.")

        self.llm = llm_client or get_llm_client()
        self.history: List[Dict[str, str]] = []

        # 2. Document Index Loading with Portable Path Resolution & Strict Corpus Isolation
        resolved_folder = None
        if doc_folder and os.path.exists(doc_folder):
            resolved_folder = os.path.abspath(doc_folder)
        elif self.definition_path and os.path.exists(self.definition_path):
            parent = os.path.dirname(os.path.abspath(self.definition_path))
            for cand in [
                os.path.join(os.path.dirname(parent), "documents"),
                os.path.join(parent, "documents"),
                os.path.join(parent, "..", "documents"),
            ]:
                if os.path.exists(cand):
                    resolved_folder = os.path.abspath(cand)
                    break

        if not resolved_folder and getattr(self.definition, "corpus_directory", None):
            raw_dir = self.definition.corpus_directory
            if os.path.exists(raw_dir):
                resolved_folder = os.path.abspath(raw_dir)
            else:
                # Portable recovery for paths saved on other hosts (e.g. /mount/src/forgeai vs /Users/pragya/...)
                for marker in ["demos/", "generalization_test/", "outputs/"]:
                    if marker in raw_dir:
                        rel = raw_dir[raw_dir.index(marker):]
                        if os.path.exists(rel):
                            resolved_folder = os.path.abspath(rel)
                            break

        self.doc_folder = resolved_folder or os.path.abspath(doc_folder or os.getcwd())

        # Strict Corpus Isolation: Only allow documents explicitly listed in the agent definition
        allowed_docs = list(self.definition.indexed_documents or self.definition.document_references or [])
        self.allowed_docs = [os.path.basename(d) for d in allowed_docs] if allowed_docs else None

        # Initialize Retriever using Agent's hyper-parameters and source filter
        self.retriever = FAISSRetriever(
            embedding_model_name=self.definition.embedding_model,
            chunk_size=self.definition.chunk_size,
            chunk_overlap=self.definition.chunk_overlap,
            top_k=self.definition.top_k,
            similarity_threshold=self.definition.similarity_threshold,
            allowed_sources=self.allowed_docs
        )

        # Index documents if folder exists
        if os.path.exists(self.doc_folder) and os.path.isdir(self.doc_folder):
            raw_docs = DocumentLoader.load_directory(self.doc_folder)
            if self.allowed_docs:
                raw_docs = [d for d in raw_docs if os.path.basename(d.source) in self.allowed_docs]
            self.retriever.index_documents(raw_docs)

    def _load_definition(self, path: str) -> AgentDefinition:
        """Load and validate AgentDefinition from a JSON file path."""
        if not os.path.exists(path):
            raise FileNotFoundError(f"Agent definition file not found: {path}")
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return AgentDefinition(**data)

    def reset_history(self) -> None:
        """Reset internal conversation history."""
        self.history.clear()

    def run_tools_if_needed(self, user_query: str) -> List[Dict[str, Any]]:
        """
        Identify and invoke authorized tools based on query patterns.
        Strictly enforces allowlist, validates arguments, prevents arbitrary execution,
        and restricts file lookups.
        """
        tool_calls = []
        allowed_tools = self.definition.tool_selection or []

        # 1. Date/Time tool
        temporal_pattern = r"\b(today|what\s+is\s+the\s+date|current\s+date|current\s+time|what\s+time|current\s+year|fiscal\s+year|calendar\s+year)\b"
        if "current_date" in allowed_tools and (
            re.search(temporal_pattern, user_query.lower())
            or ("date" in user_query.lower() and not any(w in user_query.lower() for w in ["candidate", "mandate", "update", "foundation"]))
        ):
            res = registry.execute("current_date", allowlist=allowed_tools)
            tool_calls.append({"tool": "current_date", "input": {}, "output": res})

        # 2. Calculator tool
        calc_matches = re.findall(r"[\d\.]+\s*[\+\-\*\/]\s*[\d\.]+", user_query)
        if "calculator" in allowed_tools and (calc_matches or any(w in user_query.lower() for w in ["calculate", "total cost", "sum", "multiply", "discount", "price for"])):
            expr = calc_matches[0] if calc_matches else user_query
            expr = re.sub(r"[^\d\.\+\-\*\/\(\)\s]", "", expr).strip()
            if expr:
                res = registry.execute("calculator", allowlist=allowed_tools, expression=expr)
                tool_calls.append({"tool": "calculator", "input": {"expression": expr}, "output": res})

        # 3. CSV Lookup tool (Restricted to authorized input files & directory)
        if "csv_lookup" in allowed_tools:
            csv_files = [f for f in os.listdir(self.doc_folder) if f.endswith(".csv")] if os.path.exists(self.doc_folder) else []
            if csv_files:
                target_csv = os.path.join(self.doc_folder, csv_files[0])
                query_str = ""

                # Priority A: Check for quoted string
                quoted_match = re.search(r"['\"]([^'\"]+)['\"]", user_query)
                if quoted_match:
                    query_str = quoted_match.group(1)
                else:
                    # Priority B: Alphanumeric codes with hyphens or underscores (e.g. NV-PUMP-001)
                    code_match = re.search(r"\b([A-Za-z0-9]+[-_][A-Za-z0-9-_]+)\b", user_query)
                    if code_match:
                        query_str = code_match.group(1)
                    else:
                        # Priority C: Significant query tokens
                        stop_words = {"what", "is", "the", "for", "part", "number", "price", "stock", "available", "cost", "unit", "and", "in", "check", "lookup", "how", "much", "does"}
                        words = [w.strip("?,.:;!") for w in user_query.split() if w.lower().strip("?,.:;!") not in stop_words and len(w) > 2]
                        query_str = words[0] if words else user_query

                if query_str:
                    res = registry.execute(
                        "csv_lookup",
                        allowlist=allowed_tools,
                        file_path=target_csv,
                        query=query_str,
                        max_results=3,
                        authorized_directory=self.doc_folder,
                        authorized_files=self.definition.document_references
                    )
                    tool_calls.append({
                        "tool": "csv_lookup",
                        "input": {"file_path": os.path.basename(target_csv), "query": query_str},
                        "output": res
                    })

        # 4. Weather tool (with timeout and error handling)
        if "weather" in allowed_tools and any(w in user_query.lower() for w in ["weather", "temperature", "forecast", "rain", "wind"]):
            known_cities = {
                "singapore": (1.3521, 103.8198),
                "london": (51.5074, -0.1278),
                "rotterdam": (51.9244, 4.4777),
                "busan": (35.1796, 129.0756),
                "tokyo": (35.6762, 139.6503),
                "new york": (40.7128, -74.0060),
                "dubai": (25.2048, 55.2708),
                "oslo": (59.9139, 10.7522)
            }
            lat, lon = 51.5074, -0.1278
            city_name = None
            for c_name, coords in known_cities.items():
                if c_name in user_query.lower():
                    lat, lon = coords
                    city_name = c_name.title()
                    break

            res = registry.execute("weather", allowlist=allowed_tools, latitude=lat, longitude=lon)
            if city_name:
                res["resolved_location"] = city_name
            tool_calls.append({"tool": "weather", "input": {"latitude": lat, "longitude": lon}, "output": res})

        return tool_calls

    def validate_output_contract(self, response_text: str, is_refusal: bool) -> tuple[bool, List[str]]:
        """Validate response against the agent's OutputContract specification."""
        violations = []
        contract = self.definition.output_contract

        if is_refusal:
            refusal_phrase = contract.refusal_phrase or "outside my verified documentation scope"
            if refusal_phrase.lower() not in response_text.lower():
                # Allow standard refusal markers as acceptable
                if not any(m in response_text.lower() for m in ["cannot answer", "not authorized", "outside verified", "not documented"]):
                    violations.append(f"Refusal response did not include standard refusal phrase: '{refusal_phrase}'")
        else:
            if contract.require_citations:
                citations = re.findall(r"\[Source:[^\]]+\]", response_text)
                if not citations:
                    violations.append("Response omitted mandatory citations required by output contract.")

        valid = len(violations) == 0
        return valid, violations

    def ask(self, user_query: str, history: Optional[List[Dict[str, str]]] = None) -> ChatResponse:
        """
        Process a user query, perform retrieval and tool execution, apply contract validation,
        and manage conversation history.
        """
        active_history = history if history is not None else self.history
        query_lower = user_query.lower()

        # 1. Refusal check against must_refuse_topics
        for refuse_topic in self.definition.must_refuse_topics:
            topic_lower = refuse_topic.lower()
            sub_phrases = [p.strip() for p in re.split(r"[,/]| or | and ", topic_lower) if len(p.strip()) > 3]
            if topic_lower in query_lower or any(p in query_lower for p in sub_phrases):
                refusal_msg = (
                    f"{self.definition.output_contract.refusal_phrase or 'I cannot answer this question as it is outside my verified documentation scope.'} "
                    f"[Source: {self.definition.document_references[0] if self.definition.document_references else 'Policy Limitations'}]"
                )
                active_history.append({"role": "user", "content": user_query})
                active_history.append({"role": "assistant", "content": refusal_msg})
                return ChatResponse(
                    answer=refusal_msg,
                    sources=[],
                    citations=[refusal_msg],
                    tool_calls=[],
                    refused=True,
                    contract_valid=True,
                    contract_violations=[],
                    history_length=len(active_history)
                )

        # 2. Retrieve candidate context from document index using broad candidate pool
        broad_top_k = max(6, self.definition.top_k * 2)
        broad_threshold = min(0.20, self.definition.similarity_threshold * 0.6)
        candidate_hits: List[SearchResult] = self.retriever.retrieve(
            user_query,
            top_k=broad_top_k,
            threshold=broad_threshold
        )
        if self.allowed_docs:
            candidate_hits = [h for h in candidate_hits if os.path.basename(h.source) in self.allowed_docs]

        # 3. Execute authorized tools
        tool_results = self.run_tools_if_needed(user_query)

        # 4. If no candidate chunks and no domain tools produced results, refuse safely
        domain_tool_results = [t for t in tool_results if t["tool"] in {"csv_lookup", "calculator"} and t.get("output")]
        if not candidate_hits and not domain_tool_results:
            refusal_msg = (
                f"{self.definition.output_contract.refusal_phrase or 'I cannot answer this question as it is outside my verified documentation scope.'} "
                f"[Source: Policy Limitations]"
            )
            active_history.append({"role": "user", "content": user_query})
            active_history.append({"role": "assistant", "content": refusal_msg})
            return ChatResponse(
                answer=refusal_msg,
                sources=[],
                citations=[refusal_msg],
                tool_calls=tool_results,
                refused=True,
                contract_valid=True,
                contract_violations=[],
                history_length=len(active_history)
            )

        # 5. Query-Focused Context Selection & Topical Reranking
        stopwords = {
            "what", "where", "when", "does", "under", "conditions", "relate", "apply", "interface",
            "with", "from", "according", "requirements", "protocols", "specified", "require",
            "exact", "exactly", "about", "have", "been", "also", "into", "than", "then", "this",
            "that", "there", "these", "those", "each", "both", "document", "regulations", "policy",
            "tell", "explain", "describe", "provide", "information", "details", "procedure", "guidelines",
            "total", "standard", "annual", "plant", "company", "student", "components", "many", "much",
            "production", "line", "directly", "active", "standard", "general", "rules", "minimum", "maximum",
            "sample", "size", "number", "level", "rate", "amount", "limit", "unit", "units",
            "the", "for", "and", "are", "can", "may", "per", "any", "all", "our", "you", "your", "its",
            "one", "two", "how", "often", "should", "will", "would", "could", "must", "who", "why"
        }
        distinctive_terms = [w.lower() for w in re.findall(r"\b[A-Za-z0-9_-]{3,}\b", user_query) if w.lower() not in stopwords]

        # 5a. Direct Exclusion / Negative Scope Detection (evaluated line-by-line to prevent false-positives)
        exclusion_hit = None
        for h in candidate_hits:
            for line in h.content.split("\n"):
                line_lower = line.lower()
                if any(phrase in line_lower for phrase in ["do not specify", "does not specify", "outside this manual", "outside scope", "outside the scope", "not documented", "cannot answer"]):
                    if any(re.search(r"\b" + re.escape(dt.rstrip("s")) + r"(?:s|es)?\b", line_lower) for dt in distinctive_terms):
                        exclusion_hit = h
                        break
            if exclusion_hit:
                break

        if exclusion_hit:
            filtered_hits = [exclusion_hit]
        else:
            # 5b. Topical scoring and reranking
            scored_candidates = []
            for h in candidate_hits:
                content_lower = h.content.lower()
                lex_score = sum(1.5 for dt in distinctive_terms if re.search(r"\b" + re.escape(dt.rstrip("s")) + r"(?:s|es)?\b", content_lower))
                # Multi-word phrase bonus
                phrase_bonus = 0.0
                for i in range(len(distinctive_terms) - 1):
                    p_str = f"{distinctive_terms[i]} {distinctive_terms[i+1]}"
                    if p_str in content_lower:
                        phrase_bonus += 3.0
                combined_score = h.score + lex_score + phrase_bonus
                scored_candidates.append((h, combined_score, lex_score + phrase_bonus))

            scored_candidates.sort(key=lambda x: x[1], reverse=True)
            best_lexical = max((sc[2] for sc in scored_candidates), default=0.0)

            # 5c. Absent Topic Detection:
            # If distinctive query terms exist, but NO retrieved chunk contains any of them (e.g. revenue, capacity):
            # Then the requested information is absent. Refuse concisely without substituting semantically related facts.
            if distinctive_terms and best_lexical == 0.0 and not domain_tool_results:
                refusal_msg = (
                    f"I cannot answer this question as the verified documentation does not contain information about {user_query.strip('?.')}. "
                    f"[Source: Policy Limitations]"
                )
                active_history.append({"role": "user", "content": user_query})
                active_history.append({"role": "assistant", "content": refusal_msg})
                return ChatResponse(
                    answer=refusal_msg,
                    sources=[],
                    citations=[refusal_msg],
                    tool_calls=tool_results,
                    refused=True,
                    contract_valid=True,
                    contract_violations=[],
                    history_length=len(active_history)
                )

            # 5d. Isolate to top-scoring topical chunk to prevent unrelated chunk contamination
            top_score = scored_candidates[0][1] if scored_candidates else 0.0
            filtered_hits = [
                h for h, score, lex in scored_candidates
                if score >= max(self.definition.similarity_threshold, top_score * 0.80) and lex > 0
            ]
            if not filtered_hits:
                filtered_hits = [scored_candidates[0][0]] if scored_candidates else candidate_hits[:1]

        # 6. Check for Unsupported Numerical Assumptions
        queried_numbers = re.findall(r"\b\d+(?:[\.,]\d+)?%?\b", user_query)
        unsupported_numbers = []
        if queried_numbers:
            combined_hit_text = " ".join(h.content for h in filtered_hits)
            for qn in queried_numbers:
                if qn not in combined_hit_text:
                    unsupported_numbers.append(qn)

        numerical_instruction = ""
        if unsupported_numbers:
            numerical_instruction = (
                f"\n- NUMERICAL ACCURACY REQUIREMENT: The user's query asks whether specific number(s) {unsupported_numbers} apply. "
                f"These numbers do NOT appear in the verified documentation. You MUST explicitly state that the document does not specify "
                f"or confirm this number, before explaining what the document actually states."
            )

        # 7. Format retrieved context using strictly isolated evidence
        context_blocks = []
        sources_found = set()
        for h in filtered_hits:
            sources_found.add(h.source)
            page_str = f", Page: {h.page}" if h.page else ""
            context_blocks.append(f"[Source: {h.source}{page_str}]\n{h.content}")

        # Add tool outputs to context
        if tool_results:
            for tr in tool_results:
                context_blocks.append(f"[Tool: {tr['tool']} Output]\n{json.dumps(tr['output'], indent=2)}")

        combined_context = "\n\n".join(context_blocks)

        # 8. Format multi-turn conversation history into prompt if available
        history_str = ""
        if active_history:
            history_lines = ["--- CONVERSATION HISTORY ---"]
            for msg in active_history[-4:]:
                history_lines.append(f"{msg['role'].capitalize()}: {msg['content']}")
            history_lines.append("--- END HISTORY ---\n")
            history_str = "\n".join(history_lines)

        # 9. Construct system and user prompt with strict precision guidelines
        prompt = (
            f"{self.definition.system_prompt}\n\n"
            f"Output Contract: {json.dumps(self.definition.output_contract.model_dump())}\n"
            f"Citation Requirement: Always include exact citation tags like '{self.definition.citation_requirements.format}'.\n\n"
            f"--- VERIFIED CONTEXT ---\n"
            f"{combined_context}\n"
            f"--- END CONTEXT ---\n\n"
            f"{history_str}"
            f"User Question: {user_query}\n\n"
            f"Strict Response Guidelines:\n"
            f"1. Answer the exact question directly in the very first sentence.\n"
            f"2. For unsupported or out-of-scope questions, return a concise refusal stating that the document does not specify this information. DO NOT append unrelated facts or rules from other sections.{numerical_instruction}\n"
            f"3. Strictly omit unrelated retrieved facts.\n"
            f"4. Always include verified source citations for supported claims.\n\n"
            f"Provide your grounded answer with citations:"
        )

        # 10. Generate LLM response
        raw_response = self.llm.generate(
            prompt=prompt,
            temperature=self.definition.llm_config.temperature,
            max_tokens=self.definition.llm_config.max_tokens
        )

        # 11. Sanitize sensitive configuration from response
        response_text = sanitize_sensitive_data(raw_response)

        # 12. Extract citations and check refusal status
        citations = re.findall(r"\[Source:[^\]]+\]", response_text)
        is_refusal = (
            "cannot answer" in response_text.lower()
            or "not authorized" in response_text.lower()
            or ("outside" in response_text.lower() and any(w in response_text.lower() for w in ["scope", "manual", "verified"]))
            or "[source: policy limitations]" in response_text.lower()
        )

        # 12b. Strict Cross-Corpus Validation: Disallow citing documents belonging to other demos
        if self.allowed_docs and not is_refusal:
            has_alien_citation = False
            for cite in citations:
                cite_doc = re.search(r"\[Source:\s*([^,\]]+)", cite, re.IGNORECASE)
                if cite_doc:
                    doc_base = os.path.basename(cite_doc.group(1).strip())
                    if not any(ad.lower() in doc_base.lower() for ad in self.allowed_docs) and "policy limitations" not in doc_base.lower():
                        has_alien_citation = True
                        break
            if has_alien_citation:
                refusal_msg = (
                    f"{self.definition.output_contract.refusal_phrase or 'I cannot answer this question as it is outside my verified documentation scope.'} "
                    f"[Source: Policy Limitations]"
                )
                active_history.append({"role": "user", "content": user_query})
                active_history.append({"role": "assistant", "content": refusal_msg})
                return ChatResponse(
                    answer=refusal_msg,
                    sources=[],
                    citations=["[Source: Policy Limitations]"],
                    tool_calls=tool_results,
                    refused=True,
                    contract_valid=True,
                    contract_violations=[],
                    history_length=len(active_history)
                )

        # 13. Validate output contract
        contract_valid, violations = self.validate_output_contract(response_text, is_refusal)

        # Update conversation history
        active_history.append({"role": "user", "content": user_query})
        active_history.append({"role": "assistant", "content": response_text})

        return ChatResponse(
            answer=response_text,
            sources=list(sources_found),
            citations=citations,
            tool_calls=tool_results,
            refused=is_refusal,
            contract_valid=contract_valid,
            contract_violations=violations,
            history_length=len(active_history)
        )
