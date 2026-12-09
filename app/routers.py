"""Conditional routing functions for DataBridge workflow."""

from app.state import QueryState


def validation_router(state: QueryState) -> str:
    """
    Router after SQL Validator.
    - If validated: proceed to executor ("valid")
    - If unanswerable question: skip retries, go to response formatter ("unanswerable")
    - If not validated but retries remain: go to corrector ("retry")
    - If not validated and retries exhausted: end with error ("max_reached")
    """
    if state.get("validated", False):
        return "valid"

    # Unanswerable question - skip retry loop entirely
    if state.get("unanswerable", False):
        return "unanswerable"

    # Check retry limit
    retry_count = state.get("retry_count", 0)
    max_retries = state.get("max_retries", 3)

    if retry_count >= max_retries:
        return "max_reached"

    return "retry"


def execution_router(state: QueryState) -> str:
    """
    Router after SQL Executor.
    - If execution successful and explain_results=True: proceed to result analyzer
    - If execution successful and explain_results=False: skip to response formatter
    - If execution failed: proceed to SQL corrector
    """
    if state.get("execution_error") is None:
        if state.get("explain_results", True):
            return "success"
        return "skip_analysis"
    return "failure"


def retry_router(state: QueryState) -> str:
    """
    Router after SQL Corrector (or could be used in validation_router).
    Determines if another retry should be attempted.
    """
    retry_count = state.get("retry_count", 0)
    max_retries = state.get("max_retries", 3)

    if retry_count < max_retries:
        return "retry"
    return "max_reached"