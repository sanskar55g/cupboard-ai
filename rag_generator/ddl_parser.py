"""
SQL DDL Parser.
Extracts tables, columns, exact data types, constraints (PK/FK/UNIQUE/NULL),
and foreign key relationships from SQL DDL scripts while preserving exact column spellings.
"""

import re
from typing import Dict, List, Any, Optional


class DDLColumn:
    def __init__(
        self,
        name: str,
        data_type: str,
        is_pk: bool = False,
        is_fk: bool = False,
        is_unique: bool = False,
        is_nullable: bool = True,
        default: Optional[str] = None,
        description: Optional[str] = None,
        fk_target_table: Optional[str] = None,
        fk_target_col: Optional[str] = None
    ):
        self.name = name
        self.data_type = data_type
        self.is_pk = is_pk
        self.is_fk = is_fk
        self.is_unique = is_unique
        self.is_nullable = is_nullable
        self.default = default
        self.description = description or ""
        self.fk_target_table = fk_target_table
        self.fk_target_col = fk_target_col

    def to_dict(self) -> Dict[str, Any]:
        key_type = "PK" if self.is_pk and not self.is_fk else (
            "PK, FK" if self.is_pk and self.is_fk else (
                "FK" if self.is_fk else (
                    "UNIQUE" if self.is_unique else ""
                )
            )
        )
        return {
            "name": self.name,
            "type": self.data_type,
            "key": key_type,
            "is_pk": self.is_pk,
            "is_fk": self.is_fk,
            "is_unique": self.is_unique,
            "is_nullable": self.is_nullable,
            "default": self.default,
            "description": self.description,
            "fk_target_table": self.fk_target_table,
            "fk_target_col": self.fk_target_col
        }


class DDLTable:
    def __init__(self, name: str, ddl: str = "", description: str = ""):
        self.name = name
        self.ddl = ddl
        self.description = description
        self.columns: List[DDLColumn] = []
        self.primary_keys: List[str] = []
        self.foreign_keys: List[Dict[str, str]] = []  # [{from_col, to_table, to_col}]
        self.unique_keys: List[str] = []

    def get_column(self, col_name: str) -> Optional[DDLColumn]:
        for col in self.columns:
            if col.name.lower() == col_name.lower():
                return col
        return None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "ddl": self.ddl,
            "primary_keys": self.primary_keys,
            "foreign_keys": self.foreign_keys,
            "unique_keys": self.unique_keys,
            "columns": [c.to_dict() for c in self.columns]
        }


