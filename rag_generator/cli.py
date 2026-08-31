"""
Command Line Interface for DataChat RAG Context Generator & DB Onboarding.
"""

import os
import sys
import argparse
import getpass
import json
from typing import Optional

from .env_manager import load_env, get_env, save_env_batch, set_env_variable
from .ddl_parser import DDLParser, parse_ddl_file
from .drawio_parser import DrawioParser, parse_drawio_file
from .schema_merger import SchemaMerger, SchemaContext
from .prompt_builder import PromptBuilder
from .llm_client import GroqLLMClient
from .pdf_generator import PDFGenerator
from .db_manager import DatabaseManager, DatabaseConfig


def setup_db_wizard():
    """Interactive wizard to configure the read-only database user and .env settings."""
    print("\n" + "=" * 60)
    print(" 🛠️  DataChat Database & Read-Only User Onboarding Wizard")
    print("=" * 60)

    # 1. Choose Engine
    default_engine = get_env("DB_ENGINE", "mysql")
    print(f"\n1. Select Database Engine [mysql / postgresql / sqlite] (Current: {default_engine}):")
    engine_input = input(f"   Engine [{default_engine}]: ").strip().lower()
    engine = engine_input or default_engine

    # 2. Database Name
    default_db = get_env("DB_NAME", "")
    print(f"\n2. Database Name (Current: {default_db or 'Not Set'}):")
    db_name_input = input(f"   Database Name [{default_db}]: ").strip()
    db_name = db_name_input or default_db

    # Show Read-Only Creation SQL
    print("\n" + "-" * 60)
    print(" 📋 STEP 1: CREATE READ-ONLY USER IN YOUR DATABASE")
    print(" Run the following SQL statement in your database console:")
    print("-" * 60)
    read_only_sql = DatabaseManager.get_read_only_user_sql(engine=engine, db_name=db_name or "your_database")
    print(read_only_sql)
    print("-" * 60)

    # 3. Connection details
    default_host = get_env("DB_HOST", "localhost")
    default_port = get_env("DB_PORT", "3306" if engine == "mysql" else "5432")
    default_user = get_env("DB_USER", "datachat_readonly")

    print("\n3. Enter Connection Credentials for the Read-Only User:")
    host = input(f"   Host [{default_host}]: ").strip() or default_host
    port = input(f"   Port [{default_port}]: ").strip() or default_port
    user = input(f"   Username [{default_user}]: ").strip() or default_user
    
    current_pass = get_env("DB_PASSWORD", "")
    pass_prompt = "   Password (leave blank to keep current): " if current_pass else "   Password: "
    pwd = getpass.getpass(pass_prompt).strip()
    password = pwd if pwd else current_pass

    # 4. Groq API Key
    current_groq = get_env("GROQ_API_KEY", "")
    groq_masked = f"{current_groq[:8]}...{current_groq[-4:]}" if current_groq and len(current_groq) > 12 else ("Set" if current_groq else "Not Set")
    groq_prompt = f"4. Groq API Key (Current: {groq_masked}):\n   Groq API Key: "
    groq_input = input(groq_prompt).strip()
    groq_key = groq_input if groq_input else current_groq

    # Save to .env
    updates = {
        "DB_ENGINE": engine,
        "DB_HOST": host,
        "DB_PORT": port,
        "DB_NAME": db_name,
        "DB_USER": user,
        "DB_PASSWORD": password,
    }
    if groq_key:
        updates["GROQ_API_KEY"] = groq_key

    env_path = save_env_batch(updates)
    print(f"\n✅ Settings successfully saved to {env_path}")

    # Test connection & probe permissions
    print("\n🔍 Testing database connection and verifying read-only privileges...")
    cfg = DatabaseConfig(
        engine=engine,
        host=host,
        port=int(port),
        database=db_name,
        user=user,
        password=password
    )
    mgr = DatabaseManager(cfg)
    ok, msg = mgr.test_connection()
    if ok:
        print(f"✅ {msg}")
        is_safe, perm_msg, grants = mgr.verify_read_only_privileges()
        if is_safe:
            print(f"🔒 {perm_msg}")
        else:
            print(f"⚠️  {perm_msg}")
            for g in grants:
                print(f"    - {g}")
    else:
        print(f"❌ {msg}")


def handle_test_query(query: str):
    """Execute a query and render tabular output."""
    load_env()
    mgr = DatabaseManager()
    print(f"\nExecuting Query:\n  {query}\n")
    res = mgr.execute_query(query)
    if res["success"]:
        print(f"⏱️  Duration: {res['duration_ms']}ms | Rows: {res['count']}")
        print(DatabaseManager.format_table(res["columns"], res["rows"]))
    else:
        print(f"❌ Query execution failed: {res['error']}")


