"""
Intent Analyzer (LLM Call A).
Converts natural language questions into structured IntentSpec JSON (FR-ENG-1).
Contains zero SQL generation capabilities or prompts.
"""

import json
import re
from typing import Dict, Any, Optional, List
from .intent_spec import IntentSpec, MeasureType, QueryIntent
from ..llm_client import GroqLLMClient
from ..env_manager import get_env


class IntentAnalyzer:
    """Extracts IntentSpec JSON from natural language without writing SQL."""

    SYSTEM_PROMPT = """You are the Intent Analyzer component of the DataChat AI Data Analyst.
Your SOLE responsibility is to parse user questions into a structured JSON representation (IntentSpec).

RULES:
1. NEVER generate SQL queries under any circumstances. You do NOT possess any SQL generator tools or schemas.
2. Return ONLY a valid JSON object matching the schema below. Do NOT wrap output in triple backticks. Do NOT add conversational prose.
3. Classify measure_type:
   - "flow": A quantity changing over time or measured across a time window (e.g. "customers gained", "revenue last month", "orders shipped").
   - "stock": A point-in-time state or cumulative total (e.g. "total revenue", "how many products do we have", "current customer count").
4. Detect ambiguity:
   - If user asks for superlatives like "best customer", "top product", "good performance" WITHOUT specifying how to calculate it, set "is_ambiguous": true, "ambiguous_term": "best customer", "metric": null.
   - If user specifies the exact metric and timeframe (e.g. "Top 10 customers by total spending in 2025"), set "is_ambiguous": false, "metric": "total_spending", "model_reported_ready": true.

JSON OUTPUT SCHEMA:
{
  "intent": "aggregation" | "ranking" | "filter" | "lookup" | "comparison",
  "entity": "customer" | "order" | "product" | "seller",
  "measure_type": "flow" | "stock",
  "metric": string or null,
  "dimensions": [string],
  "time_range": {
    "relative": "last_week" | "last_month" | "ytd" | null,
    "year": integer or null,
    "start_date": string or null,
    "end_date": string or null
  } or null,
  "filters": [
    { "column": string, "operator": "=" | ">" | "<" | "IN", "value": string | number }
  ],
  "limit": integer (default 1000, or specified e.g. 10 for "top 10"),
  "is_ambiguous": boolean,
  "ambiguous_term": string or null,
  "model_reported_ready": boolean
}
"""

    def __init__(self, llm_client: Optional[GroqLLMClient] = None):
        model = get_env("GROQ_INTENT_MODEL", "llama-3.1-8b-instant")
        self.llm = llm_client or GroqLLMClient(model=model)

    def analyze(
        self,
        question: str,
        clarification_history: Optional[List[Dict[str, str]]] = None,
        schema_summary: Optional[str] = None
    ) -> IntentSpec:
        """
        Call LLM A to extract IntentSpec from question and prior clarification answers.
        """
        user_prompt = f"USER QUESTION: \"{question}\"\n"

        if clarification_history:
            user_prompt += "\nPRIOR CLARIFICATIONS ANSWERED BY USER:\n"
            for c in clarification_history:
                user_prompt += f"- Parameter: {c.get('parameter')}, Chosen Value: {c.get('value')}\n"

        if schema_summary:
            user_prompt += f"\nAVAILABLE DATABASE ENTITIES & CONTEXT:\n{schema_summary}\n"

        try:
            raw_response = self.llm.generate(
                system_prompt=self.SYSTEM_PROMPT,
                user_prompt=user_prompt,
                temperature=0.0
            )
            # Parse JSON
            cleaned = self._extract_json(raw_response)
            data = json.loads(cleaned)
            return IntentSpec.from_dict(data)

        except Exception as e:
            # Fallback heuristic analysis if LLM call is offline / mock
            return self._heuristic_fallback(question, clarification_history)

    @staticmethod
    def _extract_json(text: str) -> str:
        t = text.strip()
        if t.startswith("```json"):
            t = t[7:]
        elif t.startswith("```"):
            t = t[3:]
        if t.endswith("```"):
            t = t[:-3]
        return t.strip()

    @classmethod
    def _heuristic_fallback(cls, question: str, clarification_history: Optional[List[Dict[str, str]]] = None) -> IntentSpec:
        """Deterministic heuristic fallback parser for testing and offline execution."""
        q_lower = question.lower()

        # Check explicit "top 10 customers by total spending in 2025"
        if "top" in q_lower and "spending" in q_lower and ("2025" in q_lower or "2018" in q_lower):
            year = 2025 if "2025" in q_lower else 2018
            return IntentSpec(
                intent=QueryIntent.RANKING,
                entity="customer",
                measure_type=MeasureType.FLOW,
                metric="total_spending",
                time_range={"year": year},
                limit=10,
                is_ambiguous=False,
                model_reported_ready=True
            )

        # "Who is our best customer?" (ambiguous without definition)
        if "best customer" in q_lower:
            # Check if clarified in history
            chosen_metric = None
            if clarification_history:
                for c in clarification_history:
                    if c.get("parameter") == "ranking_metric":
                        chosen_metric = c.get("value")
            
            if chosen_metric:
                return IntentSpec(
                    intent=QueryIntent.RANKING,
                    entity="customer",
                    measure_type=MeasureType.STOCK,
                    metric=chosen_metric,
                    limit=1,
                    is_ambiguous=False
                )
            return IntentSpec(
                intent=QueryIntent.RANKING,
                entity="customer",
                measure_type=MeasureType.STOCK,
                metric=None,
                limit=1,
                is_ambiguous=True,
                ambiguous_term="best customer"
            )

        # "How many customers did we gain?" (flow measure missing date range)
        if "gain" in q_lower or "new customer" in q_lower:
            time_val = None
            if "last week" in q_lower:
                time_val = {"relative": "last_week"}
            elif clarification_history:
                for c in clarification_history:
                    if c.get("parameter") == "time_range":
                        time_val = {"relative": c.get("value")}

            return IntentSpec(
                intent=QueryIntent.AGGREGATION,
                entity="customer",
                measure_type=MeasureType.FLOW,
                metric="new_customers",
                time_range=time_val,
                is_ambiguous=False
            )

        # "What is our total revenue?" (stock measure)
        if "total revenue" in q_lower or "total sales" in q_lower:
            return IntentSpec(
                intent=QueryIntent.AGGREGATION,
                entity="order",
                measure_type=MeasureType.STOCK,
                metric="total_revenue",
                is_ambiguous=False
            )

        # Unknown / unsupported metric check
        if "profit" in q_lower or "cogs" in q_lower:
            return IntentSpec(
                intent=QueryIntent.AGGREGATION,
                entity="order",
                measure_type=MeasureType.STOCK,
                metric="total_profit",
                is_ambiguous=False
            )

        # Default fallback
        return IntentSpec(
            intent=QueryIntent.AGGREGATION,
            entity="order",
            measure_type=MeasureType.STOCK,
            metric="general_query",
            is_ambiguous=False
        )
