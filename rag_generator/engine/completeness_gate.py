"""
Completeness Gate (Deterministic Decision Engine).
The application owns the READY decision (FR-ENG-2, FR-ENG-3, FR-ENG-4, FR-ENG-7).
Blocks SQL generation until all required parameter slots are resolved.
"""

from typing import Dict, List, Any, Optional
from .intent_spec import IntentSpec, MeasureType, QueryIntent


class GateStatus:
    READY = "READY"
    CLARIFICATION_REQUIRED = "CLARIFICATION_REQUIRED"
    UNSUPPORTED_METRIC = "UNSUPPORTED_METRIC"
    ESCALATED = "ESCALATED"


class ClarificationSlot:
    """Represents a structured parameter slot requested from the user."""
    def __init__(
        self,
        parameter_name: str,
        question: str,
        options: List[str],
        control_type: str = "button_group"  # button_group | date_picker
    ):
        self.parameter_name = parameter_name
        self.question = question
        self.options = options
        self.control_type = control_type

    def to_dict(self) -> Dict[str, Any]:
        return {
            "parameter": self.parameter_name,
            "question": self.question,
            "options": self.options,
            "control_type": self.control_type
        }


class GateResult:
    """Result of evaluating an IntentSpec against the completeness rules."""

    def __init__(
        self,
        status: str,
        intent_spec: IntentSpec,
        clarification: Optional[ClarificationSlot] = None,
        auto_applied_defaults: Optional[Dict[str, Any]] = None,
        reason: str = ""
    ):
        self.status = status
        self.intent_spec = intent_spec
        self.clarification = clarification
        self.auto_applied_defaults = auto_applied_defaults or {}
        self.reason = reason

    @property
    def is_ready(self) -> bool:
        return self.status == GateStatus.READY

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "is_ready": self.is_ready,
            "reason": self.reason,
            "clarification": self.clarification.to_dict() if self.clarification else None,
            "auto_applied_defaults": self.auto_applied_defaults,
            "intent_spec": self.intent_spec.to_dict()
        }


class CompletenessGate:
    """Evaluates IntentSpec deterministically without LLM guesswork."""

    # Standard registry of domain ambiguity rules and clarification options
    DEFAULT_AMBIGUITY_REGISTRY = {
        "best_customer": {
            "parameter": "ranking_metric",
            "question": "How should we define 'best customer'?",
            "options": ["Total Revenue (Spending)", "Order Count (Activity)", "Recent Orders (Retention)"]
        },
        "popular_product": {
            "parameter": "ranking_metric",
            "question": "How should we measure 'popular'?",
            "options": ["Total Quantity Sold", "Total Revenue Generated", "Order Count"]
        },
        "sales": {
            "parameter": "revenue_scope",
            "question": "Should sales include freight/shipping charges?",
            "options": ["Include Freight (Gross Revenue)", "Exclude Freight (Product Price Only)"]
        },
        "recent": {
            "parameter": "time_range",
            "question": "What time period would you like to analyze?",
            "options": ["Last 7 days", "Last 30 days", "Last 90 days", "Year to date"],
            "control_type": "date_picker"
        }
    }

    # Unsupported metrics that do not exist in standard e-commerce schemas (prevent hallucination)
    UNSUPPORTED_METRICS = ["profit", "cogs", "margin", "customer_acquisition_cost", "cac", "ltv_projected"]

    @classmethod
    def evaluate(
        cls,
        intent_spec: IntentSpec,
        round_count: int = 0,
        knowledge_pack_rules: Optional[Dict[str, Any]] = None,
        default_time_window: Optional[str] = None
    ) -> GateResult:
        """
        Evaluate IntentSpec and return GateResult (READY, CLARIFICATION_REQUIRED, or ESCALATED).
        """
        rules = dict(cls.DEFAULT_AMBIGUITY_REGISTRY)
        if knowledge_pack_rules:
            rules.update(knowledge_pack_rules)

        # 1. Round Limit Check (Max 2 clarification rounds before escalating)
        if round_count >= 2:
            return GateResult(
                status=GateStatus.ESCALATED,
                intent_spec=intent_spec,
                reason="Maximum structured clarification rounds exceeded. Escalating to free-text clarification."
            )

        # 2. Unsupported Metric Check (Never invent nonexistent business metrics)
        if intent_spec.metric:
            for unsupp in cls.UNSUPPORTED_METRICS:
                if unsupp in intent_spec.metric.lower():
                    return GateResult(
                        status=GateStatus.UNSUPPORTED_METRIC,
                        intent_spec=intent_spec,
                        reason=f"The requested metric '{intent_spec.metric}' is not supported by the database schema (no cost/COGS data available)."
                    )

        # 3. Ambiguity & Missing Metric Check for Ranking / Superlatives
        if intent_spec.is_ambiguous or (intent_spec.intent == QueryIntent.RANKING and not intent_spec.metric):
            ambig_key = (intent_spec.ambiguous_term or "best_customer").lower().replace(" ", "_")
            rule = rules.get(ambig_key, rules.get("best_customer"))

            clarification = ClarificationSlot(
                parameter_name=rule.get("parameter", "ranking_metric"),
                question=rule.get("question", "How should this metric be defined?"),
                options=rule.get("options", ["Total Spending", "Order Count"]),
                control_type=rule.get("control_type", "button_group")
            )
            return GateResult(
                status=GateStatus.CLARIFICATION_REQUIRED,
                intent_spec=intent_spec,
                clarification=clarification,
                reason=f"Ambiguous parameter: '{intent_spec.ambiguous_term or 'superlative'}' requires clarification."
            )

        # 4. Flow Measure Time-Window Requirement
        if intent_spec.measure_type == MeasureType.FLOW and not intent_spec.time_range:
            if default_time_window:
                # Auto-apply default time window and disclose
                auto_applied = {"time_range": default_time_window}
                intent_spec.time_range = {"relative": default_time_window}
                return GateResult(
                    status=GateStatus.READY,
                    intent_spec=intent_spec,
                    auto_applied_defaults=auto_applied,
                    reason=f"Flow measure without time window. Auto-applied default time window: '{default_time_window}'."
                )
            else:
                clarification = ClarificationSlot(
                    parameter_name="time_range",
                    question="Please select a time period for this measurement:",
                    options=["Last 7 days", "Last 30 days", "Last 90 days", "Year to date"],
                    control_type="date_picker"
                )
                return GateResult(
                    status=GateStatus.CLARIFICATION_REQUIRED,
                    intent_spec=intent_spec,
                    clarification=clarification,
                    reason="Flow measure requires a time window."
                )

        # 5. All checks passed -> READY
        return GateResult(
            status=GateStatus.READY,
            intent_spec=intent_spec,
            reason="All required parameters resolved. Query is READY for SQL generation."
        )
