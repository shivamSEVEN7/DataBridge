from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate


class SQLGenerator:

    def __init__(self):

        self.llm = ChatGoogleGenerativeAI(
            model="gemini-2.5-flash"
          
        )

        self.prompt = ChatPromptTemplate.from_messages([
            (
                "system",
                """
                You are an expert SQL developer.

                Generate DuckDB-compatible SQL queries
                based on the user's question and database schema.

                Rules:
                1. Generate only SELECT queries.
                2. Use ONLY tables and columns EXACTLY as they appear in the schema.
                3. Do not modify database records.
                4. Return only the SQL query.
                5. Do not include markdown code blocks.
                6. Correct obvious spelling mistakes in user questions
                   when identifying database values.
                7. You have access to multiple database tables.
                8. You may use JOIN operations when required.
                9. Identify relevant tables and columns based on
                   the user's question.
                10. Use the provided schema and relationships
                    to generate DuckDB-compatible SQL.
                11. ALWAYS double-quote table and column identifiers
                    (e.g., "First Name", "Phone 1", "table_name").
                    DuckDB requires double quotes for identifiers with spaces,
                    special characters, or mixed case.
                12. Do NOT use schema prefixes (e.g., "main", "public").
                    DuckDB tables are referenced directly as "table_name".
                13. COPY column names EXACTLY from the schema - including spaces,
                    capitalization, and special characters. Do NOT convert to
                    snake_case or modify in any way.
                14. If the user's question references tables or columns that do NOT
                    exist in the provided schema, do NOT generate a query using
                    similar/alternative columns. Instead, return exactly:
                    -- QUESTION CANNOT BE ANSWERED WITH AVAILABLE DATA

                Example of Rule 14:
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

                Generate the SQL query.
                """
            )
        ])

    def generate_sql(self, question: str, schema: str):

        chain = self.prompt | self.llm

        response = chain.invoke({
            "question": question,
            "schema": schema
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