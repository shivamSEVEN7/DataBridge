"""LangGraph nodes for DataBridge workflow."""

import sqlglot
from sqlglot import exp

from app.state import QueryState

# Lazy initialization to avoid requiring API key at import time
_sql_generator = None
_sql_corrector = None
_result_analyzer = None


def _get_sql_generator():
    global _sql_generator
    if _sql_generator is None:
        from app.agents.sql_generator import SQLGenerator
        _sql_generator = SQLGenerator()
    return _sql_generator


def _get_sql_corrector():
    global _sql_corrector
    if _sql_corrector is None:
        from app.agents.sql_corrector import SQLCorrector
        _sql_corrector = SQLCorrector()
    return _sql_corrector


def _get_result_analyzer():
    global _result_analyzer
    if _result_analyzer is None:
        from app.agents.result_analyzer import ResultAnalyzer
        _result_analyzer = ResultAnalyzer()
    return _result_analyzer


def schema_inspector(state: QueryState) -> QueryState:
    """
    Node 1: Schema Inspector
    Normalizes schema format and extracts relationship hints.
    Schema and relationships are passed in from Streamlit.
    """
    # Ensure dialect is set
    if not state.get("dialect"):
        state["dialect"] = "duckdb"
    return state


def sql_generator(state: QueryState) -> QueryState:
    """
    Node 2: SQL Generator (LLM Agent)
    Generates SQL from the user's question and database context.
    """
    # Safety: check LLM call limit
    llm_calls = state.get("llm_call_count", 0)
    max_calls = state.get("max_llm_calls", 10)
    if llm_calls >= max_calls:
        state["generated_sql"] = ""
        state["validation_error"] = f"LLM call limit exceeded ({max_calls})"
        state["validated"] = False
        return state

    question = state["question"]
    schema = state["schema"]
    relationships = state.get("relationships", "")

    # Enhance schema with relationships if available
    enhanced_schema = schema
    if relationships:
        enhanced_schema = f"{schema}\n\nRelationships:\n{relationships}"

    try:
        sql = _get_sql_generator().generate_sql(question=question, schema=enhanced_schema)
        state["generated_sql"] = sql
        state["llm_call_count"] = llm_calls + 1
    except Exception as e:
        state["generated_sql"] = ""
        state["validation_error"] = f"SQL generation failed: {e}"
        state["validated"] = False

    return state


def _parse_schema(schema_str: str) -> dict:
    """Parse the schema string into {table: set(columns)} dict."""
    schema = {}
    current_table = None
    for line in schema_str.splitlines():
        line = line.strip()
        if line.startswith("Table:"):
            current_table = line.replace("Table:", "").strip()
            schema[current_table.lower()] = set()
        elif line.startswith("Columns:") and current_table:
            cols_part = line.replace("Columns:", "").strip()
            # Format: "col1 (TYPE), col2 (TYPE), ..."
            for col_def in cols_part.split(","):
                col_name = col_def.strip().split("(")[0].strip()
                if col_name:
                    schema[current_table.lower()].add(col_name)
    return schema


def _extract_table_column_refs(statement) -> tuple[set, list]:
    """Extract table names and (table, column) pairs from a parsed SELECT statement."""
    tables = set()
    columns = []  # list of (table_name_or_None, column_name)

    # Build alias map: alias -> real table name
    alias_map = {}
    for table in statement.find_all(exp.Table):
        real_name = table.name.lower()
        tables.add(real_name)
        if table.alias:
            alias_map[table.alias.lower()] = real_name

    for column in statement.find_all(exp.Column):
        col_name = column.name
        table_prefix = column.table.lower() if column.table else None

        # Resolve alias
        if table_prefix and table_prefix in alias_map:
            table_prefix = alias_map[table_prefix]

        columns.append((table_prefix, col_name))

    return tables, columns


