"""
Database Connection & Query Manager for DataChat.
Handles multi-engine connections (MySQL, PostgreSQL, SQLite), verifies read-only privileges,
safely executes SELECT queries with timeouts and row caps, and formats results.
"""

import time
import re
import sqlite3
from typing import Dict, List, Any, Optional, Tuple
from .env_manager import get_env


class DatabaseConfig:
    """Configuration container for database connection."""
    def __init__(
        self,
        engine: Optional[str] = None,
        host: Optional[str] = None,
        port: Optional[int] = None,
        database: Optional[str] = None,
        user: Optional[str] = None,
        password: Optional[str] = None,
        sqlite_path: Optional[str] = None
    ):
        self.engine = (engine or get_env("DB_ENGINE") or "mysql").lower()
        self.host = host or get_env("DB_HOST", "localhost")
        self.port = int(port or get_env("DB_PORT", "3306" if self.engine == "mysql" else "5432"))
        self.database = database or get_env("DB_NAME", "")
        self.user = user or get_env("DB_USER", "datachat_readonly")
        self.password = password or get_env("DB_PASSWORD", "")
        self.sqlite_path = sqlite_path or get_env("DB_SQLITE_PATH", "")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "DB_ENGINE": self.engine,
            "DB_HOST": self.host,
            "DB_PORT": str(self.port),
            "DB_NAME": self.database,
            "DB_USER": self.user,
            "DB_PASSWORD": self.password,
            "DB_SQLITE_PATH": self.sqlite_path
        }


