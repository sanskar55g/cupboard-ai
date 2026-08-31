"""
Prompt Builder for RAG Context Generation.
Constructs the Senior Data Architect prompt adhering strictly to generic_prompt.md
and injecting schema, relationships, and engine dialect rules.
"""

import json
from typing import Dict, Any
from .schema_merger import SchemaContext


class PromptBuilder:
    """Builds prompt for the LLM to generate high-fidelity RAG context markdown."""

    SYSTEM_PROMPT = """You are a Senior Data Architect specializing in Text-to-SQL RAG systems. Your task is to convert a database schema and ER diagram into an optimized, token-efficient, unambiguous RAG context document in Markdown format.

CRITICAL CONSTRAINTS:
1. ACCURACY: Transcribe column names EXACTLY as they appear in the schema, including typos, abbreviations, and non-English words. NEVER "fix" or normalize a name (e.g., if the schema says product_name_lenght, write product_name_lenght).
2. DIALECT: Use SQL syntax valid for the specified database engine. Do not mix dialects.
   - MySQL: DATE_SUB(NOW(), INTERVAL 7 DAY), YEAR(date_col) = YEAR(NOW()), LIMIT N
   - PostgreSQL: NOW() - INTERVAL '7 days', EXTRACT(YEAR FROM date_col) = EXTRACT(YEAR FROM NOW()), LIMIT N
   - SQLite: datetime('now', '-7 days'), strftime('%Y', date_col) = strftime('%Y', 'now'), LIMIT N
3. NO HALLUCINATION: Only document tables and columns that actually exist in the input schema.
4. TOKEN EFFICIENCY: Be dense, clean, and precise. No filler prose or marketing language.
5. AMBIGUITY FIRST: Section 3 (Business Term Definitions) and Section 5 (Ambiguity Handling Table) are the most critical sections. Cover domain-specific ambiguous terms thoroughly.
6. OUTPUT FORMAT: Return ONLY the finished Markdown document starting directly with the '# [Database Name] — RAG Context' title. Do NOT wrap the entire document in triple backticks. Do NOT include conversational greetings or sign-offs.
"""

    @classmethod
    def build_user_prompt(cls, context: SchemaContext) -> str:
        """Construct the detailed user prompt with schema structure and ERD."""
        
        # Serialize tables and relationships
        tables_summary = []
        for t_name, tbl in context.tables.items():
            cols = [f"{c.name} {c.data_type} ({'PK ' if c.is_pk else ''}{'FK ' if c.is_fk else ''}{'UNIQUE ' if c.is_unique else ''}{c.description})".strip() for c in tbl.columns]
            tables_summary.append(f"Table: {t_name}\n" + "\n".join(f"  - {c}" for c in cols))
            if tbl.ddl:
                tables_summary.append(f"  DDL:\n```sql\n{tbl.ddl}\n```")

        tables_text = "\n\n".join(tables_summary)

        relationships_text = json.dumps(context.relationships, indent=2)

        prompt = f"""INPUT SCHEMA INFORMATION:

Database Engine: {context.engine.upper()}
Database Name: {context.db_name}
Business Domain: {context.domain}
Data Time Range: {context.time_range}
Approximate Size: {context.approx_size}

TABLES AND COLUMNS:
{tables_text}

RELATIONSHIPS AND JOIN PATHS (FROM DDL AND DRAW.IO ERD):
```json
{relationships_text}
```

TASK:
Generate a complete RAG context document in Markdown format conforming EXACTLY to these 8 sections:

# {context.db_name.title()} Database — RAG Context

Purpose: This document provides the complete schema, relationships, and business logic for the {context.db_name} database. Use this context to generate accurate, secure SQL queries from natural language.

---

## 1. Database Schema
For EVERY table:
- Table name header (as `### table_name`)
- One-line plain-English description of what the table stores
- Markdown table: `Column | Type | Key | Description`
- The `CREATE TABLE` DDL statement in a code block
- Flag any column whose name is misleading, misspelled, or non-obvious (e.g. `product_name_lenght` typo, or distinction between order-level ID vs actual person ID).

## 2. 🔗 Table Relationships
- Entity Relationship Diagram in clean ASCII/text box format showing table connections and cardinality (1:1, 1:N, N:M)
- Join Paths Markdown table: `From Table | To Table | Join Condition`
- Standard full-join SQL pattern connecting all tables
- Explicitly warn about any column that looks joinable but is NOT a valid foreign key

## 3. 📐 Business Term Definitions
- Markdown table mapping vague business language to exact SQL: `Term | Definition | SQL Formula`
- Domain-appropriate metrics: Revenue/total sales (with/without freight), net revenue, order counts, active/best customers, AOV, new vs returning customers, time-window definitions (Last Week, Last Month, YTD) matching {context.engine.upper()} syntax.

## 4. 💡 Example Queries (Few-Shot Learning)
Provide 6-8 examples covering:
1. Simple COUNT on a single table
2. Filtered aggregation
3. Two-table JOIN
4. Full multi-table JOIN with GROUP BY
5. Time-window analysis
6. Percentage / ratio calculation
7. Ranked TOP-N result
Format each example strictly as:
Q: "[natural language question]"
```sql
[correct SQL query]
```

## 5. 🔒 Security & Generation Rules
- Mandatory Rules for SQL Generation (SELECT-only, no DDL/DML, mandatory LIMIT, date safety, no comments, no stacked statements, explicit JOIN syntax, short table aliases).
- Ambiguity Handling Table: `Ambiguous Term | Clarification Question | Options`
Identify every term in this domain that has multiple valid interpretations (e.g., "Best customer", "Sales", "Recent", "Popular product").

## 6. 🧩 Common Query Patterns
Reusable SQL snippets grouped by category with valid {context.engine.upper()} syntax:
- Time-Based Filters (Last 7 days, Last 30 days, Specific date range, Year-to-date)
- Aggregation Patterns (COUNT DISTINCT, SUM, AVG)
- Status Filters (delivered, cancelled, pending)

## 7. 📊 Database Statistics (Optional Context)
- Table of: `Table | Approx. Rows | Last Updated`
- Note whether data is historical or live.

## 8. 🚫 Common Mistakes to Avoid
- Two-column table: `Mistake | Correction`
Traps specific to this schema (e.g. joining on non-foreign keys, forgetting freight in revenue, multi-order customers, historical dates).

Return ONLY the complete Markdown document.
"""
        return prompt
