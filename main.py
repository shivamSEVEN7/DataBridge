import streamlit as st
import pandas as pd
import re

from dotenv import load_dotenv

import duckdb
from app.database.duckdb_manager import DuckDBManager
from app.services.file_service import FileService
from app.workflow import workflow

load_dotenv()

st.set_page_config(
    page_title="DataBridge",
    page_icon="📊",
    layout="wide"
)

# ============================================================
# UI THEME (styling only, no logic)
# ============================================================
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap');

    :root {
        --qu-accent: #0e7c86;
        --qu-accent-soft: rgba(14, 124, 134, 0.10);
        --qu-border: rgba(128, 128, 128, 0.25);
        --qu-muted: rgba(128, 128, 128, 0.95);
    }

    html, body, .stMarkdown, .stTextInput input, .stButton > button, .stFormSubmitButton > button,
    label, p, h1, h2, h3, h4 {
        font-family: 'IBM Plex Sans', system-ui, sans-serif;
    }
    /* Keep Streamlit's icon font intact so icons don't show as text */
    [data-testid="stIconMaterial"], .material-symbols-rounded, span[class*="material"] {
        font-family: 'Material Symbols Rounded', 'Material Icons' !important;
    }
    code, pre, .qu-table-name {
        font-family: 'IBM Plex Mono', ui-monospace, monospace !important;
    }

    /* Page spacing */
    .block-container { padding-top: 2.2rem; padding-bottom: 4rem; max-width: 1200px; }
    header[data-testid="stHeader"] { background: transparent; }

    /* Brand header */
    .qu-brand { display: flex; align-items: baseline; gap: 0.9rem; margin-bottom: 0.2rem; }
    .qu-brand h1 { font-size: 2.3rem; font-weight: 600; letter-spacing: -0.02em; margin: 0; padding: 0; }
    .qu-brand span { color: var(--qu-muted); font-size: 1.05rem; }
    .qu-rule { height: 3px; width: 56px; background: var(--qu-accent); border-radius: 2px; margin: 0.6rem 0 1.6rem 0; }

    /* Sidebar */
    section[data-testid="stSidebar"] { border-right: 1px solid var(--qu-border); }
    section[data-testid="stSidebar"] h2 { font-size: 1.1rem; font-weight: 600; }
    .qu-table-name { font-size: 0.9rem; font-weight: 500; color: var(--qu-accent); word-break: break-all; }
    .qu-file-name { font-size: 0.78rem; color: var(--qu-muted); word-break: break-all; }
    .qu-status { display: inline-block; padding: 0.15rem 0.65rem; border-radius: 999px; font-size: 0.78rem;
                 border: 1px solid var(--qu-border); color: var(--qu-muted); }
    .qu-status.ready { border-color: var(--qu-accent); color: var(--qu-accent); background: var(--qu-accent-soft); }

    /* Section headings */
    h2, h3 { letter-spacing: -0.01em; font-weight: 600; }

    /* Buttons */
    .stButton > button, .stFormSubmitButton > button { border-radius: 8px; font-weight: 500; }
    .stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
        background: var(--qu-accent); border-color: var(--qu-accent); color: #fff;
    }
    .stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover {
        filter: brightness(1.08); border-color: var(--qu-accent);
    }

    /* Question box */
    div[data-testid="stForm"] { border: 1px solid var(--qu-border); border-radius: 12px; padding: 1rem 1rem 0.6rem 1rem; }
    div[data-testid="stForm"] input { font-size: 1.05rem; }

    /* Metrics */
    div[data-testid="stMetric"] { border: 1px solid var(--qu-border); border-radius: 10px; padding: 0.7rem 1rem; }
    div[data-testid="stMetricLabel"] { color: var(--qu-muted); }

    /* Tabs (dataframes are left unstyled so their scrolling grid renders correctly) */
    button[data-baseweb="tab"] { font-weight: 500; }

    /* Fix tab panel overflow - Streamlit tabs can clip content */
    [data-baseweb="tab-panel"] { overflow: visible !important; }
    [data-baseweb="tab-panel"] > div { overflow: visible !important; }

    /* Ensure scrollable content in tabs */
    .stTabs [data-baseweb="tab-panel"] { overflow: visible !important; max-height: none !important; }

    /* Empty state steps */
    .qu-step { border: 1px solid var(--qu-border); border-radius: 10px; padding: 1rem 1.1rem; height: 100%; }
    .qu-step b { display: block; margin-bottom: 0.25rem; }
    .qu-step p { margin: 0; color: var(--qu-muted); font-size: 0.92rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="qu-brand"><h1>DataBridge</h1><span>Ask. Query. Discover.</span></div>
    <div class="qu-rule"></div>
    """,
    unsafe_allow_html=True,
)

# --- Session state initialization ---
if "file_entries" not in st.session_state:
    st.session_state.file_entries = []
if "show_uploader" not in st.session_state:
    st.session_state.show_uploader = True
if "db_connection" not in st.session_state:
    st.session_state.db_connection = duckdb.connect(":memory:")
if "data_loaded" not in st.session_state:
    st.session_state.data_loaded = False
if "schema" not in st.session_state:
    st.session_state.schema = ""
if "previews" not in st.session_state:
    st.session_state.previews = {}

def sanitize_name(name: str, existing: set) -> str:
    """Convert to valid SQL table name, avoid collisions."""
    name = re.sub(r'\.[^.]+$', '', name)
    name = re.sub(r'[^a-zA-Z0-9_]', '_', name)
    if name and not name[0].isalpha():
        name = 't_' + name
    name = name.lower()
    original = name
    counter = 1
    while name in existing:
        name = f"{original}_{counter}"
        counter += 1
    return name


def load_data():
    """Load all uploaded files into DuckDB and store schema/previews."""
    service = FileService(st.session_state.db_connection)
    result = service.process_files(st.session_state.file_entries)

    schema_df = result["schema"]
    previews = result["previews"]

    if not schema_df.empty:
        schema_lines = []
        for table_name, group in schema_df.groupby("table_name"):
            cols = ", ".join(
                f"{row.column_name} ({row.column_type})"
                for _, row in group.iterrows()
            )
            schema_lines.append(f"Table: {table_name}\n  Columns: {cols}")
        schema = "\n\n".join(schema_lines)
    else:
        schema = "No tables loaded."

    st.session_state.schema = schema
    st.session_state.previews = previews
    st.session_state.data_loaded = True


# ============================================================
# SIDEBAR: Data Sources
# ============================================================
with st.sidebar:
    st.header("📁 Data Sources")

    # Status pill
    if st.session_state.data_loaded:
        st.markdown('<span class="qu-status ready">● Data loaded</span>', unsafe_allow_html=True)
    elif st.session_state.file_entries:
        st.markdown('<span class="qu-status">○ Ready to load</span>', unsafe_allow_html=True)
    else:
        st.markdown('<span class="qu-status">○ No files yet</span>', unsafe_allow_html=True)
    st.write("")

    # File list
    if st.session_state.file_entries:
        for i, entry in enumerate(st.session_state.file_entries):
            with st.container(border=True):
                col1, col2 = st.columns([4, 1])
                with col1:
                    st.markdown(f'<div class="qu-table-name">{entry["table_name"]}</div>', unsafe_allow_html=True)
                    st.markdown(f'<div class="qu-file-name">{entry["file"].name}</div>', unsafe_allow_html=True)
                with col2:
                    if st.button("🗑", key=f"remove_{i}", help="Remove file"):
                        st.session_state.file_entries.pop(i)
                        st.session_state.data_loaded = False
                        st.rerun()
    else:
        st.caption("Add a CSV file to begin.")

    # Add file
    if not st.session_state.show_uploader:
        if st.button("➕ Add File", width="stretch"):
            st.session_state.show_uploader = True
            st.rerun()

    if st.session_state.show_uploader:
        with st.expander("Add File (CSV or Excel)", expanded=True):
            new_file = st.file_uploader("Choose file", type=["csv", "xlsx", "xls"], key="sidebar_uploader")

            if new_file:
                existing = {e["table_name"] for e in st.session_state.file_entries}
                file_ext = new_file.name.lower().split(".")[-1]

                if file_ext in ("xlsx", "xls"):
                    # Excel: per-sheet table name inputs
                    new_file.seek(0)
                    xls = pd.ExcelFile(new_file)
                    sheet_names = xls.sheet_names
                    new_file.seek(0)

                    st.caption(f"Found {len(sheet_names)} sheet(s)")

                    selected_sheets = st.multiselect(
                        "Sheets to load",
                        options=sheet_names,
                        default=sheet_names,
                        key="sheet_selector"
                    )

                    sheet_entries = []
                    if selected_sheets:
                        st.markdown("**Table names per sheet:**")
                        for sheet in selected_sheets:
                            # Suggested name: filename_sheetname
                            base = sanitize_name(new_file.name, existing)
                            suggested = sanitize_name(f"{base}_{sheet}", existing)
                            col1, col2 = st.columns([2, 3])
                            with col1:
                                st.text(f"📄 {sheet}")
                            with col2:
                                custom = st.text_input(
                                    f"Table name for '{sheet}'",
                                    value=suggested,
                                    key=f"sheet_name_{sheet}",
                                    label_visibility="collapsed"
                                )
                            sheet_entries.append({"sheet": sheet, "table_name": custom.strip() or suggested})
                            existing.add(custom.strip() or suggested)

                    sheets_data = sheet_entries if sheet_entries else None

                else:
                    # CSV: single table name
                    suggested_name = sanitize_name(new_file.name, existing)
                    custom_name = st.text_input("Table name (optional)", value=suggested_name, placeholder="Auto from filename")
                    sheets_data = None
                    final_name = custom_name.strip() or suggested_name

                col_add, col_cancel = st.columns(2)
                with col_add:
                    if st.button("Add", disabled=new_file is None, width="stretch"):
                        if file_ext in ("xlsx", "xls") and sheets_data:
                            # Add each sheet as separate entry
                            for se in sheets_data:
                                entry = {
                                    "file": new_file,
                                    "table_name": se["table_name"],
                                    "sheets": [se["sheet"]]
                                }
                                st.session_state.file_entries.append(entry)
                        else:
                            entry = {"file": new_file, "table_name": final_name}
                            st.session_state.file_entries.append(entry)
                        st.session_state.show_uploader = False
                        st.rerun()
                with col_cancel:
                    if st.button("Cancel", width="stretch"):
                        st.session_state.show_uploader = False
                        st.rerun()

    # Load data button
    if st.session_state.file_entries and not st.session_state.data_loaded:
        if st.button("📥 Load Data", width="stretch", type="primary"):
            with st.spinner("Loading data..."):
                load_data()
            st.success("Data loaded!")
            st.rerun()

    # Clear all
    if st.session_state.data_loaded:
        st.divider()
        if st.button("🗑 Clear All", width="stretch"):
            st.session_state.file_entries = []
            st.session_state.data_loaded = False
            st.session_state.schema = ""
            st.session_state.previews = {}
            st.session_state.db_connection = duckdb.connect(":memory:")
            st.rerun()


# ============================================================
# MAIN AREA
# ============================================================

if not st.session_state.data_loaded:
    st.subheader("Get started")
    s1, s2, s3 = st.columns(3)
    with s1:
        st.markdown(
            '<div class="qu-step"><b>1. Add your files</b>'
            '<p>Use the sidebar to upload CSV or Excel files. Each sheet becomes a table.</p></div>',
            unsafe_allow_html=True,
        )
    with s2:
        st.markdown(
            '<div class="qu-step"><b>2. Load the data</b>'
            '<p>Click Load Data so DataBridge can read your tables and columns.</p></div>',
            unsafe_allow_html=True,
        )
    with s3:
        st.markdown(
            '<div class="qu-step"><b>3. Ask in plain English</b>'
            '<p>Type a question and get the SQL, the results and a short analysis.</p></div>',
            unsafe_allow_html=True,
        )

    # Show what files are ready to load
    if st.session_state.file_entries:
        st.write("")
        st.subheader("Files ready to load")
        for entry in st.session_state.file_entries:
            file_name = entry['file'].name
            sheets_info = ""
            if "sheets" in entry and entry["sheets"]:
                sheets_info = f" (sheets: {', '.join(entry['sheets'])})"
            elif entry.get("sheets") is not None:
                sheets_info = " (all sheets)"
            st.markdown(f"- **{entry['table_name']}** — `{file_name}`{sheets_info}")

else:
    # Overview metrics
    _previews = st.session_state.previews or {}
    _col_count = sum(len(getattr(p, "columns", [])) for p in _previews.values())
    m1, m2 = st.columns(2)
    m1.metric("Tables loaded", len(_previews))
    m2.metric("Total columns", _col_count)
    st.write("")

    # Show table previews
    if st.session_state.previews:
        with st.expander("📋 Table Previews", expanded=False):
            names = list(st.session_state.previews.keys())
            tabs = st.tabs(names)
            for tab, table_name in zip(tabs, names):
                with tab:
                    st.dataframe(st.session_state.previews[table_name], width="stretch")

    # Question input - use form for auto-clear on submit
    st.subheader("Ask a question")

    with st.form(key="question_form", clear_on_submit=True):
        question = st.text_input(
            "Your question",
            placeholder="e.g. Show the top 5 customers by total orders",
            label_visibility="collapsed"
        )
        col_submit, col_opt = st.columns([3, 1])
        with col_submit:
            submitted = st.form_submit_button("Ask", type="primary")
        with col_opt:
            explain_results = st.checkbox("Explain results", value=False, help="Generate natural language analysis (uses 1 extra LLM call)")

    if submitted and question.strip():
        # Invoke LangGraph workflow
        initial_state = {
            "question": question,
            "schema": st.session_state.schema,
            "relationships": "",
            "dialect": "duckdb",
            "generated_sql": "",
            "validated": False,
            "validation_error": None,
            "query_result": None,
            "execution_error": None,
            "retry_count": 0,
            "max_retries": 3,
            "analysis": None,
            "final_response": None,
            "llm_call_count": 0,
            "max_llm_calls": 10,
            "db_connection": st.session_state.db_connection,
            "explain_results": explain_results,
        }

        node_labels = {
            "schema_inspector": "🔍 Inspecting schema...",
            "sql_generator": "🤖 Generating SQL...",
            "sql_validator": "✅ Validating SQL...",
            "sql_executor": "⚡ Executing query...",
            "sql_corrector": "🔧 Correcting SQL...",
            "result_analyzer": "📊 Analyzing results...",
            "response_formatter": "📝 Formatting response...",
        }

        with st.status("Processing...", expanded=True) as status:
            final_state = None
            for chunk in workflow.stream(initial_state):
                for node_name, state in chunk.items():
                    if node_name in node_labels:
                        status.update(label=node_labels[node_name], state="running")
                    final_state = state
            status.update(label="✅ Complete!", state="complete")

        if final_state is None:
            final_state = {}
        response = final_state.get("final_response", {}) or {}

        # Store response in session state to persist across reruns
        st.session_state.last_response = {
            "sql": response.get("sql", ""),
            "results": response.get("results"),
            "analysis": response.get("analysis"),
            "error": response.get("error"),
            "retry_count": response.get("retry_count", 0),
            "llm_call_count": response.get("llm_call_count", 0),
            "question": question,
        }
        st.rerun()

    # Display last response (persists after form submit)
    if "last_response" in st.session_state and st.session_state.last_response:
        resp = st.session_state.last_response
        sql = resp.get("sql", "")
        results = resp.get("results")
        analysis = resp.get("analysis")
        error = resp.get("error")
        retry_count = resp.get("retry_count", 0)
        llm_call_count = resp.get("llm_call_count", 0)
        question = resp.get("question", "")

        if isinstance(results, list):
            results = pd.DataFrame(results)

        st.divider()

        # Show the question that was asked
        st.markdown(f"**Question:** {question}")

        # Execution metrics
        m1, m2, m3 = st.columns(3)
        with m1:
            st.metric("Retries", retry_count)
        with m2:
            st.metric("LLM Calls", llm_call_count)
        with m3:
            if hasattr(results, "shape"):
                st.metric("Rows Returned", f"{results.shape[0]:,}")

        if error:
            st.error(f"Error: {error}")
            if sql:
                with st.expander("Generated SQL", expanded=True):
                    st.code(sql, language="sql")
        elif results is not None:
            tab_names = ["Results", "Generated SQL"]
            if analysis:
                tab_names.append("Analysis")
            tabs = st.tabs(tab_names)

            with tabs[0]:
                if hasattr(results, "shape"):
                    st.caption(f"{results.shape[0]:,} rows × {results.shape[1]:,} columns")
                st.dataframe(results, width="stretch")

            with tabs[1]:
                if sql:
                    st.code(sql, language="sql")
                else:
                    st.caption("No SQL was returned.")

            if analysis:
                with tabs[2]:
                    st.markdown(analysis)
        else:
            if sql:
                with st.expander("Generated SQL", expanded=True):
                    st.code(sql, language="sql")
            st.warning("No results returned.")