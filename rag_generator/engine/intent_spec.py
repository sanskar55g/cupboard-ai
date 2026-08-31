"""
IntentSpec Data Structure.
Structured representation of user questions extracted by LLM Call A (Intent Analyzer).
Contains zero SQL generation capabilities.
"""

from typing import Dict, List, Any, Optional


class MeasureType:
    FLOW = "flow"    # A quantity over a period (e.g., customers gained, revenue last month). Requires a time window.
    STOCK = "stock"  # A quantity at a point in time / cumulative (e.g., total revenue, how many customers).


class QueryIntent:
    AGGREGATION = "aggregation"
    RANKING = "ranking"
    FILTER = "filter"
    LOOKUP = "lookup"
    COMPARISON = "comparison"


class IntentSpec:
    """Structured intent representation produced by the Intent Analyzer."""

    def __init__(
        self,
        intent: str = QueryIntent.AGGREGATION,
        entity: str = "order",
        measure_type: str = MeasureType.STOCK,
        metric: Optional[str] = None,
        dimensions: Optional[List[str]] = None,
        time_range: Optional[Dict[str, Any]] = None,
        filters: Optional[List[Dict[str, Any]]] = None,
        limit: int = 1000,
        is_ambiguous: bool = False,
        ambiguous_term: Optional[str] = None,
        model_reported_ready: bool = False
    ):
        self.intent = intent
        self.entity = entity
        self.measure_type = measure_type
        self.metric = metric
        self.dimensions = dimensions or []
        self.time_range = time_range
        self.filters = filters or []
        self.limit = limit
        self.is_ambiguous = is_ambiguous
        self.ambiguous_term = ambiguous_term
        self.model_reported_ready = model_reported_ready

    def to_dict(self) -> Dict[str, Any]:
        return {
            "intent": self.intent,
            "entity": self.entity,
            "measure_type": self.measure_type,
            "metric": self.metric,
            "dimensions": self.dimensions,
            "time_range": self.time_range,
            "filters": self.filters,
            "limit": self.limit,
            "is_ambiguous": self.is_ambiguous,
            "ambiguous_term": self.ambiguous_term,
            "model_reported_ready": self.model_reported_ready
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "IntentSpec":
        return cls(
            intent=data.get("intent", QueryIntent.AGGREGATION),
            entity=data.get("entity", "order"),
            measure_type=data.get("measure_type", MeasureType.STOCK),
            metric=data.get("metric"),
            dimensions=data.get("dimensions", []),
            time_range=data.get("time_range"),
            filters=data.get("filters", []),
            limit=int(data.get("limit", 1000)),
            is_ambiguous=bool(data.get("is_ambiguous", False)),
            ambiguous_term=data.get("ambiguous_term"),
            model_reported_ready=bool(data.get("model_reported_ready", False))
        )
