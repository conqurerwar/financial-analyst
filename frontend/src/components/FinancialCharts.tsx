import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Legend,
  CartesianGrid,
} from "recharts";
import { CompetitorMetric, FinancialRatios, FinancialYearMetric } from "../types";

interface Props {
  companyName: string;
  ticker: string;
  ratios: FinancialRatios;
  history: FinancialYearMetric[];
  competitors: CompetitorMetric[];
}

export function fmtCompact(val: number | null | undefined, currency = ""): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "N/A";
  const prefix = currency ? `${currency} ` : "";
  const abs = Math.abs(val);
  if (abs >= 1e12) return `${prefix}${(val / 1e12).toFixed(2)}T`;
  if (abs >= 1e9) return `${prefix}${(val / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${prefix}${(val / 1e6).toFixed(2)}M`;
  return `${prefix}${val.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
}

export function fmtPct(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "N/A";
  return `${(val * 100).toFixed(2)}%`;
}

export function FinancialCharts({ companyName, ticker, ratios, history, competitors }: Props) {
  const chartData = history.map((h) => ({
    period: h.period,
    Revenue: h.revenue ? Number((h.revenue / 1e9).toFixed(2)) : 0,
    "Net Income": h.net_income ? Number((h.net_income / 1e9).toFixed(2)) : 0,
    EBITDA: h.ebitda ? Number((h.ebitda / 1e9).toFixed(2)) : 0,
    "Total Debt": h.total_debt ? Number((h.total_debt / 1e9).toFixed(2)) : 0,
    Cash: h.cash_and_equivalents ? Number((h.cash_and_equivalents / 1e9).toFixed(2)) : 0,
    "Free Cash Flow": h.free_cash_flow ? Number((h.free_cash_flow / 1e9).toFixed(2)) : 0,
  }));

  const kpis = [
    { label: "Current Price", value: fmtCompact(ratios.current_price, ratios.currency) },
    { label: "Market Cap", value: fmtCompact(ratios.market_cap, ratios.currency) },
    { label: "Trailing P/E", value: ratios.pe_ratio !== null ? ratios.pe_ratio.toFixed(2) : "N/A" },
    { label: "Profit Margin", value: fmtPct(ratios.profit_margin) },
    { label: "Return on Equity", value: fmtPct(ratios.roe) },
    {
      label: "Debt / Equity",
      value: ratios.debt_to_equity !== null ? `${ratios.debt_to_equity.toFixed(1)}%` : "N/A",
    },
  ];

  return (
    <div className="space-y-6">
      {/* KPI Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        {kpis.map((k) => (
          <div
            key={k.label}
            className="bg-slate-950/70 border border-slate-800 rounded-xl p-3.5"
          >
            <p className="text-[11px] uppercase tracking-wider text-slate-400">{k.label}</p>
            <p className="text-lg font-bold text-white mt-1">{k.value}</p>
          </div>
        ))}
      </div>

      {/* Charts */}
      {chartData.length > 0 && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4">
            <h4 className="text-sm font-semibold text-slate-200 mb-3">
              Revenue, EBITDA & Net Income ({ratios.currency} Billions)
            </h4>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="period" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0f172a",
                      borderColor: "#334155",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: "12px" }} />
                  <Bar dataKey="Revenue" fill="#10b981" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="EBITDA" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Net Income" fill="#a78bfa" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4">
            <h4 className="text-sm font-semibold text-slate-200 mb-3">
              Debt, Cash & Free Cash Flow ({ratios.currency} Billions)
            </h4>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="period" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0f172a",
                      borderColor: "#334155",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: "12px" }} />
                  <Bar dataKey="Total Debt" fill="#f43f5e" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Cash" fill="#22c55e" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Free Cash Flow" fill="#eab308" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      {/* Competitor Table */}
      <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 overflow-x-auto">
        <h4 className="text-sm font-semibold text-slate-200 mb-3">
          Peer Benchmarking Matrix
        </h4>
        <table className="w-full text-xs text-left">
          <thead>
            <tr className="border-b border-slate-800 text-slate-400">
              <th className="py-2 pr-4">Company</th>
              <th className="py-2 px-3">Ticker</th>
              <th className="py-2 px-3 text-right">Market Cap</th>
              <th className="py-2 px-3 text-right">P/E</th>
              <th className="py-2 px-3 text-right">Profit Margin</th>
              <th className="py-2 px-3 text-right">ROE</th>
              <th className="py-2 pl-3 text-right">Debt / Equity</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            <tr className="bg-emerald-950/25 text-emerald-100 font-semibold">
              <td className="py-2.5 pr-4">{companyName} (Target)</td>
              <td className="py-2.5 px-3 font-mono">{ticker}</td>
              <td className="py-2.5 px-3 text-right">{fmtCompact(ratios.market_cap, ratios.currency)}</td>
              <td className="py-2.5 px-3 text-right">
                {ratios.pe_ratio !== null ? ratios.pe_ratio.toFixed(2) : "N/A"}
              </td>
              <td className="py-2.5 px-3 text-right">{fmtPct(ratios.profit_margin)}</td>
              <td className="py-2.5 px-3 text-right">{fmtPct(ratios.roe)}</td>
              <td className="py-2.5 pl-3 text-right">
                {ratios.debt_to_equity !== null ? `${ratios.debt_to_equity.toFixed(1)}%` : "N/A"}
              </td>
            </tr>
            {competitors.map((c) => (
              <tr key={c.ticker} className="text-slate-300 hover:bg-slate-900/50">
                <td className="py-2.5 pr-4">{c.name}</td>
                <td className="py-2.5 px-3 font-mono text-sky-300">{c.ticker}</td>
                <td className="py-2.5 px-3 text-right">{fmtCompact(c.market_cap, c.currency)}</td>
                <td className="py-2.5 px-3 text-right">
                  {c.pe_ratio !== null ? c.pe_ratio.toFixed(2) : "N/A"}
                </td>
                <td className="py-2.5 px-3 text-right">{fmtPct(c.profit_margin)}</td>
                <td className="py-2.5 px-3 text-right">{fmtPct(c.roe)}</td>
                <td className="py-2.5 pl-3 text-right">
                  {c.debt_to_equity !== null ? `${c.debt_to_equity.toFixed(1)}%` : "N/A"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
