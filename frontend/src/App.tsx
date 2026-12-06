import { useEffect, useState } from "react";
import { LineChart, ShieldCheck } from "lucide-react";
import {
  deleteReportById,
  fetchDocuments,
  fetchHealth,
  fetchReportById,
  fetchSavedReports,
  streamResearch,
  uploadPdfDocument,
} from "./api";
import { AgentTimeline, StepProgress } from "./components/AgentTimeline";
import { HistorySidebar } from "./components/HistorySidebar";
import { QueryBar } from "./components/QueryBar";
import { ReportViewer } from "./components/ReportViewer";
import {
  HealthStatus,
  ReportSummary,
  ResearchReport,
  UploadedDocumentInfo,
} from "./types";

const INITIAL_STEPS: StepProgress[] = [
  { node: "resolve_entity", label: "Resolve company & peers", status: "pending" },
  { node: "collect_financials", label: "Collect financials & ratios", status: "pending" },
  { node: "rag_analyst", label: "Search report filings (RAG)", status: "pending" },
  { node: "research_news", label: "Research financial news", status: "pending" },
  { node: "benchmark_competitors", label: "Benchmark competitors", status: "pending" },
  { node: "analyze_risks_opportunities", label: "Extract risks & growth", status: "pending" },
  { node: "synthesize_report", label: "Synthesize final report", status: "pending" },
];

export default function App() {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [documents, setDocuments] = useState<UploadedDocumentInfo[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [activeReport, setActiveReport] = useState<ResearchReport | null>(null);

  const [isRunning, setIsRunning] = useState(false);
  const [steps, setSteps] = useState<StepProgress[]>(INITIAL_STEPS);
  const [resolvedTitle, setResolvedTitle] = useState<string | undefined>(undefined);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [groqApiKey, setGroqApiKey] = useState("");
  const [groqModel, setGroqModel] = useState("qwen/qwen3.8-27b");

  const refreshSidebar = async () => {
    try {
      const [repList, docList] = await Promise.all([fetchSavedReports(), fetchDocuments()]);
      setReports(repList);
      setDocuments(docList);
    } catch {
      // Backend might still be starting up
    }
  };

  useEffect(() => {
    fetchHealth().then(setHealth).catch(() => {});
    refreshSidebar();
  }, []);

  const handleToggleDoc = (docId: string) => {
    setSelectedDocIds((prev) =>
      prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId]
    );
  };

  const handleUploadPdf = async (
    file: File,
    companyHint: string,
    ticker: string,
    year: string
  ) => {
    const doc = await uploadPdfDocument(file, companyHint, ticker, year);
    setDocuments((prev) => [doc, ...prev]);
    setSelectedDocIds((prev) => [...prev, doc.id]);
  };

  const handleRunResearch = async (query: string, tickerOverride?: string) => {
    setIsRunning(true);
    setErrorMsg(null);
    setResolvedTitle(undefined);
    setSteps(INITIAL_STEPS.map((s) => ({ ...s, status: "pending" })));

    try {
      await streamResearch(
        {
          query,
          ticker_override: tickerOverride,
          document_ids: selectedDocIds,
          include_edgar: true,
          llm_provider: groqApiKey.trim() ? "groq" : undefined,
          llm_api_key: groqApiKey.trim() || undefined,
          llm_model: groqApiKey.trim() ? groqModel : undefined,
        },
        (ev) => {
          if (ev.ticker && ev.company_name) {
            setResolvedTitle(`${ev.company_name} (${ev.ticker})`);
          }
          setSteps((prev) =>
            prev.map((s) =>
              s.node === ev.node ? { ...s, status: ev.status } : s
            )
          );
        },
        (report) => {
          setActiveReport(report);
          refreshSidebar();
        },
        (err) => {
          setErrorMsg(err);
        }
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Research request failed");
    } finally {
      setIsRunning(false);
    }
  };

  const handleSelectReport = async (id: string) => {
    try {
      const rep = await fetchReportById(id);
      setActiveReport(rep);
      setErrorMsg(null);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load report");
    }
  };

  const handleDeleteReport = async (id: string) => {
    try {
      await deleteReportById(id);
      setReports((prev) => prev.filter((r) => r.id !== id));
      if (activeReport?.id === id) setActiveReport(null);
    } catch {
      // Ignore
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Top Navbar */}
      <header className="no-print border-b border-slate-800/80 bg-slate-950/90 backdrop-blur sticky top-0 z-20">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-3.5 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-emerald-500/15 border border-emerald-500/40 flex items-center justify-center">
              <LineChart className="w-5 h-5 text-emerald-400" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-white">
                FinAgent
              </h1>
              <p className="text-[11px] text-slate-400">
                Autonomous Financial Research Analyst • Agentic AI + ChromaDB RAG
              </p>
            </div>
          </div>
          <div className="hidden sm:flex items-center gap-2 text-xs text-slate-400 bg-slate-900 border border-slate-800 px-3 py-1.5 rounded-full">
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
            <span>Citation-Grounded Analysis</span>
          </div>
        </div>
      </header>

      {/* Main Layout */}
      <main className="max-w-7xl mx-auto px-4 sm:px-6 py-6 flex flex-col lg:flex-row gap-6">
        <HistorySidebar
          reports={reports}
          activeReportId={activeReport?.id ?? null}
          onSelectReport={handleSelectReport}
          onDeleteReport={handleDeleteReport}
          documents={documents}
          selectedDocIds={selectedDocIds}
          onToggleDoc={handleToggleDoc}
        />

        <div className="flex-1 min-w-0 space-y-5">
          <QueryBar
            isRunning={isRunning}
            llmConfigured={health?.llm_configured ?? false}
            llmActiveLabel={health?.llm_active_label ?? "checking..."}
            groqApiKey={groqApiKey}
            groqModel={groqModel}
            onChangeGroqKey={setGroqApiKey}
            onChangeGroqModel={setGroqModel}
            onSubmitResearch={handleRunResearch}
            onUploadPdf={handleUploadPdf}
          />

          {(isRunning || steps.some((s) => s.status !== "pending")) && (
            <AgentTimeline steps={steps} resolvedTitle={resolvedTitle} />
          )}

          {errorMsg && (
            <div className="bg-rose-950/50 border border-rose-700/60 text-rose-200 rounded-xl p-4 text-sm">
              <strong>Error:</strong> {errorMsg}
            </div>
          )}

          {activeReport ? (
            <ReportViewer report={activeReport} />
          ) : (
            !isRunning && (
              <div className="bg-slate-900/40 border border-dashed border-slate-800 rounded-xl p-10 text-center space-y-2">
                <p className="text-sm font-medium text-slate-300">
                  Enter any publicly listed company above to generate an autonomous equity research report.
                </p>
                <p className="text-xs text-slate-500 max-w-xl mx-auto">
                  FinAgent collects multi-year financial statements & ratios, searches uploaded Annual Reports
                  or SEC EDGAR 10-K/10-Q filings via ChromaDB RAG, benchmarks competitors, gathers recent news,
                  and compiles a source-cited report.
                </p>
              </div>
            )
          )}
        </div>
      </main>
    </div>
  );
}
