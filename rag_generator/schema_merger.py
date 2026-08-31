"""
Schema & ERD Merger.
Merges DDL structure with Draw.io visual ERD annotations,
computes join paths, formats ASCII ERD diagrams, and prepares enriched schema context.
"""

from typing import Dict, List, Any, Optional, Tuple
from .ddl_parser import DDLTable, DDLColumn
from .drawio_parser import DrawioEntity, DrawioRelationship


class SchemaContext:
    """Enriched schema context combining DDL specifications and Draw.io visual relationships."""

    def __init__(
        self,
        tables: Dict[str, DDLTable],
        relationships: List[Dict[str, Any]],
        db_name: str = "database",
        engine: str = "mysql",
        domain: str = "general",
        time_range: str = "historical",
        approx_size: str = "unknown"
    ):
        self.tables = tables
        self.relationships = relationships
        self.db_name = db_name
        self.engine = engine.lower()
        self.domain = domain
        self.time_range = time_range
        self.approx_size = approx_size

    def to_dict(self) -> Dict[str, Any]:
        return {
            "database_name": self.db_name,
            "engine": self.engine,
            "domain": self.domain,
            "time_range": self.time_range,
            "approx_size": self.approx_size,
            "tables": {name: tbl.to_dict() for name, tbl in self.tables.items()},
            "relationships": self.relationships
        }


class SchemaMerger:
    """Merges DDL tables and Draw.io ERD entities and builds join paths."""

    @classmethod
    def merge(
        cls,
        ddl_tables: Dict[str, DDLTable],
        drawio_entities: Optional[Dict[str, DrawioEntity]] = None,
        drawio_relationships: Optional[List[DrawioRelationship]] = None,
        db_name: str = "my_database",
        engine: str = "mysql",
        domain: str = "e-commerce",
        time_range: str = "2017-2024",
        approx_size: str = "100K rows"
    ) -> SchemaContext:
        """
        Merge DDL and Draw.io into unified SchemaContext.
        """
        tables = dict(ddl_tables)
        drawio_entities = drawio_entities or {}
        drawio_relationships = drawio_relationships or []

        # If Draw.io has entities that DDL does not have, synthesize DDLTable
        for eid, entity in drawio_entities.items():
            t_name = entity.name
            matching_key = None
            for existing_name in tables:
                if existing_name.lower() == t_name.lower():
                    matching_key = existing_name
                    break

            if not matching_key:
                # Add table from draw.io
                new_tbl = DDLTable(name=t_name, description=f"Imported from ERD diagram: {t_name}")
                for f in entity.fields:
                    col_name = f.get("name", "")
                    if col_name:
                        new_tbl.columns.append(DDLColumn(
                            name=col_name,
                            data_type="VARCHAR(50)",
                            is_pk=f.get("is_pk", False),
                            is_fk=f.get("is_fk", False)
                        ))
                tables[t_name] = new_tbl

        # Consolidate relationships / join paths
        consolidated_rels: List[Dict[str, Any]] = []
        seen_edges = set()

        # 1. From DDL Foreign Keys
        for tbl_name, tbl in tables.items():
            for fk in tbl.foreign_keys:
                from_col = fk["from_column"]
                to_tbl = fk["to_table"]
                to_col = fk["to_column"]
                edge_key = (tbl_name.lower(), to_tbl.lower(), from_col.lower(), to_col.lower())
                if edge_key not in seen_edges:
                    seen_edges.add(edge_key)
                    consolidated_rels.append({
                        "from_table": tbl_name,
                        "to_table": to_tbl,
                        "from_column": from_col,
                        "to_column": to_col,
                        "condition": f"{tbl_name}.{from_col} = {to_tbl}.{to_col}",
                        "cardinality": "N:1",
                        "source": "DDL"
                    })

        # 2. From Draw.io Relationships
        for rel in drawio_relationships:
            s_tbl = rel.source_table
            t_tbl = rel.target_table
            if not s_tbl or not t_tbl:
                continue

            # Check if condition already exists
            match_found = False
            for c_rel in consolidated_rels:
                if (c_rel["from_table"].lower() == s_tbl.lower() and c_rel["to_table"].lower() == t_tbl.lower()) or \
                   (c_rel["from_table"].lower() == t_tbl.lower() and c_rel["to_table"].lower() == s_tbl.lower()):
                    match_found = True
                    break

            if not match_found:
                # Infer join column by matching column names across the two tables
                src_obj = None
                tgt_obj = None
                for t in tables.values():
                    if t.name.lower() == s_tbl.lower():
                        src_obj = t
                    if t.name.lower() == t_tbl.lower():
                        tgt_obj = t

                join_cond = f"{s_tbl}.id = {t_tbl}.id"
                from_c = "id"
                to_c = "id"

                if src_obj and tgt_obj:
                    # Look for matching PK / FK or common column name
                    src_cols = {c.name.lower(): c.name for c in src_obj.columns}
                    tgt_cols = {c.name.lower(): c.name for c in tgt_obj.columns}
                    
                    # Common column
                    common = set(src_cols.keys()).intersection(set(tgt_cols.keys()))
                    if common:
                        chosen = list(common)[0]
                        from_c = src_cols[chosen]
                        to_c = tgt_cols[chosen]
                        join_cond = f"{s_tbl}.{from_c} = {t_tbl}.{to_c}"
                    else:
                        # Check if tgt PK is named like <s_tbl>_id
                        candidate_fk = f"{s_tbl.rstrip('s')}_id"
                        if candidate_fk in tgt_cols and candidate_fk in src_cols:
                            from_c = src_cols[candidate_fk]
                            to_c = tgt_cols[candidate_fk]
                            join_cond = f"{s_tbl}.{from_c} = {t_tbl}.{to_c}"

                consolidated_rels.append({
                    "from_table": s_tbl,
                    "to_table": t_tbl,
                    "from_column": from_c,
                    "to_column": to_c,
                    "condition": join_cond,
                    "cardinality": rel.cardinality,
                    "source": "Draw.io"
                })

        return SchemaContext(
            tables=tables,
            relationships=consolidated_rels,
            db_name=db_name,
            engine=engine,
            domain=domain,
            time_range=time_range,
            approx_size=approx_size
        )

    @classmethod
    def generate_ascii_erd(cls, context: SchemaContext) -> str:
        """Generate a clean ASCII ERD representation of tables and connections."""
        lines = []
        tables = list(context.tables.values())
        if not tables:
            return "No tables defined."

        # Header boxes
        headers = []
        for t in tables[:4]:
            headers.append(f"┌─────────────┐\n│ {t.name.center(11)} │\n└─────────────┘")

        # Join list
        lines.append("Entity Relationship Paths:")
        for r in context.relationships:
            card = r.get("cardinality", "1:N")
            lines.append(f"  {r['from_table']} ({card}) ───► {r['to_table']}  ON  {r['condition']}")

        return "\n".join(lines)
