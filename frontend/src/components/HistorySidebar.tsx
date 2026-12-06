import { FileText, History, Trash2, CheckSquare, Square } from "lucide-react";
import { ReportSummary, UploadedDocumentInfo } from "../types";

interface Props {
  reports: ReportSummary[];
  activeReportId: string | null;
  onSelectReport: (id: string) => void;
  onDeleteReport: (id: string) => void;
  documents: UploadedDocumentInfo[];
  selectedDocIds: string[];
  onToggleDoc: (docId: string) => void;
}

export function HistorySidebar({
  reports,
  activeReportId,
  onSelectReport,
  onDeleteReport,
  documents,
  selectedDocIds,
  onToggleDoc,
}: Props) {
  return (
    <aside className="no-print w-full lg:w-72 shrink-0 bg-slate-900/70 border border-slate-800 rounded-xl p-4 flex flex-col gap-6 h-fit">
      {/* Indexed Annual Reports */}
      <div>
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400 mb-3">
          <FileText className="w-4 h-4 text-emerald-400" />
          <span>Indexed Reports (Vector DB)</span>
        </div>
        {documents.length === 0 ? (
          <p className="text-xs text-slate-500 leading-relaxed">
            No PDFs uploaded yet. Upload an Annual/Quarterly Report PDF to enable deep RAG citations.
          </p>
        ) : (
          <ul className="space-y-2 max-h-52 overflow-y-auto pr-1">
            {documents.map((doc) => {
              const checked = selectedDocIds.includes(doc.id);
              return (
                <li
                  key={doc.id}
                  onClick={() => onToggleDoc(doc.id)}
                  className={`cursor-pointer rounded-lg border px-2.5 py-2 text-xs transition ${
                    checked
                      ? "bg-emerald-950/50 border-emerald-600/60 text-emerald-100"
                      : "bg-slate-950/60 border-slate-800 text-slate-300 hover:border-slate-700"
                  }`}
                >
                  <div className="flex items-start gap-2">
                    {checked ? (
                      <CheckSquare className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                    ) : (
                      <Square className="w-4 h-4 text-slate-500 shrink-0 mt-0.5" />
                    )}
                    <div className="min-w-0">
                      <p className="font-medium truncate">{doc.filename}</p>
                      <p className="text-[11px] text-slate-400">
                        {doc.ticker || doc.company_hint} • {doc.page_count}p / {doc.chunk_count} chunks
                      </p>
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* Saved Research Reports */}
      <div>
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400 mb-3">
          <History className="w-4 h-4 text-sky-400" />
          <span>Saved Analyses</span>
        </div>
        {reports.length === 0 ? (
          <p className="text-xs text-slate-500">Completed reports will appear here.</p>
        ) : (
          <ul className="space-y-2 max-h-96 overflow-y-auto pr-1">
            {reports.map((r) => {
              const isActive = r.id === activeReportId;
              return (
                <li
                  key={r.id}
                  className={`group rounded-lg border px-3 py-2.5 text-xs transition flex items-start justify-between gap-2 ${
                    isActive
                      ? "bg-sky-950/50 border-sky-500/60 text-white"
                      : "bg-slate-950/60 border-slate-800 text-slate-300 hover:border-slate-700"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => onSelectReport(r.id)}
                    className="text-left min-w-0 flex-1"
                  >
                    <div className="flex items-center gap-1.5">
                      <span className="font-semibold truncate">{r.company_name}</span>
                      {r.ticker && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-emerald-300 font-mono">
                          {r.ticker}
                        </span>
                      )}
                    </div>
                    <p className="text-[11px] text-slate-400 truncate mt-0.5">{r.query}</p>
                  </button>
                  <button
                    type="button"
                    onClick={() => onDeleteReport(r.id)}
                    title="Delete report"
                    className="opacity-60 hover:opacity-100 text-slate-400 hover:text-rose-400 p-1"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </aside>
  );
}
