"""
Excel Utilities — Header detection, merged cells, and column deduplication.
Ported from D:\PRISM Code\core\parsers\excel_utils.py
"""

import re
from typing import List, Optional, Tuple, Union

import openpyxl
import pandas as pd


def detect_merged_header_rows(
    file_path: str, sheet_name: str, header_row_idx: int, max_scan_rows: int = 10
) -> Union[List[int], int]:
    """
    Detect if the sheet has multi-level headers caused by merged cells.
    Returns List[int] if multi-level headers detected, else int (header_row_idx).
    """
    try:
        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        if sheet_name not in wb.sheetnames:
            wb.close()
            return header_row_idx
        ws = wb[sheet_name]

        merged_in_header = []
        for merged_range in ws.merged_cells.ranges:
            header_row_1based = header_row_idx + 1
            if (
                merged_range.min_row <= header_row_1based + 1
                and merged_range.min_row >= max(1, header_row_1based - 1)
            ):
                col_span = merged_range.max_col - merged_range.min_col + 1
                if col_span > 1:
                    merged_in_header.append(merged_range)

        wb.close()

        if not merged_in_header:
            return header_row_idx

        parent_rows = set()
        for mr in merged_in_header:
            parent_rows.add(mr.min_row)

        parent_row_0based = min(parent_rows) - 1
        child_row_0based = parent_row_0based + 1

        if child_row_0based < max_scan_rows:
            return [parent_row_0based, child_row_0based]

        return header_row_idx

    except Exception as e:
        print(f"Error detecting merged headers for sheet {sheet_name}: {e}")
        return header_row_idx


def flatten_multiindex_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Flatten MultiIndex columns into single-level names."""
    if not isinstance(df.columns, pd.MultiIndex):
        return df

    new_columns = []
    for col_tuple in df.columns:
        parts = []
        for part in col_tuple:
            part_str = str(part).strip()
            if (
                part_str
                and part_str.lower() != "nan"
                and not part_str.startswith("Unnamed")
            ):
                parts.append(part_str)
        if parts:
            new_columns.append("_".join(parts))
        else:
            new_columns.append(f"Column_{len(new_columns)}")

    df.columns = new_columns
    return df


def deduplicate_columns(columns: List[str]) -> List[str]:
    """Append _2, _3, etc. to duplicate column names."""
    seen = {}
    result = []
    for col in columns:
        col_lower = col.lower()
        if col_lower in seen:
            seen[col_lower] += 1
            result.append(f"{col}_{seen[col_lower]}")
        else:
            seen[col_lower] = 1
            result.append(col)
    return result


def find_header_row(
    file_path: str, sheet_name: str, max_scan_rows: int = 20
) -> Tuple[int, Optional[str]]:
    """
    Heuristic to find the header row index and extract pre-header context.
    Returns (header_index, context_text).
    """
    try:
        df_preview = pd.read_excel(
            file_path,
            sheet_name=sheet_name,
            header=None,
            nrows=max_scan_rows,
            engine="openpyxl",
        )
    except Exception as e:
        print(f"Error reading preview for sheet {sheet_name}: {e}")
        return 0, None

    best_score = -1
    best_row_idx = 0

    for idx, row in df_preview.iterrows():
        row_values = [
            str(val).strip() for val in row if pd.notna(val) and str(val).strip() != ""
        ]

        if not row_values:
            continue

        non_empty_count = len(row_values)
        unique_count = len(set(row_values))

        string_ratio = (
            sum(1 for v in row_values if not v.replace(".", "", 1).isdigit())
            / non_empty_count
            if non_empty_count
            else 0
        )
        uniqueness_score = unique_count / non_empty_count if non_empty_count else 0
        fullness_score = non_empty_count / len(df_preview.columns)

        score = (string_ratio * 0.4) + (uniqueness_score * 0.3) + (fullness_score * 0.3)

        if non_empty_count < 2:
            score *= 0.1

        if score > best_score:
            best_score = score
            best_row_idx = idx

    if best_score < 0.3:
        best_row_idx = 0

    context_lines = []
    if best_row_idx > 0:
        pre_header_df = df_preview.iloc[:best_row_idx]
        for _, row in pre_header_df.iterrows():
            text_row = " ".join(
                [
                    str(val).strip()
                    for val in row
                    if pd.notna(val) and str(val).strip() != ""
                ]
            )
            if text_row:
                context_lines.append(text_row)

    context_text = "\n".join(context_lines) if context_lines else None
    return best_row_idx, context_text
