import re
from dataclasses import dataclass
from pathlib import Path
import pymupdf
import pdfplumber


@dataclass
class DocumentChunk:
    chunk_id: str
    text: str
    page_number: int
    section_hint: str
    source_type: str
    title: str


SECTION_PATTERNS = [
    ("Risk Factors", re.compile(r"\brisk\s+factors?\b|\bkey\s+risks?\b", re.IGNORECASE)),
    ("MD&A / Performance", re.compile(r"\bmanagement.?s\s+discussion\b|\bfinancial\s+review\b|\bperformance\b", re.IGNORECASE)),
    ("Financial Statements", re.compile(r"\bbalance\s+sheet\b|\bincome\s+statement\b|\bstatement\s+of\s+profit\b|\bcash\s+flow\b", re.IGNORECASE)),
    ("Strategy & Outlook", re.compile(r"\boutlook\b|\bgrowth\s+strateg|\bfuture\s+plans?\b|\bopportunities\b", re.IGNORECASE)),
    ("Debt & Liquidity", re.compile(r"\bborrowings?\b|\bdebt\b|\bliquidity\b|\bcapital\s+structure\b", re.IGNORECASE)),
]


def detect_section_hint(text: str) -> str:
    """Infer a coarse financial report section label from chunk text."""
    for label, pattern in SECTION_PATTERNS:
        if pattern.search(text):
            return label
    return "General Report Content"


def chunk_text(text: str, chunk_size: int = 1100, overlap: int = 180) -> list[str]:
    """Split text into overlapping chunks along paragraph/sentence boundaries."""
    cleaned = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    while start < len(cleaned):
        end = min(start + chunk_size, len(cleaned))
        if end < len(cleaned):
            newline_pos = cleaned.rfind("\n", start + chunk_size // 2, end)
            period_pos = cleaned.rfind(". ", start + chunk_size // 2, end)
            split_at = max(newline_pos, period_pos + 1 if period_pos != -1 else -1)
            if split_at > start:
                end = split_at
        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(cleaned):
            break
        start = max(end - overlap, start + 1)
    return chunks


def parse_pdf_to_chunks(
    pdf_path: str | Path,
    doc_id: str,
    title: str,
    max_pages: int = 250,
) -> tuple[int, list[DocumentChunk]]:
    """Extract text (PyMuPDF) and financial tables (pdfplumber) into metadata-rich chunks."""
    path = Path(pdf_path)
    doc = pymupdf.open(str(path))
    total_pages = len(doc)
    pages_to_read = min(total_pages, max_pages)

    # Open pdfplumber lazily for table extraction on financial pages
    chunks: list[DocumentChunk] = []
    chunk_counter = 0

    with pdfplumber.open(str(path)) as plumber_pdf:
        for page_idx in range(pages_to_read):
            page_num = page_idx + 1
            page_text = doc[page_idx].get_text("text") or ""

            # Extract structured tables if page looks numerical/financial
            table_md_parts: list[str] = []
            if any(kw in page_text.lower() for kw in ("revenue", "profit", "assets", "liabilities", "cash flow", "ebitda", "equity", "debt")):
                try:
                    tables = plumber_pdf.pages[page_idx].extract_tables() or []
                    for tbl in tables[:3]:
                        rows = [
                            " | ".join((cell or "").replace("\n", " ").strip() for cell in row)
                            for row in tbl
                            if row and any((c or "").strip() for c in row)
                        ]
                        if len(rows) >= 2:
                            table_md_parts.append("\n".join(rows))
                except Exception:
                    pass

            combined_text = page_text.strip()
            if table_md_parts:
                combined_text = f"{combined_text}\n\n[Extracted Tables - Page {page_num}]\n" + "\n\n".join(table_md_parts)

            if len(combined_text) < 40:
                continue

            for piece in chunk_text(combined_text):
                chunk_counter += 1
                chunks.append(
                    DocumentChunk(
                        chunk_id=f"{doc_id}_c{chunk_counter}",
                        text=piece,
                        page_number=page_num,
                        section_hint=detect_section_hint(piece),
                        source_type="annual_report",
                        title=title,
                    )
                )

    doc.close()
    return total_pages, chunks