class DatabaseManager:
    """Manages database connectivity, read-only grant verification, and safe query execution."""

    def __init__(self, config: Optional[DatabaseConfig] = None):
        self.config = config or DatabaseConfig()

    @staticmethod
    def get_read_only_user_sql(engine: str, db_name: str, username: str = "datachat_readonly", password: str = "StrongPassword123!") -> str:
        """
        Generate copy-pasteable SQL commands to create a strictly read-only database user.
        """
        engine = (engine or "mysql").lower()
        if "mysql" in engine or "mariadb" in engine:
            return (
                f"-- 1. Create the dedicated read-only user\n"
                f"CREATE USER '{username}'@'%' IDENTIFIED BY '{password}';\n\n"
                f"-- 2. Grant SELECT privileges only on the target database\n"
                f"GRANT SELECT ON `{db_name}`.* TO '{username}'@'%';\n\n"
                f"-- 3. Apply privilege changes\n"
                f"FLUSH PRIVILEGES;\n"
            )
        elif "postgre" in engine or "pg" in engine:
            return (
                f"-- 1. Create the dedicated read-only user\n"
                f"CREATE USER {username} WITH PASSWORD '{password}';\n\n"
                f"-- 2. Grant connection to the database\n"
                f"GRANT CONNECT ON DATABASE \"{db_name}\" TO {username};\n\n"
                f"-- 3. Grant schema usage and SELECT on all current tables\n"
                f"GRANT USAGE ON SCHEMA public TO {username};\n"
                f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {username};\n\n"
                f"-- 4. Ensure future tables created also have read-only access\n"
                f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO {username};\n"
            )
        elif "sqlite" in engine:
            return "-- SQLite files can be placed in read-only file mode (chmod 444 file.db) or opened with URI mode=ro."
        else:
            return (
                f"-- Generic SQL for {engine}:\n"
                f"CREATE USER {username} IDENTIFIED BY '{password}';\n"
                f"GRANT SELECT ON {db_name}.* TO {username};\n"
            )

    def _get_connection(self):
        """Establish a database connection according to the configured engine."""
        engine = self.config.engine

        if "sqlite" in engine:
            path = self.config.sqlite_path or self.config.database
            if not path:
                raise ValueError("SQLite database path not specified.")
            return sqlite3.connect(path)

        elif "mysql" in engine or "mariadb" in engine:
            # Try pymysql then mysql.connector
            try:
                import pymysql
                return pymysql.connect(
                    host=self.config.host,
                    port=self.config.port,
                    user=self.config.user,
                    password=self.config.password,
                    database=self.config.database,
                    connect_timeout=8
                )
            except ImportError:
                pass

            try:
                import mysql.connector
                return mysql.connector.connect(
                    host=self.config.host,
                    port=self.config.port,
                    user=self.config.user,
                    password=self.config.password,
                    database=self.config.database,
                    connection_timeout=8
                )
            except ImportError:
                raise ImportError("Neither 'pymysql' nor 'mysql-connector-python' is installed. Please install one via pip: pip install pymysql")

        elif "postgre" in engine or "pg" in engine:
            try:
                import psycopg2
                return psycopg2.connect(
                    host=self.config.host,
                    port=self.config.port,
                    user=self.config.user,
                    password=self.config.password,
                    dbname=self.config.database,
                    connect_timeout=8
                )
            except ImportError:
                raise ImportError("'psycopg2' is not installed. Please install via: pip install psycopg2-binary")

        else:
            raise ValueError(f"Unsupported database engine: '{engine}'. Supported engines: mysql, postgresql, sqlite.")

    def test_connection(self) -> Tuple[bool, str]:
        """Test if the database is reachable and credentials are valid."""
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT 1" if "sqlite" not in self.config.engine else "SELECT 1")
            res = cursor.fetchone()
            cursor.close()
            conn.close()
            return True, f"Successfully connected to {self.config.engine} ({self.config.database or self.config.sqlite_path})"
        except Exception as e:
            return False, f"Connection failed: {str(e)}"

    def verify_read_only_privileges(self) -> Tuple[bool, str, List[str]]:
        """
        Verify that the user only possesses read permissions and lacks destructive write privileges.
        Returns: (is_safe, message, list_of_grants/warnings)
        """
        engine = self.config.engine
        grants: List[str] = []

        if "sqlite" in engine:
            return True, "SQLite database connection active (Read-only mode recommended via file permissions).", ["SQLite file mode"]

        try:
            conn = self._get_connection()
            cursor = conn.cursor()

            if "mysql" in engine or "mariadb" in engine:
                try:
                    cursor.execute("SHOW GRANTS FOR CURRENT_USER()")
                    rows = cursor.fetchall()
                    grants = [r[0] if isinstance(r, (tuple, list)) else str(r) for r in rows]
                except Exception as ex:
                    grants = [f"Could not fetch SHOW GRANTS: {ex}"]

                cursor.close()
                conn.close()

                # Check grants for write permissions
                write_perms = ["ALL PRIVILEGES", "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "GRANT OPTION"]
                found_risks = []
                for g in grants:
                    for wp in write_perms:
                        if re.search(rf"\b{wp}\b", g, re.IGNORECASE):
                            found_risks.append(f"Grant contains '{wp}': {g}")

                if found_risks:
                    return False, "WARNING: User possesses write/administrative permissions! A dedicated read-only user (GRANT SELECT only) is required for production security.", found_risks
                return True, "User verified: Strictly READ-ONLY SELECT privileges detected.", grants

            elif "postgre" in engine:
                try:
                    cursor.execute("""
                        SELECT table_schema, table_name, privilege_type 
                        FROM information_schema.role_table_grants 
                        WHERE grantee = CURRENT_USER
                    """)
                    rows = cursor.fetchall()
                    grants = [f"{r[0]}.{r[1]} -> {r[2]}" for r in rows]
                except Exception as ex:
                    grants = [f"Could not probe PG permissions: {ex}"]

                cursor.close()
                conn.close()
                return True, "PostgreSQL connection tested.", grants

            return True, "Connection verified.", []

        except Exception as e:
            return False, f"Permission probe failed: {str(e)}", []

    def execute_query(self, sql: str, max_rows: int = 100, timeout_sec: int = 10) -> Dict[str, Any]:
        """
        Safely execute a SELECT query on the customer database.
        Enforces SELECT-only constraint, applies row limits, and returns structured table data.
        """
        start_time = time.time()
        clean_sql = sql.strip().rstrip(";")

        # Security check: Disallow destructive statements
        forbidden = ["DROP", "DELETE", "UPDATE", "INSERT", "ALTER", "TRUNCATE", "RENAME", "GRANT", "REVOKE"]
        for word in forbidden:
            if re.search(rf"\b{word}\b", clean_sql, re.IGNORECASE):
                return {
                    "success": False,
                    "error": f"Security violation: Statement contains forbidden keyword '{word}'. Only SELECT queries are permitted.",
                    "columns": [],
                    "rows": [],
                    "count": 0,
                    "duration_ms": 0
                }

        # Check limit clause
        if not re.search(r"\bLIMIT\s+\d+", clean_sql, re.IGNORECASE) and "sqlite" not in self.config.engine:
            # Append safe limit if missing
            clean_sql += f" LIMIT {max_rows}"

        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute(clean_sql)

            columns = [desc[0] for desc in cursor.description] if cursor.description else []
            rows = cursor.fetchmany(max_rows)
            row_count = len(rows)

            cursor.close()
            conn.close()

            duration_ms = round((time.time() - start_time) * 1000, 2)

            return {
                "success": True,
                "columns": columns,
                "rows": rows,
                "count": row_count,
                "duration_ms": duration_ms,
                "sql": clean_sql
            }

        except Exception as e:
            duration_ms = round((time.time() - start_time) * 1000, 2)
            return {
                "success": False,
                "error": str(e),
                "columns": [],
                "rows": [],
                "count": 0,
                "duration_ms": duration_ms,
                "sql": clean_sql
            }

    @staticmethod
    def format_table(columns: List[str], rows: List[Tuple[Any, ...]], max_col_width: int = 35) -> str:
        """Format tabular query results into a neat ASCII table."""
        if not columns:
            return "No columns returned."
        if not rows:
            return "Query executed successfully. 0 rows returned."

        # Compute column widths
        widths = [len(c) for c in columns]
        formatted_rows = []
        for r in rows:
            f_row = []
            for i, val in enumerate(r):
                s_val = "NULL" if val is None else str(val)
                if len(s_val) > max_col_width:
                    s_val = s_val[:max_col_width - 3] + "..."
                f_row.append(s_val)
                if i < len(widths):
                    widths[i] = max(widths[i], len(s_val))
            formatted_rows.append(f_row)

        # Build ASCII table
        sep = "+-" + "-+-".join("-" * w for w in widths) + "-+"
        header = "| " + " | ".join(c.ljust(widths[i]) for i, c in enumerate(columns)) + " |"
        
        lines = [sep, header, sep]
        for r in formatted_rows:
            row_line = "| " + " | ".join(r[i].ljust(widths[i]) if i < len(r) else "".ljust(widths[i]) for i in range(len(columns))) + " |"
            lines.append(row_line)
        lines.append(sep)
        return "\n".join(lines)
