"""
Automated unit tests for rag_generator package.
"""

import os
import unittest
from rag_generator.ddl_parser import DDLParser, parse_ddl_file
from rag_generator.drawio_parser import DrawioParser, parse_drawio_file
from rag_generator.schema_merger import SchemaMerger
from rag_generator.prompt_builder import PromptBuilder
from rag_generator.db_manager import DatabaseManager, DatabaseConfig
from rag_generator.env_manager import save_env_batch, get_env, load_env
from rag_generator.pdf_generator import PDFGenerator


class TestRAGGenerator(unittest.TestCase):

    def setUp(self):
        self.ddl_path = "examples/olist/olist_ddl.sql"
        self.erd_path = "examples/olist/olist_erd.drawio"
        self.sqlite_db_path = "examples/olist/olist.db"

    def test_ddl_parser(self):
        tables = parse_ddl_file(self.ddl_path)
        self.assertIn("users", tables)
        self.assertIn("products", tables)
        self.assertIn("orders", tables)
        self.assertIn("order_items", tables)

        # Verify typo preservation
        prod_table = tables["products"]
        self.assertIsNotNone(prod_table.get_column("product_name_lenght"))
        self.assertIsNotNone(prod_table.get_column("product_description_lenght"))

        # Verify foreign keys
        orders_table = tables["orders"]
        self.assertEqual(len(orders_table.foreign_keys), 1)
        self.assertEqual(orders_table.foreign_keys[0]["to_table"], "users")

        items_table = tables["order_items"]
        self.assertEqual(len(items_table.foreign_keys), 2)

    def test_drawio_parser(self):
        entities, relationships = parse_drawio_file(self.erd_path)
        self.assertGreaterEqual(len(entities), 4)
        self.assertGreaterEqual(len(relationships), 3)

        entity_names = [e.name.lower() for e in entities.values()]
        self.assertIn("users", entity_names)
        self.assertIn("orders", entity_names)
        self.assertIn("order_items", entity_names)
        self.assertIn("products", entity_names)

    def test_schema_merger(self):
        tables = parse_ddl_file(self.ddl_path)
        entities, relationships = parse_drawio_file(self.erd_path)
        context = SchemaMerger.merge(
            ddl_tables=tables,
            drawio_entities=entities,
            drawio_relationships=relationships,
            db_name="olist",
            engine="mysql",
            domain="e-commerce"
        )
        self.assertEqual(context.db_name, "olist")
        self.assertEqual(len(context.tables), 4)
        self.assertGreaterEqual(len(context.relationships), 3)

    def test_prompt_builder(self):
        tables = parse_ddl_file(self.ddl_path)
        entities, relationships = parse_drawio_file(self.erd_path)
        context = SchemaMerger.merge(tables, entities, relationships, db_name="olist", engine="mysql")
        user_prompt = PromptBuilder.build_user_prompt(context)

        self.assertIn("1. Database Schema", user_prompt)
        self.assertIn("2. 🔗 Table Relationships", user_prompt)
        self.assertIn("3. 📐 Business Term Definitions", user_prompt)
        self.assertIn("4. 💡 Example Queries", user_prompt)
        self.assertIn("5. 🔒 Security & Generation Rules", user_prompt)
        self.assertIn("6. 🧩 Common Query Patterns", user_prompt)
        self.assertIn("7. 📊 Database Statistics", user_prompt)
        self.assertIn("8. 🚫 Common Mistakes to Avoid", user_prompt)
        self.assertIn("product_name_lenght", user_prompt)

    def test_read_only_user_sql(self):
        mysql_sql = DatabaseManager.get_read_only_user_sql("mysql", "test_db", "readonly_user", "Pass123!")
        self.assertIn("CREATE USER 'readonly_user'@'%'", mysql_sql)
        self.assertIn("GRANT SELECT ON `test_db`.*", mysql_sql)

        pg_sql = DatabaseManager.get_read_only_user_sql("postgresql", "test_db", "readonly_user", "Pass123!")
        self.assertIn("CREATE USER readonly_user", pg_sql)
        self.assertIn("GRANT SELECT ON ALL TABLES", pg_sql)

    def test_database_manager_sqlite(self):
        cfg = DatabaseConfig(engine="sqlite", sqlite_path=self.sqlite_db_path)
        db = DatabaseManager(cfg)

        ok, msg = db.test_connection()
        self.assertTrue(ok)

        # Test valid SELECT query
        res = db.execute_query("SELECT customer_id, customer_city, customer_state FROM users LIMIT 2")
        self.assertTrue(res["success"])
        self.assertEqual(res["count"], 2)
        self.assertEqual(len(res["columns"]), 3)

        # Verify formatting
        table_str = DatabaseManager.format_table(res["columns"], res["rows"])
        self.assertIn("customer_id", table_str)
        self.assertIn("sao paulo", table_str)

        # Test security violation blocking DROP / DELETE
        bad_res = db.execute_query("DROP TABLE users")
        self.assertFalse(bad_res["success"])
        self.assertIn("Security violation", bad_res["error"])

    def test_pdf_html_generator(self):
        sample_md = """# Test DB — RAG Context
Purpose: Test purpose.

## 1. Database Schema
| Column | Type | Key | Description |
| :--- | :--- | :--- | :--- |
| id | INT | PK | ID column |

```sql
SELECT 1;
```
"""
        html_out = PDFGenerator.markdown_to_html(sample_md)
        self.assertIn("<table", html_out)
        self.assertIn("<pre>", html_out)
        self.assertIn("Test DB — RAG Context", html_out)


if __name__ == "__main__":
    unittest.main()