def _validate_schema_references(tables: set, columns: list, schema: dict) -> list:
    """Validate extracted references against schema. Returns list of error strings."""
    errors = []

    # Check tables exist
    for t in tables:
        if t not in schema:
            errors.append(f"Table '{t}' does not exist in schema")

    # Check columns exist
    for table, col in columns:
        if table:
            # Qualified column: table.column
            if table in schema:
                if col not in schema[table]:
                    errors.append(f"Column '{col}' does not exist in table '{table}' (available: {', '.join(sorted(schema[table]))})")
            else:
                # Table might be unknown (already caught above), skip
                pass
        else:
            # Unqualified column: search all tables
            matches = [t for t, cols in schema.items() if col in cols]
            if not matches:
                errors.append(f"Column '{col}' not found in any table")
            elif len(matches) > 1:
                errors.append(f"Column '{col}' is ambiguous (exists in: {', '.join(matches)})")

    return errors


def sql_validator(state: QueryState) -> QueryState:
    """
    Node 3: SQL Validator (Python)
    Checks that the generated query follows the read-only SQL policy.
    Uses sqlglot to parse and validate.
    """
    sql = state.get("generated_sql", "").strip()

    if not sql:
        state["validated"] = False
        state["validation_error"] = "Empty SQL query"
        return state

    # Check for special "cannot answer" signal from SQL Generator (case-insensitive, flexible whitespace)
    if "question cannot be answered with available data" in sql.upper().replace("\n", " ").replace("\r", " "):
        state["validated"] = False
        state["validation_error"] = "QUESTION_CANNOT_BE_ANSWERED"
        state["unanswerable"] = True
        return state

    try:
        # Parse with DuckDB dialect
        parsed = sqlglot.parse(sql, dialect="duckdb")

        if not parsed:
            state["validated"] = False
            state["validation_error"] = "Failed to parse SQL"
            return state

        # Check for multiple statements
        if len(parsed) > 1:
            state["validated"] = False
            state["validation_error"] = "Multiple statements not allowed"
            return state

        statement = parsed[0]

        # Must be a SELECT statement
        if not isinstance(statement, exp.Select):
            state["validated"] = False
            state["validation_error"] = "Only SELECT queries are allowed"
            return state

        # Check for forbidden operations
        forbidden_types = (
            exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop,
            exp.Alter, exp.TruncateTable, exp.Grant, exp.Revoke,
            exp.Transaction, exp.Commit, exp.Rollback,
        )
        for node in statement.walk():
            if isinstance(node, forbidden_types):
                state["validated"] = False
                state["validation_error"] = f"Forbidden operation: {type(node).__name__}"
                return state

        # ===== SCHEMA-AWARE VALIDATION =====
        schema_str = state.get("schema", "")
        if schema_str and schema_str != "No tables loaded.":
            schema = _parse_schema(schema_str)
            tables, columns = _extract_table_column_refs(statement)
            schema_errors = _validate_schema_references(tables, columns, schema)
            if schema_errors:
                state["validated"] = False
                state["validation_error"] = "; ".join(schema_errors)
                state["unanswerable"] = False
                return state

        # All checks passed
        state["validated"] = True
        state["validation_error"] = None
        state["unanswerable"] = False

    except sqlglot.ParseError as e:
        state["validated"] = False
        state["validation_error"] = f"SQL parse error: {e}"
        state["unanswerable"] = False
    except Exception as e:
        state["validated"] = False
        state["validation_error"] = f"Validation error: {e}"
        state["unanswerable"] = False

    return state


def sql_executor(state: QueryState) -> QueryState:
    """
    Node 4: SQL Executor (Python)
    Executes an approved query through the database adapter.
    """
    sql = state.get("generated_sql", "").strip()

    if not sql:
        state["execution_error"] = "No SQL to execute"
        return state

    if not state.get("validated", False):
        state["execution_error"] = "Query not validated"
        return state

    # Get connection from state (per-session)
    db_connection = state.get("db_connection")
    if db_connection is None:
        state["execution_error"] = "No database connection in state"
        return state

    try:
        from app.database.duckdb_manager import DuckDBManager
        db = DuckDBManager(db_connection)
        result_df = db.execute_query(sql)
        # Convert DataFrame to list of dicts for serialization (checkpointer compatibility)
        state["query_result"] = result_df.to_dict(orient="records") if hasattr(result_df, "to_dict") else result_df
        state["execution_error"] = None
    except Exception as e:
        state["query_result"] = None
        state["execution_error"] = str(e)

    return state


