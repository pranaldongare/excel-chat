"""
Upload Route — Handles Excel/CSV file uploads.
POST /api/upload — Saves file, loads into SQLite, returns table metadata.
"""

import uuid
from pathlib import Path

import aiofiles
from fastapi import APIRouter, File, UploadFile

from core.sqlite_manager import SQLiteManager

router = APIRouter(prefix="/api", tags=["upload"])

BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = BASE_DIR / "data" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {".xlsx", ".xls", ".csv"}


@router.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    """
    Upload an Excel/CSV file and load it into the SQL database.
    Returns table metadata (names, columns, row counts).
    """
    # Validate file extension
    file_ext = Path(file.filename).suffix.lower()
    if file_ext not in ALLOWED_EXTENSIONS:
        return {
            "success": False,
            "error": f"Unsupported file type '{file_ext}'. Allowed: {', '.join(ALLOWED_EXTENSIONS)}",
        }

    # Generate a unique doc ID
    doc_id = str(uuid.uuid4())[:7]

    # Save the file to disk
    file_path = UPLOAD_DIR / f"{doc_id}_{file.filename}"
    try:
        async with aiofiles.open(str(file_path), "wb") as f:
            content = await file.read()
            await f.write(content)
    except Exception as e:
        return {"success": False, "error": f"Failed to save file: {str(e)}"}

    # Load into SQLite
    try:
        tables_created = SQLiteManager.load_spreadsheet(
            doc_id=doc_id,
            file_path=str(file_path),
            file_name=file.filename,
        )
    except Exception as e:
        return {"success": False, "error": f"Failed to parse file: {str(e)}"}

    if not tables_created:
        return {"success": False, "error": "No tables could be created from the file."}

    # Get table summaries for the frontend
    table_summaries = SQLiteManager.get_table_summary()

    # Pre-compute the data profile
    SQLiteManager.get_profile()

    return {
        "success": True,
        "message": f"Successfully loaded '{file.filename}'",
        "file_name": file.filename,
        "doc_id": doc_id,
        "tables": table_summaries,
    }


@router.post("/clear")
async def clear_data():
    """Clear all loaded spreadsheet data."""
    SQLiteManager.clear()
    return {"success": True, "message": "All data cleared."}


@router.get("/status")
async def get_status():
    """Get current data status."""
    has_data = SQLiteManager.has_data()
    tables = SQLiteManager.get_table_summary() if has_data else []
    return {
        "has_data": has_data,
        "tables": tables,
    }
