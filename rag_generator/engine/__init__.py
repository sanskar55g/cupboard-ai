"""
DataChat Core Query Engine Package (@datachat/engine).
Implements the 2-LLM pipeline, deterministic Completeness Gate, AST SQL Validator,
and safe execution pipeline.
"""

from .intent_spec import IntentSpec, MeasureType, QueryIntent
from .completeness_gate import CompletenessGate, GateStatus, GateResult
from .intent_analyzer import IntentAnalyzer
from .sql_generator import SQLGenerator, GateViolationError
from .sql_validator import SQLValidator, ValidationResult
from .engine_pipeline import QueryEnginePipeline

__all__ = [
    "IntentSpec",
    "MeasureType",
    "QueryIntent",
    "CompletenessGate",
    "GateStatus",
    "GateResult",
    "IntentAnalyzer",
    "SQLGenerator",
    "GateViolationError",
    "SQLValidator",
    "ValidationResult",
    "QueryEnginePipeline"
]
