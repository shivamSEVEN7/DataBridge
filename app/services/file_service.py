"""File processing service - handles CSV and Excel files with multi-sheet support."""

import pandas as pd

from app.database.duckdb_manager import DuckDBManager


class FileService:

    def __init__(self, db_connection=None):
        self.db = DuckDBManager(db_connection)

    def process_files(self, file_entries):
        """
        Process multiple files (CSV or Excel) with sheet selection.

        Args:
            file_entries: List of dicts with keys:
                - "file": uploaded file object
                - "table_name": table name for this entry
                - "sheets": list with single sheet name (for Excel) or None (for CSV)

        Returns:
            dict with combined schema and previews for all tables
        """
        if not file_entries:
            return {"schema": pd.DataFrame(), "previews": {}}

        used_names = set()

        for entry in file_entries:
            uploaded_file = entry["file"]
            table_name = entry["table_name"]
            sheets = entry.get("sheets")

            # Determine file type
            file_ext = uploaded_file.name.lower().split(".")[-1]

            if file_ext in ("xlsx", "xls") and sheets:
                # Excel with specific sheet - table_name is already per-sheet
                for sheet_name in sheets:
                    df = pd.read_excel(uploaded_file, sheet_name=sheet_name)
                    # Use provided table_name, sanitize only for collisions
                    final_name = self.db._sanitize_table_name(table_name, used_names)
                    used_names.add(final_name)
                    self.db.load_dataframe(df, final_name)
            else:
                # CSV or Excel without sheet selection
                df = pd.read_csv(uploaded_file) if file_ext not in ("xlsx", "xls") else pd.read_excel(uploaded_file)
                final_name = self.db._sanitize_table_name(table_name, used_names)
                used_names.add(final_name)
                self.db.load_dataframe(df, final_name)

        return {
            "schema": self.db.get_schema(),
            "previews": self.db.get_all_previews()
        }