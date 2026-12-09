"""LangGraph workflow for DataBridge."""

from langgraph.graph import StateGraph, START, END

from app.state import QueryState
from app.nodes import (
    schema_inspector,
    sql_generator,
    sql_validator,
    sql_executor,
    sql_corrector,
    result_analyzer,
    response_formatter,
)
from app.routers import (
    validation_router,
    execution_router,
    retry_router,
)


def build_workflow(max_retries: int = 3):
    """Build and compile the LangGraph workflow."""
    graph = StateGraph(QueryState)

    # Add nodes
    graph.add_node("schema_inspector", schema_inspector)
    graph.add_node("sql_generator", sql_generator)
    graph.add_node("sql_validator", sql_validator)
    graph.add_node("sql_executor", sql_executor)
    graph.add_node("sql_corrector", sql_corrector)
    graph.add_node("result_analyzer", result_analyzer)
    graph.add_node("response_formatter", response_formatter)

    # Entry point
    graph.add_edge(START, "schema_inspector")

    # Sequential edges
    graph.add_edge("schema_inspector", "sql_generator")
    graph.add_edge("sql_generator", "sql_validator")

    # Validation router: validated -> executor, invalid with retries -> corrector, invalid no retries -> formatter, unanswerable -> formatter
    graph.add_conditional_edges(
        "sql_validator",
        validation_router,
        {
            "valid": "sql_executor",
            "retry": "sql_corrector",
            "max_reached": "response_formatter",
            "unanswerable": "response_formatter",
        },
    )

    # Execution router: success -> analyzer or skip to formatter, failure -> corrector
    graph.add_conditional_edges(
        "sql_executor",
        execution_router,
        {
            "success": "result_analyzer",
            "skip_analysis": "response_formatter",
            "failure": "sql_corrector",
        },
    )

    # Corrector goes back to validator (retry loop)
    graph.add_edge("sql_corrector", "sql_validator")

    # Analyzer to formatter to end
    graph.add_edge("result_analyzer", "response_formatter")
    graph.add_edge("response_formatter", END)

    # Retry logic is handled by validation_router checking retry_count
    # The validation_router will route to END if retries exhausted

    return graph.compile()  # No checkpointer for now


# Default compiled workflow
workflow = build_workflow()