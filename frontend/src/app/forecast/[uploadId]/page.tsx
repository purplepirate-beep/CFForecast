"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Navbar from "@/components/Navbar";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/api";
import FinancialStatementTable, { type LineItem } from "@/components/FinancialStatementTable";
import type {
  StatementEntry,
  ForecastMethod,
  ForecastConfig,
  ForecastResult,
} from "@/lib/types";

const DEFAULT_METHOD_PNL = "straight_line";
const DEFAULT_METHOD_BS  = "straight_line";

export default function ForecastPage() {
  const { uploadId } = useParams<{ uploadId: string }>();
  const { email, isLoading } = useAuth();
  const router = useRouter();

  const [statements, setStatements] = useState<StatementEntry[]>([]);
  const [methods, setMethods] = useState<{ pnl: ForecastMethod[]; bs: ForecastMethod[] }>({
    pnl: [],
    bs: [],
  });
  const [configs, setConfigs] = useState<ForecastConfig[]>([]);
  const [results, setResults] = useState<{ PnL: ForecastResult[]; BS: ForecastResult[] } | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [activeTab, setActiveTab] = useState<"PnL" | "BS">("PnL");
  const [taxRate, setTaxRate] = useState(40); // percentage (0–100)

  useEffect(() => {
    if (!isLoading && !email) router.replace("/login");
  }, [isLoading, email, router]);

  const loadData = useCallback(async () => {
    if (!email) return;
    try {
      const [stmts, methodsData, configData] = await Promise.all([
        api.get<StatementEntry[]>(`/api/v1/uploads/${uploadId}/statements`),
        api.get<{ pnl: ForecastMethod[]; bs: ForecastMethod[] }>(
          `/api/v1/uploads/${uploadId}/forecast/methods`,
        ),
        api.get<ForecastConfig[]>(`/api/v1/uploads/${uploadId}/forecast/config`),
      ]);

      setStatements(stmts);
      setMethods(methodsData);

      // Pre-populate all line items with default method so Run works without
      // the user touching every dropdown.
      const existing = new Map(configData.map((c) => [`${c.report}|${c.line_item}`, c]));
      const seen = new Set<string>();
      const fullConfigs: ForecastConfig[] = [];

      for (const s of stmts) {
        const key = `${s.report}|${s.line_item}`;
        if (seen.has(key)) continue;
        seen.add(key);
        if (existing.has(key)) {
          fullConfigs.push(existing.get(key)!);
        } else {
          fullConfigs.push({
            report: s.report,
            line_item: s.line_item,
            method: s.report === "PnL" ? DEFAULT_METHOD_PNL : DEFAULT_METHOD_BS,
            params: null,
          });
        }
      }

      setConfigs(fullConfigs);
    } catch {
      // ignore
    }
  }, [email, uploadId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // ── Derived data ────────────────────────────────────────────────────────────

  // Last quarter from statements
  const lastQuarter = statements.reduce(
    (acc, s) => {
      if (s.year > acc.year || (s.year === acc.year && s.quarter > acc.quarter))
        return { year: s.year, quarter: s.quarter };
      return acc;
    },
    { year: 0, quarter: 0 },
  );

  const nextQuarter =
    lastQuarter.quarter === 4
      ? { year: lastQuarter.year + 1, quarter: 1 }
      : { year: lastQuarter.year, quarter: lastQuarter.quarter + 1 };

  // De-duplicated line items for the active tab (last quarter actuals)
  const lastQtrItems = statements.filter(
    (s) => s.report === activeTab &&
           s.year === lastQuarter.year &&
           s.quarter === lastQuarter.quarter,
  );
  const lineItemMap = new Map<string, StatementEntry>();
  for (const s of lastQtrItems) {
    if (!lineItemMap.has(s.line_item)) lineItemMap.set(s.line_item, s);
  }
  const uniqueEntries = [...lineItemMap.values()];

  // LineItem array (carries classification metadata)
  const lineItems: LineItem[] = uniqueEntries.map((e) => ({
    line_item: e.line_item,
    class_name: e.class_name,
    sub_class: e.sub_class,
  }));

  // Actuals amounts map
  const actualAmounts: Record<string, number> = Object.fromEntries(
    uniqueEntries.map((e) => [e.line_item, e.amount]),
  );

  // Forecast amounts map (from last run)
  const forecastData = results?.[activeTab] ?? [];
  const forecastAmounts: Record<string, number | undefined> = Object.fromEntries(
    forecastData.map((r) => [r.line_item, r.amount]),
  );

  // ── Method helpers ───────────────────────────────────────────────────────────

  function getMethod(lineItem: string): string {
    const cfg = configs.find((c) => c.line_item === lineItem && c.report === activeTab);
    return cfg?.method ?? (activeTab === "PnL" ? DEFAULT_METHOD_PNL : DEFAULT_METHOD_BS);
  }

  function setMethodForItem(lineItem: string, method: string) {
    setConfigs((prev) => {
      const idx = prev.findIndex((c) => c.line_item === lineItem && c.report === activeTab);
      if (idx >= 0) {
        const updated = [...prev];
        updated[idx] = { ...updated[idx], method };
        return updated;
      }
      return [...prev, { report: activeTab, line_item: lineItem, method, params: null }];
    });
  }

  function currentMethods() {
    return activeTab === "PnL" ? methods.pnl : methods.bs;
  }

  // ── Run forecast ─────────────────────────────────────────────────────────────

  async function handleRun() {
    setError("");
    setRunning(true);
    try {
      // Save all configs (every line item has at least a default method)
      await api.put(`/api/v1/uploads/${uploadId}/forecast/config`, configs);

      const res = await api.post<{ PnL: ForecastResult[]; BS: ForecastResult[] }>(
        `/api/v1/uploads/${uploadId}/forecast/run`,
        { target_year: nextQuarter.year, target_quarter: nextQuarter.quarter },
      );
      setResults(res);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Forecast failed");
    } finally {
      setRunning(false);
    }
  }

  if (isLoading) return null;

  const noData = lastQuarter.year === 0;

  return (
    <div className="flex-1 flex flex-col">
      <Navbar />
      <main className="flex-1 max-w-7xl mx-auto w-full px-6 py-8">

        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <h1 className="text-2xl font-bold text-[#032147]">Stage 2: Forecast</h1>
          <div className="flex gap-2">
            <button
              onClick={() => router.push(`/prepare/${uploadId}`)}
              className="px-3 py-1.5 text-sm rounded border border-gray-300 text-[#888888] hover:bg-gray-50"
            >
              Back to Preparation
            </button>
            <button
              onClick={handleRun}
              disabled={running || noData}
              className="px-4 py-1.5 text-sm rounded bg-[#753991] text-white font-medium hover:opacity-90 disabled:opacity-50"
            >
              {running ? "Running…" : "Run Forecast"}
            </button>
          </div>
        </div>

        {error && (
          <div className="mb-4 p-3 bg-red-50 text-red-700 text-sm rounded">{error}</div>
        )}

        {/* Tabs */}
        <div className="flex items-center gap-4 border-b mb-6">
          {(["PnL", "BS"] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab)}
              className={`pb-2 text-sm font-medium border-b-2 transition-colors ${
                activeTab === tab
                  ? "border-[#209dd7] text-[#209dd7]"
                  : "border-transparent text-[#888888] hover:text-[#032147]"
              }`}
            >
              {tab === "PnL" ? "Income Statement" : "Balance Sheet"}
            </button>
          ))}

          {/* Tax rate input — only visible on P&L tab */}
          {activeTab === "PnL" && (
            <div className="ml-auto flex items-center gap-2 pb-2">
              <label className="text-sm text-[#888888]">Tax Rate</label>
              <div className="flex items-center border border-gray-300 rounded overflow-hidden">
                <input
                  type="number"
                  min={0}
                  max={100}
                  step={1}
                  value={taxRate}
                  onChange={(e) => setTaxRate(Math.max(0, Math.min(100, Number(e.target.value))))}
                  className="w-16 px-2 py-1 text-sm text-right outline-none"
                />
                <span className="px-2 py-1 bg-gray-50 text-[#888888] text-sm border-l border-gray-300">%</span>
              </div>
            </div>
          )}
        </div>

        {noData ? (
          <div className="text-center text-[#888888] py-12">
            <p>No analyzed data found.</p>
            <button
              onClick={() => router.push(`/prepare/${uploadId}`)}
              className="mt-2 text-[#209dd7] hover:underline"
            >
              Go back to Preparation
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-6">

            {/* ── Actuals column ─────────────────────────────────────────── */}
            <div className="border rounded-lg overflow-hidden">
              <div className="bg-gray-50 px-4 py-3 border-b">
                <h2 className="font-semibold text-[#032147]">
                  Q{lastQuarter.quarter} {lastQuarter.year} — Actual
                </h2>
              </div>
              <div className="overflow-auto max-h-[700px]">
                <FinancialStatementTable
                  lineItems={lineItems}
                  amounts={actualAmounts}
                  report={activeTab}
                  taxRate={taxRate / 100}
                />
              </div>
            </div>

            {/* ── Forecast column ────────────────────────────────────────── */}
            <div className="border rounded-lg overflow-hidden">
              <div className="bg-gray-50 px-4 py-3 border-b">
                <h2 className="font-semibold text-[#032147]">
                  Q{nextQuarter.quarter} {nextQuarter.year} — Forecast
                  {results && (
                    <span className="ml-2 text-xs font-normal text-[#888888]">
                      (click Run Forecast to refresh)
                    </span>
                  )}
                </h2>
              </div>
              <div className="overflow-auto max-h-[700px]">
                <FinancialStatementTable
                  lineItems={lineItems}
                  amounts={forecastAmounts}
                  report={activeTab}
                  taxRate={taxRate / 100}
                  methods={currentMethods()}
                  getMethod={getMethod}
                  onMethodChange={setMethodForItem}
                />
              </div>
            </div>

          </div>
        )}
      </main>
    </div>
  );
}