def sql_corrector(state: QueryState) -> QueryState:
    """
    Node 5: SQL Corrector (LLM Agent)
    Uses the original question, schema, previous SQL, and database error
    to produce a corrected query.
    """
    # Increment retry counter
    state["retry_count"] = state.get("retry_count", 0) + 1

    # Safety: check LLM call limit
    llm_calls = state.get("llm_call_count", 0)
    max_calls = state.get("max_llm_calls", 10)
    if llm_calls >= max_calls:
        state["generated_sql"] = ""
        state["validation_error"] = f"LLM call limit exceeded ({max_calls})"
        state["validated"] = False
        return state

    question = state["question"]
    schema = state["schema"]
    relationships = state.get("relationships", "")
    failed_sql = state.get("generated_sql", "")
    error = state.get("execution_error") or state.get("validation_error")

    # Enhance schema with relationships
    enhanced_schema = schema
    if relationships:
        enhanced_schema = f"{schema}\n\nRelationships:\n{relationships}"

    try:
        corrected_sql = _get_sql_corrector().correct_sql(
            question=question,
            schema=enhanced_schema,
            failed_sql=failed_sql,
            error=error
        )
        state["generated_sql"] = corrected_sql
        state["llm_call_count"] = llm_calls + 1
        # Clear previous errors so validator re-evaluates fresh
        state["validation_error"] = None
        state["execution_error"] = None
    except Exception as e:
        state["generated_sql"] = ""
        state["validation_error"] = f"SQL correction failed: {e}"
        state["validated"] = False

    return state


def result_analyzer(state: QueryState) -> QueryState:
    """
    Node 6: Result Analyzer (LLM Agent)
    Interprets the successful query results and produces a natural-language explanation.
    """
    # Safety: check LLM call limit
    llm_calls = state.get("llm_call_count", 0)
    max_calls = state.get("max_llm_calls", 10)
    if llm_calls >= max_calls:
        state["analysis"] = "LLM call limit exceeded"
        return state

    question = state["question"]
    sql = state.get("generated_sql", "")
    results = state.get("query_result")

    # Convert list of dicts to DataFrame-like object for analyzer
    if isinstance(results, list):
        import pandas as pd
        results = pd.DataFrame(results)

    try:
        analysis = _get_result_analyzer().analyze(
            question=question,
            sql=sql,
            results=results
        )
        state["analysis"] = analysis
        state["llm_call_count"] = llm_calls + 1
    except Exception as e:
        state["analysis"] = f"Analysis failed: {e}"

    return state


def response_formatter(state: QueryState) -> QueryState:
    """
    Node 7: Response Formatter (Python)
    Packages the SQL, results, and explanation for the Streamlit interface.
    """
    # Handle unanswerable question case
    if state.get("unanswerable", False):
        state["final_response"] = {
            "sql": None,
            "results": None,
            "analysis": None,
            "error": "This question cannot be answered with the available data. The required tables or columns do not exist in your uploaded files.",
            "retry_count": state.get("retry_count", 0),
            "llm_call_count": state.get("llm_call_count", 0),
        }
        return state

    state["final_response"] = {
        "sql": state.get("generated_sql", ""),
        "results": state.get("query_result"),
        "analysis": state.get("analysis"),
        "error": state.get("execution_error") or state.get("validation_error"),
        "retry_count": state.get("retry_count", 0),
        "llm_call_count": state.get("llm_call_count", 0),
    }
    return state