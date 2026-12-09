import duckdb
import pandas as pd
import re


class DuckDBManager:

    def __init__(self, connection: duckdb.DuckDBPyConnection = None):
        self.connection = connection or duckdb.connect(":memory:")

    def load_dataframe(self, df: pd.DataFrame, table_name: str):
        """Load a DataFrame as a named table."""
        safe_name = self._sanitize_table_name(table_name)
        self.connection.register("temp_data", df)

        self.connection.execute(f"""
            CREATE OR REPLACE TABLE "{safe_name}" AS
            SELECT * FROM temp_data
        """)

        self.connection.unregister("temp_data")

    def get_schema(self, table_name: str = None):
        """Get schema for a specific table or all tables."""
        if table_name:
            safe_name = self._sanitize_table_name(table_name)
            return self.connection.execute(
                f'DESCRIBE "{safe_name}"'
            ).fetchdf()

        # Get all tables
        tables = self.connection.execute("SHOW TABLES").fetchdf()
        if tables.empty:
            return pd.DataFrame(columns=["table_name", "column_name", "column_type", "null", "key", "default"])

        schemas = []
        for _, row in tables.iterrows():
            tname = row["name"]
            schema = self.connection.execute(f'DESCRIBE "{tname}"').fetchdf()
            schema.insert(0, "table_name", tname)
            schemas.append(schema)

        return pd.concat(schemas, ignore_index=True) if schemas else pd.DataFrame()

    def get_preview(self, table_name: str, limit=5):
        """Get preview for a specific table."""
        safe_name = self._sanitize_table_name(table_name)
        return self.connection.execute(
            f'SELECT * FROM "{safe_name}" LIMIT {limit}'
        ).fetchdf()

    def get_all_previews(self, limit=5):
        """Get previews for all tables."""
        tables = self.connection.execute("SHOW TABLES").fetchdf()
        previews = {}
        for _, row in tables.iterrows():
            tname = row["name"]
            previews[tname] = self.get_preview(tname, limit)
        return previews

    def execute_query(self, sql: str):
        return self.connection.execute(sql).fetchdf()

    @staticmethod
    def _sanitize_table_name(name: str, existing_names: set = None) -> str:
        """Convert filename to valid SQL table name, avoiding collisions."""
        # Remove extension
        name = re.sub(r'\.[^.]+$', '', name)
        # Replace non-alphanumeric with underscore
        name = re.sub(r'[^a-zA-Z0-9_]', '_', name)
        # Ensure starts with letter
        if name and not name[0].isalpha():
            name = 't_' + name
        # Lowercase
        name = name.lower()

        # Handle collisions
        if existing_names:
            original = name
            counter = 1
            while name in existing_names:
                name = f"{original}_{counter}"
                counter += 1

        return name