class DDLParser:
    """Parses SQL DDL statements and extracts tables, columns, types, and constraints."""

    @staticmethod
    def _clean_sql(sql_content: str) -> str:
        """Remove SQL comments (single-line -- and block /* ... */)."""
        # Remove block comments
        sql = re.sub(r"/\*.*?\*/", "", sql_content, flags=re.DOTALL)
        # Remove single line comments
        sql = re.sub(r"--[^\n]*", "", sql)
        return sql

    @classmethod
    def parse(cls, ddl_text: str) -> Dict[str, DDLTable]:
        """
        Parse DDL text and return dictionary of table_name -> DDLTable.
        """
        cleaned = cls._clean_sql(ddl_text)
        tables: Dict[str, DDLTable] = {}

        # Match CREATE TABLE statements: CREATE TABLE [IF NOT EXISTS] `?([a-zA-Z0-9_]+)`? \((.*)\);?
        create_table_regex = re.compile(
            r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:[`\"']?([a-zA-Z0-9_]+)[`\"']?\.)?[`\"']?([a-zA-Z0-9_]+)[`\"']?\s*\((.*?)\)(?:\s*ENGINE\s*=\s*[a-zA-Z0-9_]+)?(?:\s*DEFAULT\s+CHARSET\s*=\s*[a-zA-Z0-9_]+)?(?:\s*AUTO_INCREMENT\s*=\s*\d+)?(?:\s*COMMENT\s*=\s*['\"].*?['\"])?\s*;",
            re.IGNORECASE | re.DOTALL
        )

        for match in create_table_regex.finditer(cleaned):
            schema_name = match.group(1)
            tbl_name = match.group(2)
            body = match.group(3)
            full_statement = match.group(0).strip()

            table = DDLTable(name=tbl_name, ddl=full_statement)
            cls._parse_table_body(table, body)
            tables[tbl_name] = table

        # Also look for ALTER TABLE ... ADD CONSTRAINT FOREIGN KEY
        alter_fk_regex = re.compile(
            r"ALTER\s+TABLE\s+[`\"']?([a-zA-Z0-9_]+)[`\"']?\s+ADD\s+(?:CONSTRAINT\s+[`\"']?[a-zA-Z0-9_]+[`\"']?\s+)?FOREIGN\s+KEY\s*\(\s*[`\"']?([a-zA-Z0-9_]+)[`\"']?\s*\)\s*REFERENCES\s+[`\"']?([a-zA-Z0-9_]+)[`\"']?\s*\(\s*[`\"']?([a-zA-Z0-9_]+)[`\"']?\s*\)",
            re.IGNORECASE
        )

        for match in alter_fk_regex.finditer(cleaned):
            tbl = match.group(1)
            from_col = match.group(2)
            to_tbl = match.group(3)
            to_col = match.group(4)

            if tbl in tables:
                table = tables[tbl]
                table.foreign_keys.append({
                    "from_column": from_col,
                    "to_table": to_tbl,
                    "to_column": to_col
                })
                col = table.get_column(from_col)
                if col:
                    col.is_fk = True
                    col.fk_target_table = to_tbl
                    col.fk_target_col = to_col

        return tables

    @classmethod
    def _parse_table_body(cls, table: DDLTable, body: str):
        """Parse columns, PKs, FKs, and UNIQUE constraints within a CREATE TABLE body."""
        # Split body by commas that are NOT inside parentheses
        items = []
        paren_depth = 0
        current_item = []

        for char in body:
            if char == "(":
                paren_depth += 1
                current_item.append(char)
            elif char == ")":
                paren_depth -= 1
                current_item.append(char)
            elif char == "," and paren_depth == 0:
                items.append("".join(current_item).strip())
                current_item = []
            else:
                current_item.append(char)

        if current_item:
            items.append("".join(current_item).strip())

        for raw_line in items:
            line = raw_line.strip()
            if not line:
                continue

            # Check Table-level PRIMARY KEY (col1, col2...)
            pk_match = re.match(r"^PRIMARY\s+KEY\s*\((.*?)\)", line, re.IGNORECASE)
            if pk_match:
                cols = [c.strip().strip("`\"'") for c in pk_match.group(1).split(",")]
                table.primary_keys.extend(cols)
                continue

            # Check Table-level FOREIGN KEY (col) REFERENCES other_table(other_col)
            fk_match = re.match(
                r"^(?:CONSTRAINT\s+[`\"']?[a-zA-Z0-9_]+[`\"']?\s+)?FOREIGN\s+KEY\s*\(\s*[`\"']?([a-zA-Z0-9_]+)[`\"']?\s*\)\s*REFERENCES\s+[`\"']?([a-zA-Z0-9_]+)[`\"']?\s*\(\s*[`\"']?([a-zA-Z0-9_]+)[`\"']?\s*\)",
                line,
                re.IGNORECASE
            )
            if fk_match:
                from_col = fk_match.group(1)
                to_tbl = fk_match.group(2)
                to_col = fk_match.group(3)
                table.foreign_keys.append({
                    "from_column": from_col,
                    "to_table": to_tbl,
                    "to_column": to_col
                })
                continue

            # Check Table-level UNIQUE (col1, ...) or KEY / INDEX
            uniq_match = re.match(r"^(?:CONSTRAINT\s+[`\"']?[a-zA-Z0-9_]+[`\"']?\s+)?UNIQUE\s*(?:KEY|INDEX)?\s*(?:[`\"']?[a-zA-Z0-9_]+[`\"']?\s*)?\((.*?)\)", line, re.IGNORECASE)
            if uniq_match:
                cols = [c.strip().strip("`\"'") for c in uniq_match.group(1).split(",")]
                table.unique_keys.extend(cols)
                continue

            if re.match(r"^(?:KEY|INDEX)\s+", line, re.IGNORECASE):
                continue

            # Otherwise, it's a Column definition: `col_name` DATA_TYPE [CONSTRAINTS...]
            cls._parse_column_definition(table, line)

        # Apply primary key and foreign key flags to columns
        for pk_name in table.primary_keys:
            col = table.get_column(pk_name)
            if col:
                col.is_pk = True

        for fk_entry in table.foreign_keys:
            col = table.get_column(fk_entry["from_column"])
            if col:
                col.is_fk = True
                col.fk_target_table = fk_entry["to_table"]
                col.fk_target_col = fk_entry["to_column"]

        for uq_name in table.unique_keys:
            col = table.get_column(uq_name)
            if col:
                col.is_unique = True

    @classmethod
    def _parse_column_definition(cls, table: DDLTable, line: str):
        """Parse a single column line into a DDLColumn object."""
        # Match `column_name` DATA_TYPE(...) constraints
        col_regex = re.compile(
            r"^[`\"']?([a-zA-Z0-9_]+)[`\"']?\s+([a-zA-Z0-9_]+(?:\s*\([^)]+\))?)(.*)$",
            re.IGNORECASE
        )
        match = col_regex.match(line)
        if not match:
            return

        col_name = match.group(1)
        data_type = match.group(2).strip().upper()
        rest = match.group(3).strip()

        is_pk = False
        is_unique = False
        is_nullable = True
        is_fk = False
        default_val = None
        description = ""
        fk_table = None
        fk_col = None

        if re.search(r"\bPRIMARY\s+KEY\b", rest, re.IGNORECASE):
            is_pk = True
            table.primary_keys.append(col_name)

        if re.search(r"\bUNIQUE\b", rest, re.IGNORECASE):
            is_unique = True

        if re.search(r"\bNOT\s+NULL\b", rest, re.IGNORECASE):
            is_nullable = False

        # In-line REFERENCES other_table(col)
        ref_match = re.search(r"\bREFERENCES\s+[`\"']?([a-zA-Z0-9_]+)[`\"']?\s*\(\s*[`\"']?([a-zA-Z0-9_]+)[`\"']?\s*\)", rest, re.IGNORECASE)
        if ref_match:
            is_fk = True
            fk_table = ref_match.group(1)
            fk_col = ref_match.group(2)
            table.foreign_keys.append({
                "from_column": col_name,
                "to_table": fk_table,
                "to_column": fk_col
            })

        # DEFAULT '...'
        default_match = re.search(r"\bDEFAULT\s+([^,]+)", rest, re.IGNORECASE)
        if default_match:
            default_val = default_match.group(1).strip()

        # COMMENT '...'
        comment_match = re.search(r"\bCOMMENT\s+['\"](.*?)['\"]", rest, re.IGNORECASE)
        if comment_match:
            description = comment_match.group(1)

        column = DDLColumn(
            name=col_name,
            data_type=data_type,
            is_pk=is_pk,
            is_fk=is_fk,
            is_unique=is_unique,
            is_nullable=is_nullable,
            default=default_val,
            description=description,
            fk_target_table=fk_table,
            fk_target_col=fk_col
        )
        table.columns.append(column)


def parse_ddl_file(filepath: str) -> Dict[str, DDLTable]:
    """Helper to parse a DDL file directly."""
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    return DDLParser.parse(content)
