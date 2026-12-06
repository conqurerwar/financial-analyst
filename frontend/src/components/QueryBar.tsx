import { useRef, useState } from "react";
import {
  Search,
  Upload,
  SlidersHorizontal,
  Sparkles,
  Loader2,
  CheckCircle2,
} from "lucide-react";

interface Props {
  isRunning: boolean;
  llmConfigured: boolean;
  llmActiveLabel: string;
  groqApiKey: string;
  groqModel: string;
  onChangeGroqKey: (val: string) => void;
  onChangeGroqModel: (val: string) => void;
  onSubmitResearch: (query: string, tickerOverride?: string) => void;
  onUploadPdf: (file: File, companyHint: string, ticker: string, year: string) => Promise<void>;
}

const EXAMPLE_PROMPTS = [
  "Analyze Tata Motors. Tell me about its financial performance, competitors, risks and growth opportunities.",
  "Analyze Reliance Industries. Focus on revenue growth, debt levels, competitors and future catalysts.",
  "Analyze Apple (AAPL). Evaluate financial ratios, SEC 10-K risks, peers and AI growth drivers.",
];

export function QueryBar({
  isRunning,
  llmConfigured,
  llmActiveLabel,
  groqApiKey,
  groqModel,
  onChangeGroqKey,
  onChangeGroqModel,
  onSubmitResearch,
  onUploadPdf,
}: Props) {
  const [query, setQuery] = useState(EXAMPLE_PROMPTS[0]);
  const [tickerOverride, setTickerOverride] = useState("");
  const [showSettings, setShowSettings] = useState(false);
  const [showUploadModal, setShowUploadModal] = useState(false);

  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [pdfCompany, setPdfCompany] = useState("");
  const [pdfTicker, setPdfTicker] = useState("");
  const [pdfYear, setPdfYear] = useState("FY2025");
  const [uploading, setUploading] = useState(false);
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim() || isRunning) return;
    onSubmitResearch(query.trim(), tickerOverride.trim() || undefined);
  };

  const handlePdfUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pdfFile) return;
    setUploading(true);
    setUploadMsg(null);
    try {
      await onUploadPdf(pdfFile, pdfCompany, pdfTicker, pdfYear);
      setUploadMsg("PDF indexed into ChromaDB!");
      setPdfFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      setTimeout(() => {
        setShowUploadModal(false);
        setUploadMsg(null);
      }, 1200);
    } catch (err) {
      setUploadMsg(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  return (
    <section className="no-print bg-slate-900/80 border border-slate-800 rounded-xl p-5 shadow-lg">
      <form onSubmit={handleSubmit} className="space-y-3">
        <div className="flex flex-col md:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="w-5 h-5 text-slate-400 absolute left-3.5 top-3.5" />
            <textarea
              rows={2}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Enter company name or financial research prompt (e.g., Analyze Tata Motors...)"
              className="w-full bg-slate-950 border border-slate-700 focus:border-emerald-500 rounded-xl pl-11 pr-4 py-2.5 text-sm text-slate-100 placeholder-slate-500 outline-none resize-none"
            />
          </div>
          <div className="flex flex-col gap-2 sm:flex-row md:flex-col justify-between shrink-0">
            <button
              type="submit"
              disabled={isRunning || !query.trim()}
              className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:bg-slate-700 disabled:text-slate-400 text-white font-semibold text-sm transition shadow-sm"
            >
              {isRunning ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Researching...
                </>
              ) : (
                <>
                  <Sparkles className="w-4 h-4" />
                  Run Research
                </>
              )}
            </button>

            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setShowUploadModal((v) => !v)}
                className="flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-medium border border-slate-700 transition"
              >
                <Upload className="w-3.5 h-3.5 text-emerald-400" />
                Upload Report PDF
              </button>
              <button
                type="button"
                onClick={() => setShowSettings((v) => !v)}
                className="inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-medium border border-slate-700 transition"
                title="LLM & Ticker Settings"
              >
                <SlidersHorizontal className="w-3.5 h-3.5 text-sky-400" />
                Settings
              </button>
            </div>
          </div>
        </div>

        {/* Example Prompts + LLM Status */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] text-slate-500 mr-1">Try:</span>
            {EXAMPLE_PROMPTS.map((p, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => setQuery(p)}
                className="text-[11px] px-2.5 py-1 rounded-full bg-slate-950 border border-slate-800 hover:border-emerald-600/60 text-slate-300 transition truncate max-w-[230px]"
              >
                {p.split(".")[0]}
              </button>
            ))}
          </div>
          <div className="text-[11px] flex items-center gap-1.5">
            <span
              className={`inline-block w-2 h-2 rounded-full ${
                llmConfigured || groqApiKey.trim() ? "bg-emerald-400" : "bg-amber-400"
              }`}
            />
            <span className="text-slate-400">
              {groqApiKey.trim()
                ? `Groq Cloud (${groqModel})`
                : llmConfigured
                ? llmActiveLabel
                : "No Groq Key set (enter in Settings or .env)"}
            </span>
          </div>
        </div>
      </form>

      {/* Settings Drawer */}
      {showSettings && (
        <div className="mt-4 pt-4 border-t border-slate-800 grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <div>
            <label className="block text-slate-400 mb-1">Groq Cloud API Key (optional if in .env)</label>
            <input
              type="password"
              value={groqApiKey}
              onChange={(e) => onChangeGroqKey(e.target.value)}
              placeholder="gsk_..."
              className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-slate-200 outline-none focus:border-sky-500"
            />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Groq Model</label>
            <select
              value={groqModel}
              onChange={(e) => onChangeGroqModel(e.target.value)}
              className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-slate-200 outline-none focus:border-sky-500"
            >
              <option value="qwen/qwen3.8-27b">qwen/qwen3.8-27b</option>
              <option value="openai/gpt-oss-120b">openai/gpt-oss-120b</option>
              <option value="openai/gpt-oss-20b">openai/gpt-oss-20b</option>
              <option value="llama-3.3-70b-versatile">llama-3.3-70b-versatile</option>
              <option value="llama-3.1-8b-instant">llama-3.1-8b-instant</option>
            </select>
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Ticker Override (optional, e.g. TATAMOTORS.NS)</label>
            <input
              type="text"
              value={tickerOverride}
              onChange={(e) => setTickerOverride(e.target.value)}
              placeholder="Auto-resolve from prompt"
              className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-slate-200 outline-none focus:border-sky-500"
            />
          </div>
        </div>
      )}

      {/* Annual/Quarterly PDF Upload Panel */}
      {showUploadModal && (
        <form
          onSubmit={handlePdfUpload}
          className="mt-4 pt-4 border-t border-slate-800 bg-slate-950/70 rounded-lg p-4 space-y-3 text-xs"
        >
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-slate-200">
              Upload Annual or Quarterly Report PDF (Indexed into ChromaDB)
            </h3>
            {uploadMsg && (
              <span className="inline-flex items-center gap-1 text-emerald-400 font-medium">
                <CheckCircle2 className="w-3.5 h-3.5" />
                {uploadMsg}
              </span>
            )}
          </div>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf"
              required
              onChange={(e) => setPdfFile(e.target.files?.[0] || null)}
              className="md:col-span-2 text-slate-300 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:bg-emerald-600/20 file:text-emerald-300 file:font-medium hover:file:bg-emerald-600/30"
            />
            <input
              type="text"
              value={pdfCompany}
              onChange={(e) => setPdfCompany(e.target.value)}
              placeholder="Company (e.g. Tata Motors)"
              className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-1.5 text-slate-200 outline-none"
            />
            <div className="flex gap-2">
              <input
                type="text"
                value={pdfTicker}
                onChange={(e) => setPdfTicker(e.target.value)}
                placeholder="Ticker (TATAMOTORS.NS)"
                className="w-2/3 bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-slate-200 outline-none"
              />
              <input
                type="text"
                value={pdfYear}
                onChange={(e) => setPdfYear(e.target.value)}
                placeholder="FY2025"
                className="w-1/3 bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-slate-200 outline-none"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowUploadModal(false)}
              className="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 hover:bg-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={!pdfFile || uploading}
              className="px-4 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:bg-slate-700 text-white font-medium inline-flex items-center gap-1.5"
            >
              {uploading && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              {uploading ? "Parsing & Indexing..." : "Index PDF"}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
