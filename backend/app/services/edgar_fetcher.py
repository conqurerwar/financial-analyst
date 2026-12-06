import re
from typing import Optional
import httpx
from bs4 import BeautifulSoup

from app.config import get_settings
from app.services.pdf_parser import DocumentChunk, chunk_text, detect_section_hint

_CIK_CACHE: dict[str, str] = {}


async def _get_cik_for_ticker(ticker: str, headers: dict[str, str]) -> Optional[str]:
    """Resolve a US stock ticker (e.g., AAPL) to its 10-digit SEC CIK."""
    clean = ticker.upper().strip()
    if "." in clean:
        # Non-US exchange ticker (e.g., TATAMOTORS.NS) is not in SEC EDGAR
        return None

    if not _CIK_CACHE:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get("https://www.sec.gov/files/company_tickers.json", headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                for entry in data.values():
                    sym = str(entry.get("ticker", "")).upper()
                    cik_num = entry.get("cik_str")
                    if sym and cik_num is not None:
                        _CIK_CACHE[sym] = str(cik_num).zfill(10)

    return _CIK_CACHE.get(clean)


async def fetch_latest_sec_filing_chunks(
    ticker: str,
    max_chars: int = 120_000,
) -> tuple[Optional[str], list[DocumentChunk]]:
    """Fetch the latest 10-K or 10-Q from SEC EDGAR for US tickers and chunk it for RAG."""
    settings = get_settings()
    headers = {"User-Agent": settings.sec_edgar_user_agent}

    try:
        cik = await _get_cik_for_ticker(ticker, headers)
        if not cik:
            return None, []

        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            sub_resp = await client.get(
                f"https://data.sec.gov/submissions/CIK{cik}.json",
                headers=headers,
            )
            if sub_resp.status_code != 200:
                return None, []

            sub_data = sub_resp.json()
            recent = sub_data.get("filings", {}).get("recent", {})
            forms = recent.get("form", [])
            accession_numbers = recent.get("accessionNumber", [])
            primary_docs = recent.get("primaryDocument", [])
            filing_dates = recent.get("filingDate", [])

            chosen_idx = None
            for target_form in ("10-K", "10-Q"):
                for idx, form_type in enumerate(forms):
                    if form_type == target_form:
                        chosen_idx = idx
                        break
                if chosen_idx is not None:
                    break

            if chosen_idx is None:
                return None, []

            form_name = forms[chosen_idx]
            filing_date = filing_dates[chosen_idx] if chosen_idx < len(filing_dates) else ""
            acc_no = accession_numbers[chosen_idx].replace("-", "")
            primary_doc = primary_docs[chosen_idx]
            cik_int = str(int(cik))
            filing_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_no}/{primary_doc}"

            doc_resp = await client.get(filing_url, headers=headers)
            if doc_resp.status_code != 200:
                return None, []

            soup = BeautifulSoup(doc_resp.text[:800_000], "html.parser")
            for tag in soup(["script", "style", "ix:header"]):
                tag.decompose()
            raw_text = re.sub(r"[ \t]+", " ", soup.get_text("\n"))
            raw_text = re.sub(r"\n{3,}", "\n\n", raw_text).strip()[:max_chars]

            title = f"{ticker.upper()} SEC {form_name} ({filing_date})"
            chunks: list[DocumentChunk] = []
            for idx, piece in enumerate(chunk_text(raw_text, chunk_size=1200, overlap=180), start=1):
                chunks.append(
                    DocumentChunk(
                        chunk_id=f"edgar_{ticker.upper()}_{form_name}_{idx}",
                        text=piece,
                        page_number=idx,
                        section_hint=detect_section_hint(piece),
                        source_type="sec_edgar",
                        title=title,
                    )
                )
            return filing_url, chunks
    except Exception:
        return None, []
