import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  AlertTriangle,
  BarChart3,
  BookOpen,
  Download,
  ExternalLink,
  FileText,
  Printer,
  TrendingUp,
} from "lucide-react";
import { ResearchReport } from "../types";
import { FinancialCharts } from "./FinancialCharts";

interface Props {
  report: ResearchReport;
}

type TabKey = "report" | "financials" | "risks" | "sources";

export function ReportViewer({ report }: Props) {
  const [tab, setTab] = useState<TabKey>("report");

  const handleDownloadMarkdown = () => {
    const blob = new Blob([report.full_markdown_report], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${report.ticker || "finagent"}_research_report.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const tabs: { key: TabKey; label: string; icon: React.ReactNode }[] = [
    { key: "report", label: "Full Research Report", icon: <FileText className="w-4 h-4" /> },
    { key: "financials", label: "Charts & Peer Matrix", icon: <BarChart3 className="w-4 h-4" /> },
    {
      key: "risks",
      label: `Risks & Growth (${report.risks.length + report.opportunities.length})`,
      icon: <AlertTriangle className="w-4 h-4" />,
    },
    {
      key: "sources",
      label: `Sources & News (${report.citations.length})`,
      icon: <BookOpen className="w-4 h-4" />,
    },
  ];

  return (
    <section className="bg-slate-900/70 border border-slate-800 rounded-xl p-5 space-y-5">
      {/* Report Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-800 pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-xl font-bold text-white">{report.company_name}</h2>
            {report.ticker && (
              <span className="px-2.5 py-0.5 rounded-md bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 font-mono text-xs font-semibold">
                {report.ticker}
              </span>
            )}
            {report.exchange && (
              <span className="text-xs text-slate-400">• {report.exchange}</span>
            )}
          </div>
          <p className="text-xs text-slate-400 mt-1">
            {report.sector || "Sector N/A"} {report.industry ? `/ ${report.industry}` : ""} • Model:{" "}
            <span className="font-mono text-slate-300">{report.llm_used}</span>
          </p>
        </div>

        <div className="no-print flex items-center gap-2">
          <button
            type="button"
            onClick={handleDownloadMarkdown}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-200 transition"
          >
            <Download className="w-3.5 h-3.5 text-emerald-400" />
            Export .MD
          </button>
          <button
            type="button"
            onClick={() => window.print()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-200 transition"
          >
            <Printer className="w-3.5 h-3.5 text-sky-400" />
            Print / PDF
          </button>
        </div>
      </div>

      {/* Tabs */}
      <div className="no-print flex flex-wrap gap-2">
        {tabs.map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => setTab(t.key)}
            className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs font-semibold transition border ${
              tab === t.key
                ? "bg-emerald-600/20 border-emerald-500/60 text-emerald-200"
                : "bg-slate-950/60 border-slate-800 text-slate-400 hover:text-slate-200 hover:border-slate-700"
            }`}
          >
            {t.icon}
            {t.label}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      {tab === "report" && (
        <div className="markdown-body bg-slate-950/60 border border-slate-800/80 rounded-xl p-5 sm:p-6">
          <ReactMarkdown remarkPlugins={[remarkGfm]}>
            {report.full_markdown_report}
          </ReactMarkdown>
        </div>
      )}

      {tab === "financials" && (
        <FinancialCharts
          companyName={report.company_name}
          ticker={report.ticker}
          ratios={report.ratios}
          history={report.financial_history}
          competitors={report.competitors}
        />
      )}

      {tab === "risks" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="space-y-3">
            <h3 className="text-sm font-semibold text-rose-300 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4" />
              Identified Financial & Business Risks
            </h3>
            {report.risks.map((r, idx) => (
              <div
                key={idx}
                className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-white">{r.title}</span>
                  <span
                    className={`text-[10px] px-2 py-0.5 rounded-full font-semibold ${
                      r.severity === "High"
                        ? "bg-rose-500/20 text-rose-300 border border-rose-500/40"
                        : r.severity === "Low"
                        ? "bg-slate-800 text-slate-300"
                        : "bg-amber-500/20 text-amber-300 border border-amber-500/40"
                    }`}
                  >
                    {r.severity} • {r.category}
                  </span>
                </div>
                <p className="text-xs text-slate-300 leading-relaxed">{r.description}</p>
                {r.citation_ids.length > 0 && (
                  <div className="flex flex-wrap gap-1 pt-1">
                    {r.citation_ids.map((cid) => (
                      <button
                        key={cid}
                        type="button"
                        onClick={() => setTab("sources")}
                        className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-800 text-emerald-300 hover:bg-slate-700"
                      >
                        [{cid}]
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>

          <div className="space-y-3">
            <h3 className="text-sm font-semibold text-emerald-300 flex items-center gap-2">
              <TrendingUp className="w-4 h-4" />
              Growth Opportunities & Catalysts
            </h3>
            {report.opportunities.map((o, idx) => (
              <div
                key={idx}
                className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-white">{o.title}</span>
                  <span className="text-[10px] px-2 py-0.5 rounded-full font-semibold bg-emerald-500/15 text-emerald-300 border border-emerald-500/40">
                    {o.horizon}
                  </span>
                </div>
                <p className="text-xs text-slate-300 leading-relaxed">{o.description}</p>
                {o.citation_ids.length > 0 && (
                  <div className="flex flex-wrap gap-1 pt-1">
                    {o.citation_ids.map((cid) => (
                      <button
                        key={cid}
                        type="button"
                        onClick={() => setTab("sources")}
                        className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-800 text-emerald-300 hover:bg-slate-700"
                      >
                        [{cid}]
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === "sources" && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {report.citations.map((c) => (
              <div
                key={c.id}
                className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-mono font-bold px-2 py-0.5 rounded bg-emerald-950 text-emerald-300 border border-emerald-700/50">
                      {c.id}
                    </span>
                    <span className="text-[11px] uppercase tracking-wider text-slate-400">
                      {c.source_type}
                    </span>
                  </div>
                  {c.url && (
                    <a
                      href={c.url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-xs text-sky-400 hover:text-sky-300"
                    >
                      Open <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>
                <p className="text-xs font-semibold text-slate-100">{c.title}</p>
                <p className="text-[11px] text-slate-400">{c.location}</p>
                <p className="text-xs text-slate-300 leading-relaxed pt-1 border-t border-slate-800/70">
                  {c.excerpt}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