def generate_rag(args):
    """Main pipeline to parse DDL + Draw.io and generate RAG Markdown and PDF."""
    load_env()

    # 1. Parse DDL
    ddl_tables = {}
    if args.ddl:
        if not os.path.exists(args.ddl):
            print(f"❌ Error: DDL file not found at '{args.ddl}'")
            sys.exit(1)
        print(f"📖 Parsing SQL DDL from: {args.ddl} ...")
        ddl_tables = parse_ddl_file(args.ddl)
        print(f"   Found {len(ddl_tables)} tables: {', '.join(ddl_tables.keys())}")
    else:
        print("⚠️  No DDL file specified. Provide --ddl <path>.")

    # 2. Parse Draw.io ERD
    drawio_entities = {}
    drawio_relationships = []
    if args.drawio:
        if not os.path.exists(args.drawio):
            print(f"❌ Error: Draw.io ERD file not found at '{args.drawio}'")
            sys.exit(1)
        print(f"📊 Parsing Draw.io ER Diagram from: {args.drawio} ...")
        drawio_entities, drawio_relationships = parse_drawio_file(args.drawio)
        print(f"   Extracted {len(drawio_entities)} visual entities and {len(drawio_relationships)} relationships.")

    if not ddl_tables and not drawio_entities:
        print("❌ Error: No schema or ERD provided. Please provide at least --ddl or --drawio.")
        sys.exit(1)

    # 3. Merge Schema & ERD
    db_name = args.db_name or (list(ddl_tables.keys())[0] if ddl_tables else "database")
    context = SchemaMerger.merge(
        ddl_tables=ddl_tables,
        drawio_entities=drawio_entities,
        drawio_relationships=drawio_relationships,
        db_name=db_name,
        engine=args.engine,
        domain=args.domain,
        time_range=args.time_range,
        approx_size=args.size
    )

    print("\n🔗 Consolidated Schema & Relationships:")
    print(f"   Database: {context.db_name} ({context.engine.upper()}) | Domain: {context.domain}")
    print(f"   Total Tables: {len(context.tables)}")
    for rel in context.relationships:
        print(f"   - {rel['from_table']} ──► {rel['to_table']} ({rel['condition']})")

    # 4. Build Prompt
    print("\n🧠 Constructing RAG Meta-Prompt (generic_prompt.md specifications)...")
    system_prompt = PromptBuilder.SYSTEM_PROMPT
    user_prompt = PromptBuilder.build_user_prompt(context)

    # 5. Call LLM
    print(f"🚀 Generating RAG Context via Groq LLM ({args.model or 'llama-3.3-70b-versatile'})...")
    llm = GroqLLMClient(api_key=args.api_key, model=args.model)
    try:
        rag_markdown = llm.generate(system_prompt, user_prompt)
    except Exception as e:
        print(f"❌ Error during LLM generation: {str(e)}")
        sys.exit(1)

    # 6. Save Outputs
    os.makedirs(args.output_dir, exist_ok=True)
    base_name = f"{context.db_name.lower()}_rag_context"
    md_path = os.path.join(args.output_dir, f"{base_name}.md")
    pdf_path = os.path.join(args.output_dir, f"{base_name}.pdf")

    with open(md_path, "w", encoding="utf-8") as f:
        f.write(rag_markdown)
    print(f"\n✅ Generated RAG Markdown: {md_path} ({len(rag_markdown)} bytes)")

    if not args.no_pdf:
        print("📄 Rendering high-quality PDF...")
        actual_pdf = PDFGenerator.generate_pdf(rag_markdown, pdf_path, title=f"{context.db_name.title()} RAG Context")
        print(f"✅ Generated PDF Document: {actual_pdf}")

    # Optional: Save JSON Knowledge Pack
    if args.json_pack:
        json_pack_path = os.path.join(args.output_dir, f"{context.db_name.lower()}_knowledge_pack.json")
        with open(json_pack_path, "w", encoding="utf-8") as f:
            json.dump(context.to_dict(), f, indent=2)
        print(f"📦 Exported Knowledge Pack: {json_pack_path}")

    print("\n🎉 RAG generation complete!")


def main():
    parser = argparse.ArgumentParser(
        description="DataChat: Schema & ERD to RAG Context Generator + DB Manager",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    subparsers = parser.add_subparsers(dest="command", help="Subcommand to execute")

    # Generate Command
    gen_parser = subparsers.add_parser("generate", help="Generate RAG Context (.md / .pdf) from DDL & Draw.io")
    gen_parser.add_argument("--ddl", type=str, help="Path to SQL DDL file (.sql)")
    gen_parser.add_argument("--drawio", "--erd", dest="drawio", type=str, help="Path to Draw.io ERD file (.drawio / .xml)")
    gen_parser.add_argument("--db-name", type=str, default="olist", help="Database name (default: olist)")
    gen_parser.add_argument("--engine", type=str, default="mysql", choices=["mysql", "postgresql", "sqlite", "sqlserver", "bigquery"], help="SQL Engine Dialect (default: mysql)")
    gen_parser.add_argument("--domain", type=str, default="e-commerce", help="Business domain (default: e-commerce)")
    gen_parser.add_argument("--time-range", type=str, default="2017-2018 historical", help="Data time window")
    gen_parser.add_argument("--size", type=str, default="100K rows", help="Approximate database size")
    gen_parser.add_argument("--output-dir", type=str, default="./output", help="Output directory for .md and .pdf")
    gen_parser.add_argument("--api-key", type=str, help="Groq API key override")
    gen_parser.add_argument("--model", type=str, help="Groq model (default: llama-3.3-70b-versatile)")
    gen_parser.add_argument("--no-pdf", action="store_true", help="Skip PDF rendering")
    gen_parser.add_argument("--json-pack", action="store_true", help="Export structured JSON knowledge pack")

    # DB Setup Wizard
    subparsers.add_parser("db-setup", help="Interactive wizard to configure read-only DB user and .env")

    # Test Query Command
    query_parser = subparsers.add_parser("test-query", help="Execute a read-only test query on the database")
    query_parser.add_argument("--query", "-q", type=str, required=True, help="SQL SELECT query to execute")

    # Parse args
    args = parser.parse_args()

    if args.command == "db-setup":
        setup_db_wizard()
    elif args.command == "test-query":
        handle_test_query(args.query)
    elif args.command == "generate" or (not args.command and len(sys.argv) > 1 and sys.argv[1].startswith("-")):
        # If run directly with flags without subcommand
        if not args.command:
            args = gen_parser.parse_args(sys.argv[1:])
        generate_rag(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
