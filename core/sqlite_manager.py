"""
SQLite Manager — Manages in-memory SQLite databases for spreadsheet data.
Simplified single-session version with auto data profiling.
"""

import re
import sqlite3
import traceback
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

from core.excel_utils import (
    deduplicate_columns,
    detect_merged_header_rows,
    find_header_row,
    flatten_multiindex_columns,
)


def _clean_dataframe_unicode(df: pd.DataFrame) -> pd.DataFrame:
    """Strip non-breaking spaces, zero-width chars, and other unicode whitespace."""
    for col in df.columns:
        if df[col].dtype == object or str(df[col].dtype) == "string":
            df[col] = df[col].apply(
                lambda x: (
                    re.sub(r"[\u00a0\u200b\u200c\u200d\ufeff\xa0]+", " ", str(x))
                    .replace("\n", " ")
                    .strip()
                    if isinstance(x, str) and str(x) != "nan"
                    else x
                )
            )
    return df


class SQLiteManager:
    """
    Manages a single in-memory SQLite database for the application session.
    Stores all uploaded spreadsheet data as queryable SQL tables.
    """

    _connection: Optional[sqlite3.Connection] = None
    _table_registry: Dict[str, List[str]] = {}   # doc_id -> [table_names]
    _data_profile: Optional[str] = None           # Cached data profile text

    @classmethod
    def get_connection(cls) -> sqlite3.Connection:
        """Get or create the in-memory SQLite connection."""
        if cls._connection is None:
            cls._connection = sqlite3.connect(":memory:", check_same_thread=False)
            cls._connection.execute("PRAGMA journal_mode=WAL;")
            cls._table_registry = {}
            cls._data_profile = None
        return cls._connection

    @classmethod
    def clear(cls):
        """Close and reset the SQLite connection."""
        if cls._connection is not None:
            try:
                cls._connection.close()
            except Exception:
                pass
            cls._connection = None
        cls._table_registry = {}
        cls._data_profile = None

    @classmethod
    def _sanitize_table_name(cls, name: str) -> str:
        """Create a safe SQL table name."""
        sanitized = re.sub(r"[^a-zA-Z0-9_]", "_", str(name).strip())
        if sanitized and sanitized[0].isdigit():
            sanitized = f"t_{sanitized}"
        sanitized = re.sub(r"_+", "_", sanitized).strip("_")
        return sanitized.lower() or "unnamed_table"

    @classmethod
    def _sanitize_column_name(cls, name: str) -> str:
        """Create a safe SQL column name."""
        sanitized = re.sub(r"[^a-zA-Z0-9_]", "_", str(name).strip())
        if sanitized and sanitized[0].isdigit():
            sanitized = f"col_{sanitized}"
        sanitized = re.sub(r"_+", "_", sanitized).strip("_")
        return sanitized.lower() or "unnamed_col"

    @classmethod
    def load_spreadsheet(
        cls,
        doc_id: str,
        file_path: str,
        file_name: str,
    ) -> Dict[str, List[dict]]:
        """
        Load an Excel/CSV file into the SQLite database.
        Returns Dict mapping table_name -> list of column info dicts.
        """
        conn = cls.get_connection()
        ext = Path(file_path).suffix.lower()
        base_name = Path(file_name).stem

        tables_created = {}
        table_names = []

        try:
            if ext == ".csv":
                df = pd.read_csv(file_path)
                df = _clean_dataframe_unicode(df)
                df.columns = deduplicate_columns(
                    [cls._sanitize_column_name(c) for c in df.columns]
                )
                df = df.convert_dtypes()
                table_name = cls._sanitize_table_name(base_name)
                table_name = f"{table_name}_{doc_id}"

                df.to_sql(table_name, conn, index=False, if_exists="replace")
                tables_created[table_name] = cls._get_column_info(conn, table_name)
                table_names.append(table_name)

            elif ext in {".xls", ".xlsx"}:
                if ext == ".xlsx":
                    xls = pd.ExcelFile(file_path, engine="openpyxl")
                else:
                    xls = pd.ExcelFile(file_path, engine="xlrd")

                for sheet_name in xls.sheet_names:
                    header_idx, _ = find_header_row(file_path, sheet_name)

                    if ext == ".xlsx":
                        header_param = detect_merged_header_rows(
                            file_path, sheet_name, header_idx
                        )
                    else:
                        header_param = header_idx

                    df = pd.read_excel(xls, sheet_name=sheet_name, header=header_param)

                    if isinstance(header_param, list):
                        df = flatten_multiindex_columns(df)

                    df = _clean_dataframe_unicode(df)
                    df.columns = deduplicate_columns(
                        [cls._sanitize_column_name(c) for c in df.columns]
                    )
                    df = df.dropna(how="all")
                    df = df.convert_dtypes()

                    if len(xls.sheet_names) == 1:
                        table_name = cls._sanitize_table_name(base_name)
                    else:
                        table_name = cls._sanitize_table_name(
                            f"{base_name}_{sheet_name}"
                        )
                    table_name = f"{table_name}_{doc_id}"

                    df.to_sql(table_name, conn, index=False, if_exists="replace")
                    tables_created[table_name] = cls._get_column_info(conn, table_name)
                    table_names.append(table_name)

            cls._table_registry[doc_id] = table_names
            # Invalidate cached profile so it's regenerated next time
            cls._data_profile = None

        except Exception as e:
            print(f"[SQLiteManager] Error loading {file_name}: {e}")
            traceback.print_exc()

        return tables_created

    @classmethod
    def _get_column_info(cls, conn: sqlite3.Connection, table_name: str) -> List[dict]:
        """Get column information for a table."""
        cursor = conn.cursor()
        cursor.execute(f'PRAGMA table_info("{table_name}");')
        columns = cursor.fetchall()
        return [
            {
                "name": col[1],
                "type": col[2],
                "nullable": not col[3],
            }
            for col in columns
        ]

    @classmethod
    def get_schema(cls) -> Optional[str]:
        """
        Get a human-readable schema description for all tables.
        Returns None if no tables exist.
        """
        if cls._connection is None:
            return None

        conn = cls._connection
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = cursor.fetchall()

        if not tables:
            return None

        schema_parts = []
        for (table_name,) in tables:
            cursor.execute(f'PRAGMA table_info("{table_name}");')
            columns = cursor.fetchall()

            col_lines = []
            for col in columns:
                col_lines.append(f"  - {col[1]} ({col[2]})")

            try:
                cursor.execute(f'SELECT COUNT(*) FROM "{table_name}";')
                row_count = cursor.fetchone()[0]
            except Exception:
                row_count = "unknown"

            try:
                cursor.execute(f'SELECT * FROM "{table_name}" LIMIT 3;')
                sample_rows = cursor.fetchall()
                col_names = [col[1] for col in columns]
                sample_text = ""
                if sample_rows:
                    sample_lines = []
                    for row in sample_rows:
                        row_dict = dict(zip(col_names, row))
                        sample_lines.append(f"    {row_dict}")
                    sample_text = f"\n  Sample rows:\n" + "\n".join(sample_lines)
            except Exception:
                sample_text = ""

            schema_parts.append(
                f"Table: {table_name}\n"
                f"  Rows: {row_count}\n"
                f"  Columns:\n" + "\n".join(col_lines) + sample_text
            )

        return "\n\n".join(schema_parts)

    @classmethod
    def get_profile(cls) -> Optional[str]:
        """
        Generate a lightweight data profile with statistics for all tables.
        Computed once and cached until new data is loaded.
        """
        if cls._connection is None:
            return None

        if cls._data_profile is not None:
            return cls._data_profile

        conn = cls._connection
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = cursor.fetchall()

        if not tables:
            return None

        profile_parts = []
        for (table_name,) in tables:
            try:
                df = pd.read_sql_query(f'SELECT * FROM "{table_name}"', conn)
                lines = [f"### Table: {table_name}"]
                lines.append(f"- **Rows**: {len(df)}")
                lines.append(f"- **Columns**: {len(df.columns)}")

                for col in df.columns:
                    col_type = str(df[col].dtype)
                    null_count = int(df[col].isna().sum())
                    unique_count = int(df[col].nunique())
                    line = f"  - `{col}` ({col_type}): {unique_count} unique, {null_count} nulls"

                    # Add numeric stats if applicable
                    if pd.api.types.is_numeric_dtype(df[col]):
                        try:
                            stats = df[col].describe()
                            line += f", min={stats.get('min', 'N/A')}, max={stats.get('max', 'N/A')}, mean={stats.get('mean', 'N/A'):.2f}"
                        except Exception:
                            pass

                    lines.append(line)

                profile_parts.append("\n".join(lines))
            except Exception as e:
                profile_parts.append(f"### Table: {table_name}\n- Error profiling: {e}")

        cls._data_profile = "\n\n".join(profile_parts)
        return cls._data_profile

    @classmethod
    def execute_query(cls, query: str) -> Dict:
        """
        Execute a SQL query. Only SELECT queries are allowed for safety.
        Returns Dict with 'success', 'data' or 'error', and 'row_count'.
        """
        if cls._connection is None:
            return {
                "success": False,
                "error": "No spreadsheet data loaded.",
                "data": None,
                "row_count": 0,
            }

        conn = cls._connection

        # Security: only allow SELECT statements
        normalized = query.strip().upper()
        if not normalized.startswith("SELECT"):
            return {
                "success": False,
                "error": "Only SELECT queries are allowed.",
                "data": None,
                "row_count": 0,
            }

        # Block dangerous keywords
        dangerous = ["DROP", "DELETE", "INSERT", "UPDATE", "ALTER", "CREATE", "ATTACH"]
        for keyword in dangerous:
            if re.search(rf"\b{keyword}\b", normalized):
                return {
                    "success": False,
                    "error": f"Query contains disallowed keyword: {keyword}",
                    "data": None,
                    "row_count": 0,
                }

        try:
            df = pd.read_sql_query(query, conn)
            max_rows = 500
            truncated = len(df) > max_rows
            result_df = df.head(max_rows) if truncated else df
            result_text = result_df.to_markdown(index=False)

            return {
                "success": True,
                "data": result_text,
                "row_count": len(df),
                "truncated": truncated,
                "columns": list(df.columns),
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"SQL Error: {str(e)}",
                "data": None,
                "row_count": 0,
            }

    @classmethod
    def has_data(cls) -> bool:
        """Check if there's any spreadsheet data loaded."""
        if cls._connection is None:
            return False
        try:
            cursor = cls._connection.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
            return len(cursor.fetchall()) > 0
        except Exception:
            return False

    @classmethod
    def get_table_summary(cls) -> List[dict]:
        """Get summary info about all loaded tables for the frontend."""
        if cls._connection is None:
            return []

        conn = cls._connection
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = cursor.fetchall()

        summaries = []
        for (table_name,) in tables:
            cursor.execute(f'PRAGMA table_info("{table_name}");')
            columns = cursor.fetchall()
            try:
                cursor.execute(f'SELECT COUNT(*) FROM "{table_name}";')
                row_count = cursor.fetchone()[0]
            except Exception:
                row_count = 0

            summaries.append({
                "table_name": table_name,
                "columns": [{"name": c[1], "type": c[2]} for c in columns],
                "row_count": row_count,
            })

        return summaries
