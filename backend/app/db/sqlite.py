import json
import sqlite3
from contextlib import contextmanager
from typing import Iterator, Optional

from app.config import get_settings
from app.schemas.report import ReportSummary, ResearchReport, UploadedDocumentInfo


@contextmanager
def _get_conn() -> Iterator[sqlite3.Connection]:
    settings = get_settings()
    conn = sqlite3.connect(settings.sqlite_db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    """Create SQLite tables if they do not exist."""
    with _get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY,
                query TEXT NOT NULL,
                company_name TEXT NOT NULL,
                ticker TEXT NOT NULL,
                sector TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                report_json TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                company_hint TEXT NOT NULL,
                ticker TEXT NOT NULL DEFAULT '',
                report_year TEXT NOT NULL DEFAULT '',
                page_count INTEGER NOT NULL DEFAULT 0,
                chunk_count INTEGER NOT NULL DEFAULT 0,
                uploaded_at TEXT NOT NULL,
                file_path TEXT NOT NULL
            )
            """
        )


def save_report(report: ResearchReport) -> None:
    """Persist a completed research report."""
    with _get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO reports (id, query, company_name, ticker, sector, created_at, report_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                report.id,
                report.query,
                report.company_name,
                report.ticker,
                report.sector,
                report.created_at,
                report.model_dump_json(),
            ),
        )


def list_reports(limit: int = 30) -> list[ReportSummary]:
    """List saved research reports ordered newest first."""
    with _get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, query, company_name, ticker, sector, created_at
            FROM reports
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [
            ReportSummary(
                id=row["id"],
                query=row["query"],
                company_name=row["company_name"],
                ticker=row["ticker"],
                sector=row["sector"],
                created_at=row["created_at"],
            )
            for row in rows
        ]


def get_report(report_id: str) -> Optional[ResearchReport]:
    """Retrieve a full saved research report by ID."""
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT report_json FROM reports WHERE id = ?",
            (report_id,),
        ).fetchone()
        if not row:
            return None
        return ResearchReport.model_validate(json.loads(row["report_json"]))


def delete_report(report_id: str) -> bool:
    """Delete a saved report by ID."""
    with _get_conn() as conn:
        cur = conn.execute("DELETE FROM reports WHERE id = ?", (report_id,))
        return cur.rowcount > 0


def save_document(doc: UploadedDocumentInfo, file_path: str) -> None:
    """Persist metadata for an uploaded annual/quarterly report."""
    with _get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO documents
            (id, filename, company_hint, ticker, report_year, page_count, chunk_count, uploaded_at, file_path)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                doc.id,
                doc.filename,
                doc.company_hint,
                doc.ticker,
                doc.report_year,
                doc.page_count,
                doc.chunk_count,
                doc.uploaded_at,
                file_path,
            ),
        )


def list_documents() -> list[UploadedDocumentInfo]:
    """List all indexed annual/quarterly report PDFs."""
    with _get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, filename, company_hint, ticker, report_year, page_count, chunk_count, uploaded_at
            FROM documents
            ORDER BY uploaded_at DESC
            """
        ).fetchall()
        return [
            UploadedDocumentInfo(
                id=row["id"],
                filename=row["filename"],
                company_hint=row["company_hint"],
                ticker=row["ticker"],
                report_year=row["report_year"],
                page_count=row["page_count"],
                chunk_count=row["chunk_count"],
                uploaded_at=row["uploaded_at"],
            )
            for row in rows
        ]
