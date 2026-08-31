"""
Unified Query Engine Pipeline.
Coordinates Intent Analyzer, Completeness Gate, SQL Generator, SQL Validator, and DB Execution.
"""

from typing import Dict, List, Any, Optional
from .intent_spec import IntentSpec
from .completeness_gate import CompletenessGate, GateResult, GateStatus
from .intent_analyzer import IntentAnalyzer
from .sql_generator import SQLGenerator, GateViolationError
from .sql_validator import SQLValidator, ValidationResult
from ..db_manager import DatabaseManager


class EngineResponse:
    """Standardized response from the DataChat Query Engine."""

    def __init__(
        self,
        status: str,  # READY | CLARIFICATION_REQUIRED | BLOCKED | ERROR
        question: str,
        intent_spec: Optional[IntentSpec] = None,
        gate_result: Optional[GateResult] = None,
        generated_sql: Optional[str] = None,
        validation: Optional[ValidationResult] = None,
        data: Optional[Dict[str, Any]] = None,
        suggested_chart: Optional[str] = None,
        message: Optional[str] = None
    ):
        self.status = status
        self.question = question
        self.intent_spec = intent_spec
        self.gate_result = gate_result
        self.generated_sql = generated_sql
        self.validation = validation
        self.data = data
        self.suggested_chart = suggested_chart
        self.message = message

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "question": self.question,
            "intent_spec": self.intent_spec.to_dict() if self.intent_spec else None,
            "gate_result": self.gate_result.to_dict() if self.gate_result else None,
            "generated_sql": self.generated_sql,
            "validation": self.validation.to_dict() if self.validation else None,
            "data": self.data,
            "suggested_chart": self.suggested_chart,
            "message": self.message
        }


class QueryEnginePipeline:
    """Complete 2-LLM query processing pipeline with deterministic completeness gating."""

    def __init__(
        self,
        db_manager: Optional[DatabaseManager] = None,
        intent_analyzer: Optional[IntentAnalyzer] = None,
        sql_generator: Optional[SQLGenerator] = None,
        allowed_tables: Optional[List[str]] = None
    ):
        self.db_manager = db_manager or DatabaseManager()
        self.intent_analyzer = intent_analyzer or IntentAnalyzer()
        self.sql_generator = sql_generator or SQLGenerator(dialect=self.db_manager.config.engine)
        self.allowed_tables = allowed_tables or ["users", "products", "orders", "order_items"]

    def process_question(
        self,
        question: str,
        rag_context_markdown: str,
        clarification_history: Optional[List[Dict[str, str]]] = None,
        round_count: int = 0,
        default_time_window: Optional[str] = None
    ) -> EngineResponse:
        """
        Process a user question through the complete engine pipeline.
        """
        # Step 1: LLM Call A (Intent Analysis)
        intent_spec = self.intent_analyzer.analyze(
            question=question,
            clarification_history=clarification_history
        )

        # Step 2: Completeness Gate (Deterministic)
        gate_result = CompletenessGate.evaluate(
            intent_spec=intent_spec,
            round_count=round_count,
            default_time_window=default_time_window
        )

        # Step 3: If not READY -> Return Structured Clarification Request
        if not gate_result.is_ready:
            return EngineResponse(
                status=gate_result.status,
                question=question,
                intent_spec=intent_spec,
                gate_result=gate_result,
                message=gate_result.reason
            )

        # Step 4: LLM Call B (SQL Generation)
        try:
            raw_sql = self.sql_generator.generate_sql(
                gate_result=gate_result,
                rag_context_markdown=rag_context_markdown,
                user_question=question
            )
        except GateViolationError as gve:
            return EngineResponse(
                status="GATE_VIOLATION",
                question=question,
                intent_spec=intent_spec,
                gate_result=gate_result,
                message=str(gve)
            )

        # Step 5: SQL AST & Security Validation
        validation = SQLValidator.validate(
            sql=raw_sql,
            allowed_tables=self.allowed_tables
        )

        if not validation.is_valid:
            return EngineResponse(
                status="BLOCKED_BY_VALIDATOR",
                question=question,
                intent_spec=intent_spec,
                gate_result=gate_result,
                generated_sql=raw_sql,
                validation=validation,
                message=validation.reason
            )

        # Step 6: Safe Database Execution
        query_res = self.db_manager.execute_query(validation.validated_sql)

        # Step 7: Chart Suggestion
        suggested_chart = self._suggest_chart(intent_spec, query_res)

        return EngineResponse(
            status="READY",
            question=question,
            intent_spec=intent_spec,
            gate_result=gate_result,
            generated_sql=validation.validated_sql,
            validation=validation,
            data=query_res,
            suggested_chart=suggested_chart
        )

    @staticmethod
    def _suggest_chart(spec: IntentSpec, data: Dict[str, Any]) -> str:
        """Infer best chart representation from query intent and dimensions."""
        if not data or not data.get("rows"):
            return "none"

        cols = data.get("columns", [])
        row_count = len(data.get("rows", []))

        if row_count == 1 and len(cols) == 1:
            return "metric_card"
        if any("date" in c.lower() or "year" in c.lower() or "month" in c.lower() for c in cols):
            return "line_chart"
        if any("city" in c.lower() or "state" in c.lower() or "category" in c.lower() for c in cols):
            return "bar_chart"
        if row_count <= 6:
            return "donut_chart"

        return "table"
