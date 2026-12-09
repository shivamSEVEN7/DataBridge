# DataBridge

Natural language querying for CSV and Excel data. Upload files, ask questions, get answers.

## What it does

Drop CSV or Excel files into the UI, type a question in plain English, and DataBridge will:
- Load each file (or sheet) as a separate table in an in-memory DuckDB database
- Generate SQL from your question
- Execute the query and show results
- Explain what the data means (optional)


## Features

- **Multiple files** — CSV and Excel (.xlsx, .xls) supported
- **Multi-sheet Excel** — pick which sheets to load, name each table individually
- **Joins across tables** — ask questions that combine data from multiple files/sheets
- **Self-correcting SQL** — if a query fails, it automatically retries with fixes (up to 3x)
- **Schema-aware validation** — catches invalid tables/columns before execution
- **Per-session isolation** — each browser tab gets its own database
- **Progress tracking** — see each step as it happens
- **Optional analysis** — toggle natural-language explanation to save LLM calls
- **Smart unanswerable detection** — instantly tells you when data doesn't exist

## Screenshots
### Home Page
![Home](screenshots/home.png)

### Files loaded
![Files loaded](screenshots/files%20loaded.png)

### Table preview
![Table preview](screenshots/table%20preview.png)

### Excel multi-sheet upload
![Excel multi-sheet upload](screenshots/Excel%20Sheet%20Uploaded%20with%20multiple%20sheets.png)

### Query results
![Query results](screenshots/Query%20Executed%20Result%20Displayed.png)

### Generated SQL
![Generated SQL](screenshots/Generated%20Sql.png)

## Quick start

```bash
# Install dependencies
uv sync

# Run the app
uv run streamlit run main.py
```

Then open http://localhost:8501 in your browser.

## Configuration

Create a `.env` file with your Google API key:

```env
GEMINI_API_KEY=your_key_here
```

## Project structure

```
queryup/
├── main.py                 # Streamlit UI
├── app/
│   ├── state.py            # LangGraph state definition
│   ├── workflow.py         # Graph compilation
│   ├── nodes.py            # Graph nodes (7 steps)
│   ├── routers.py          # Conditional routing
│   ├── agents/             # LLM agents
│   │   ├── sql_generator.py
│   │   ├── sql_corrector.py
│   │   └── result_analyzer.py
│   ├── database/
│   │   └── duckdb_manager.py
│   └── services/
│       └── file_service.py
├── pyproject.toml
└── uv.lock
```

## How it works

1. **Schema Inspector** — reads table schemas from DuckDB
2. **SQL Generator** — converts your question to SQL
3. **SQL Validator** — checks syntax, safety (SELECT-only), and schema validity (tables/columns exist)
4. **SQL Executor** — runs the query
5. **SQL Corrector** — fixes errors and retries (up to 3 times)
6. **Result Analyzer** — writes a plain-English summary (optional)
7. **Response Formatter** — packages everything for the UI

The graph uses LangGraph with conditional edges for validation, execution, and retry routing.

## Requirements

- Python 3.13+
- Google Gemini API key
- Dependencies in `pyproject.toml` (managed by uv)