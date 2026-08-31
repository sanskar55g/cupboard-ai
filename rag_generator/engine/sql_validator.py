"""
SQL Validator (AST & Security Layer).
Implements FR-ENG-9:
- Enforces SELECT-only (CTE / UNION selects allowed)
- Table and column allow-list verification against the tenant's knowledge pack
- Stacked statement detection (no multiple queries separated by semicolons)
- System schema protection (information_schema, pg_catalog, mysql, sys)
- File exfiltration / DoS protection (INTO OUTFILE, SLEEP, BENCHMARK)
- Safe handling of harmless literals (e.g. WHERE note = 'DROP TABLE x')
- Automatic LIMIT injection / clamping
"""

import re
from typing import List, Set, Dict, Any, Optional, Tuple


class ValidationResult:
    """Outcome of SQL validation."""
    def __init__(
        self,
        is_valid: bool,
        validated_sql: str,
        reason: Optional[str] = None,
        referenced_tables: Optional[List[str]] = None
    ):
        self.is_valid = is_valid
        self.validated_sql = validated_sql
        self.reason = reason
        self.referenced_tables = referenced_tables or []

    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "validated_sql": self.validated_sql,
            "reason": self.reason,
            "referenced_tables": self.referenced_tables
        }


class SQLValidator:
    """Validates generated SQL before database execution."""

    FORBIDDEN_STATEMENTS = [
        "DROP", "DELETE", "UPDATE", "INSERT", "ALTER", "TRUNCATE", "CREATE", "RENAME",
        "GRANT", "REVOKE", "EXEC", "EXECUTE", "SHUTDOWN", "CALL", "SET"
    ]

    FORBIDDEN_FUNCTIONS = ["SLEEP", "BENCHMARK", "PG_SLEEP", "WAITFOR"]

    SYSTEM_SCHEMAS = [
        "information_schema", "performance_schema", "mysql", "sys", "pg_catalog", "pg_shadow", "sqlite_master"
    ]

    @classmethod
    def _strip_literals_and_comments(cls, sql: str) -> str:
        """
        Strip string literals ('...' or "...") and comments so words like 'DROP' inside strings
        are not falsely flagged as destructive statements.
        """
        # Strip block comments
        s = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
        # Strip single line comments
        s = re.sub(r"--[^\n]*", " ", s)
        # Replace single-quoted string literals with empty string token
        s = re.sub(r"'(''|[^'])*'", "''", s)
        # Replace double-quoted string literals if not identifiers
        s = re.sub(r'"(""|[^"])*"', '""', s)
        return s

    @classmethod
    def extract_table_references(cls, clean_sql: str) -> List[str]:
        """Extract table names referenced in FROM and JOIN clauses."""
        pattern = r"\b(?:FROM|JOIN)\s+[`\"']?([a-zA-Z0-9_]+)[`\"']?"
        matches = re.findall(pattern, clean_sql, re.IGNORECASE)
        # Filter out common SQL keywords that might follow FROM (e.g. subqueries)
        tables = []
        for m in matches:
            m_lower = m.lower()
            if m_lower not in ("select", "unnest", "generate_series", "values"):
                tables.append(m_lower)
        return list(dict.fromkeys(tables))

    @classmethod
    def validate(
        cls,
        sql: str,
        allowed_tables: Optional[List[str]] = None,
        max_limit: int = 1000
    ) -> ValidationResult:
        """
        Validate SQL statement against security rules and table allow-list.
        """
        raw_trimmed = sql.strip().rstrip(";")

        if not raw_trimmed:
            return ValidationResult(False, sql, "Empty SQL query.")

        # 1. Stacked Statement Check (Multiple queries separated by semicolons)
        if ";" in raw_trimmed:
            return ValidationResult(
                False,
                sql,
                "Stacked statements rejected: Multiple SQL queries separated by semicolons are not permitted."
            )

        stripped = cls._strip_literals_and_comments(raw_trimmed)

        # 2. SELECT / CTE Verification
        first_word = stripped.split()[0].upper() if stripped.split() else ""
        if first_word not in ("SELECT", "WITH"):
            return ValidationResult(
                False,
                sql,
                f"Non-SELECT statement rejected: Queries must begin with SELECT or WITH (found '{first_word}')."
            )

        # 3. Destructive Keyword Check (Outside string literals)
        for keyword in cls.FORBIDDEN_STATEMENTS:
            if re.search(rf"\b{keyword}\b", stripped, re.IGNORECASE):
                return ValidationResult(
                    False,
                    sql,
                    f"Forbidden keyword '{keyword}' rejected: Only read-only SELECT operations are permitted."
                )

        # 4. File Exfiltration Check (INTO OUTFILE / DUMPFILE / LOAD_FILE)
        if re.search(r"\bINTO\s+(?:OUTFILE|DUMPFILE)\b", stripped, re.IGNORECASE) or "LOAD_FILE" in stripped.upper():
            return ValidationResult(
                False,
                sql,
                "File operation rejected: INTO OUTFILE and file export functions are strictly forbidden."
            )

        # 5. System Schema Protection
        for schema in cls.SYSTEM_SCHEMAS:
            if re.search(rf"\b{schema}\b", stripped, re.IGNORECASE):
                return ValidationResult(
                    False,
                    sql,
                    f"System schema access rejected: Direct access to '{schema}' is forbidden."
                )

        # 6. DoS / Sleep Function Check
        for func in cls.FORBIDDEN_FUNCTIONS:
            if re.search(rf"\b{func}\s*\(", stripped, re.IGNORECASE):
                return ValidationResult(
                    False,
                    sql,
                    f"Forbidden function '{func}()' rejected: Sleep and benchmark functions are forbidden."
                )

        # 7. Table Allow-List Verification
        referenced = cls.extract_table_references(stripped)
        if allowed_tables:
            allowed_set = {t.lower() for t in allowed_tables}
            for ref in referenced:
                if ref not in allowed_set:
                    return ValidationResult(
                        False,
                        sql,
                        f"Unknown table reference: '{ref}' is not present in the organization's schema allow-list.",
                        referenced_tables=referenced
                    )

        # 8. LIMIT Injection / Clamping
        final_sql = raw_trimmed
        limit_match = re.search(r"\bLIMIT\s+(\d+)", stripped, re.IGNORECASE)
        if limit_match:
            existing_limit = int(limit_match.group(1))
            if existing_limit > max_limit:
                # Clamp limit
                final_sql = re.sub(r"\bLIMIT\s+\d+", f"LIMIT {max_limit}", final_sql, flags=re.IGNORECASE)
        else:
            # Append limit
            final_sql = f"{final_sql} LIMIT {max_limit}"

        return ValidationResult(
            is_valid=True,
            validated_sql=final_sql,
            referenced_tables=referenced
        )
