import {
  HealthStatus,
  ProgressEventPayload,
  ReportSummary,
  ResearchPayload,
  ResearchReport,
  UploadedDocumentInfo,
} from "./types";

const API_BASE = ((import.meta as unknown as { env?: { VITE_API_BASE_URL?: string } }).env?.VITE_API_BASE_URL || "").replace(/\/$/, "");

export async function fetchHealth(): Promise<HealthStatus> {
  const res = await fetch(`${API_BASE}/api/health`);
  if (!res.ok) throw new Error("Backend health check failed");
  return res.json();
}

export async function fetchSavedReports(): Promise<ReportSummary[]> {
  const res = await fetch(`${API_BASE}/api/reports`);
  if (!res.ok) throw new Error("Failed to fetch saved reports");
  return res.json();
}

export async function fetchReportById(id: string): Promise<ResearchReport> {
  const res = await fetch(`${API_BASE}/api/reports/${id}`);
  if (!res.ok) throw new Error("Failed to load report");
  return res.json();
}

export async function deleteReportById(id: string): Promise<void> {
  const res = await fetch(`${API_BASE}/api/reports/${id}`, { method: "DELETE" });
  if (!res.ok) throw new Error("Failed to delete report");
}

export async function fetchDocuments(): Promise<UploadedDocumentInfo[]> {
  const res = await fetch(`${API_BASE}/api/documents`);
  if (!res.ok) throw new Error("Failed to load indexed documents");
  return res.json();
}

export async function uploadPdfDocument(
  file: File,
  companyHint: string,
  ticker: string,
  reportYear: string
): Promise<UploadedDocumentInfo> {
  const form = new FormData();
  form.append("file", file);
  form.append("company_hint", companyHint);
  form.append("ticker", ticker);
  form.append("report_year", reportYear);

  const res = await fetch(`${API_BASE}/api/documents/upload`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "PDF upload failed");
  }
  return res.json();
}

export async function streamResearch(
  payload: ResearchPayload,
  onProgress: (ev: ProgressEventPayload) => void,
  onReport: (report: ResearchReport) => void,
  onError: (message: string) => void
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/research/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!res.ok || !res.body) {
    throw new Error(`Research request failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const blocks = buffer.split(/\r?\n\r?\n/);
    buffer = blocks.pop() || "";

    for (const block of blocks) {
      if (!block.trim()) continue;
      let eventType = "message";
      const dataLines: string[] = [];

      for (const line of block.split(/\r?\n/)) {
        if (line.startsWith("event:")) {
          eventType = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }

      const rawData = dataLines.join("\n");
      if (!rawData) continue;

      try {
        const parsed = JSON.parse(rawData);
        if (eventType === "progress") {
          onProgress(parsed as ProgressEventPayload);
        } else if (eventType === "report") {
          onReport(parsed as ResearchReport);
        } else if (eventType === "error") {
          onError(parsed.message || "Research pipeline error");
        }
      } catch {
        // Ignore malformed partial frame
      }
    }
  }
}
