"""Shared LangGraph state for DataBridge workflow."""

from typing import TypedDict, Optional, Any


class QueryState(TypedDict):
    """State passed between LangGraph nodes."""

    # Input
    question: str
    schema: str
    relationships: Optional[str]
    dialect: str

    # SQL Generation / Validation
    generated_sql: str
    validated: bool
    validation_error: Optional[str]

    # Execution
    query_result: Optional[Any]
    execution_error: Optional[str]

    # Retry Management
    retry_count: int
    max_retries: int

    # Safety: LLM call tracking
    llm_call_count: int
    max_llm_calls: int

    # Database connection (per-session)
    db_connection: Any

    # Options
    explain_results: bool

    # Output
    analysis: Optional[str]
    final_response: Optional[str]