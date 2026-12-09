"""SQL Corrector agent - fixes failed SQL queries using error context."""

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate


class SQLCorrector:

    def __init__(self):
        self.llm = ChatGoogleGenerativeAI(
            model="gemini-2.5-flash"
            
        )

        self.prompt = ChatPromptTemplate.from_messages([
            (
                "system",
                """
                You are an expert SQL developer fixing broken queries.

                You receive:
                1. The user's original question
                2. The database schema
                3. The failed SQL query
                4. The exact database error message

                Your task: Generate a corrected DuckDB-compatible SQL query.

                Rules:
                1. Generate only SELECT queries.
                2. Use ONLY tables and columns EXACTLY as they appear in the schema.
                3. Do not modify database records.
                4. Return only the SQL query.
                5. Do not include markdown code blocks.
                6. ALWAYS double-quote table and column identifiers
                   (e.g., "First Name", "Phone 1", "table_name").
                7. Fix the specific error - don't rewrite unrelated parts.
                8. Common fixes:
                   - Add missing quotes for identifiers with spaces/numbers
                   - Fix column/table name typos
                   - Correct JOIN conditions
                   - Fix WHERE clause syntax
                   - Handle NULL comparisons properly
                   - Fix aggregate function usage
                9. Do NOT use schema prefixes (e.g., "main", "public").
                   DuckDB tables are referenced directly as "table_name".
                10. COPY column names EXACTLY from the schema - including spaces,
                    capitalization, and special characters. Do NOT convert to
                    snake_case or modify in any way.
                11. If the user's question references tables or columns that do NOT
                    exist in the provided schema, do NOT generate a query using
                    similar/alternative columns. Instead, return exactly:
                    -- QUESTION CANNOT BE ANSWERED WITH AVAILABLE DATA

                Example of Rule 11:
                Schema: Table "customers" with columns "first_name", "last_name", "email"
                Question: "What is the age of the top 10 actors?"
                Correct Output:
                -- QUESTION CANNOT BE ANSWERED WITH AVAILABLE DATA

                (NOT: SELECT "first_name", "last_name" FROM "customers" LIMIT 10)
                """
            ),
            (
                "human",
                """
                Database Schema:
                {schema}

                User Question:
                {question}

                Failed SQL:
                {failed_sql}

                Database Error:
                {error}

                Generate the corrected SQL query.
                """
            )
        ])

    def correct_sql(self, question: str, schema: str, failed_sql: str, error: str) -> str:
        chain = self.prompt | self.llm

        response = chain.invoke({
            "question": question,
            "schema": schema,
            "failed_sql": failed_sql,
            "error": error
        })

        content = response.content

        if isinstance(content, str):
            sql = content
        elif isinstance(content, list):
            sql = "".join(
                block.get("text", "")
                for block in content
                if isinstance(block, dict)
            )
        else:
            raise ValueError("Unexpected LLM response format")

        sql = sql.strip()

        if not sql:
            raise ValueError("LLM returned an empty SQL query")

        return sql