"""Result Analyzer agent - explains query results in natural language."""

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate


class ResultAnalyzer:

    def __init__(self):
        self.llm = ChatGoogleGenerativeAI(
            model="gemini-2.5-flash"
            # temperature not supported by gemini-2.5-flash
        )

        self.prompt = ChatPromptTemplate.from_messages([
            (
                "system",
                """
                You are a data analyst explaining query results to a non-technical user.

                You receive:
                1. The user's original question
                2. The SQL query that was executed
                3. The query results (as a table/markdown)

                Your task: Provide a clear, concise natural-language explanation.

                Rules:
                1. Answer the user's question directly.
                2. Use plain language - avoid SQL jargon.
                3. Highlight key numbers, trends, or insights.
                4. If results are empty, say so clearly.
                5. Keep it brief (2-4 sentences typically).
                6. Don't mention the SQL or technical details unless relevant.
                7. If there's an error, explain what went wrong in simple terms.
                """
            ),
            (
                "human",
                """
                User Question:
                {question}

                SQL Query:
                {sql}

                Query Results:
                {results}

                Provide a clear explanation.
                """
            )
        ])

    def analyze(self, question: str, sql: str, results) -> str:
        # Convert results to readable format
        if results is None:
            results_str = "No results (query failed or returned None)"
        elif hasattr(results, 'empty') and results.empty:
            results_str = "(empty result set)"
        elif hasattr(results, 'to_markdown'):
            results_str = results.to_markdown(index=False)
        elif hasattr(results, 'to_string'):
            results_str = results.to_string(index=False)
        else:
            results_str = str(results)

        chain = self.prompt | self.llm

        response = chain.invoke({
            "question": question,
            "sql": sql,
            "results": results_str
        })

        content = response.content

        if isinstance(content, str):
            return content.strip()
        elif isinstance(content, list):
            return "".join(
                block.get("text", "")
                for block in content
                if isinstance(block, dict)
            ).strip()
        else:
            raise ValueError("Unexpected LLM response format")