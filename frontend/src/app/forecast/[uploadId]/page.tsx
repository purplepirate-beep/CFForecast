"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Navbar from "@/components/Navbar";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/api";
import type {
  StatementEntry,
  ForecastMethod,
  ForecastConfig,
  ForecastResult,
} from "@/lib/types";

export default function ForecastPage() {
  const { uploadId } = useParams<{ uploadId: string }>();
  const { email, isLoading } = useAuth();
  const router = useRouter();

  const [statements, setStatements] = useState<StatementEntry[]>([]);
  const [methods, setMethods] = useState<{
    pnl: ForecastMethod[];
    bs: ForecastMethod[];
  }>({ pnl: [], bs: [] });
  const [configs, setConfigs] = useState<ForecastConfig[]>([]);
  const [results, setResults] = useState<{
    PnL: ForecastResult[];
    BS: ForecastResult[];
  } | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [activeTab, setActiveTab] = useState<"PnL" | "BS">("PnL");

  useEffect(() => {
    if (!isLoading && !email) router.replace("/login");
  }, [isLoading, email, router]);

  const loadData = useCallback(async () => {
    if (!email) return;
    try {
      const [stmts, methodsData, configData] = await Promise.all([
        api.get<StatementEntry[]>(
          `/api/v1/uploads/${uploadId}/statements`,
        ),
        api.get<{ pnl: ForecastMethod[]; bs: ForecastMethod[] }>(
          `/api/v1/uploads/${uploadId}/forecast/methods`,
        ),
        api.get<ForecastConfig[]>(
          `/api/v1/uploads/${uploadId}/forecast/config`,
        ),
      ]);
      setStatements(stmts);
      setMethods(methodsData);
      setConfigs(configData);
    } catch {
      // ignore
    }
  }, [email, uploadId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Find the last quarter in the data
  const lastQuarter = statements.reduce(
    (acc, s) => {
      if (
        s.year > acc.year ||
        (s.year === acc.year && s.quarter > acc.quarter)
      ) {
        return { year: s.year, quarter: s.quarter };
      }
      return acc;
    },
    { year: 0, quarter: 0 },
  );

  const nextQuarter =
    lastQuarter.quarter === 4
      ? { year: lastQuarter.year + 1, quarter: 1 }
      : { year: lastQuarter.year, quarter: lastQuarter.quarter + 1 };

  // Get unique line items for the active tab from the last quarter
  const lastQuarterStatements = statements.filter(
    (s) =>
      s.report === activeTab &&
      s.year === lastQuarter.year &&
      s.quarter === lastQuarter.quarter,
  );

  // De-duplicate by line_item
  const lineItemMap = new Map<string, StatementEntry>();
  for (const s of lastQuarterStatements) {
    if (!lineItemMap.has(s.line_item)) {
      lineItemMap.set(s.line_item, s);
    }
  }
  const uniqueStatements = [...lineItemMap.values()];

  function getConfig(lineItem: string): string {
    const cfg = configs.find(
      (c) => c.line_item === lineItem && c.report === activeTab,
    );
    return cfg?.method || "";
  }

  function setMethodForItem(lineItem: string, method: string) {
    setConfigs((prev) => {
      const existing = prev.findIndex(
        (c) => c.line_item === lineItem && c.report === activeTab,
      );
      if (existing >= 0) {
        const updated = [...prev];
        updated[existing] = { ...updated[existing], method };
        return updated;
      }
      return [
        ...prev,
        { report: activeTab, line_item: lineItem, method, params: null },
      ];
    });
  }

  async function handleRun() {
    const configsToSave = configs.filter((c) => c.method);
    if (configsToSave.length === 0) {
      setError("Please select at least one forecasting method");
      return;
    }
    setError("");
    setRunning(true);
    try {
      await api.put(
        `/api/v1/uploads/${uploadId}/forecast/config`,
        configsToSave,
      );
      const res = await api.post<{ PnL: ForecastResult[]; BS: ForecastResult[] }>(
        `/api/v1/uploads/${uploadId}/forecast/run`,
        {
          target_year: nextQuarter.year,
          target_quarter: nextQuarter.quarter,
        },
      );
      setResults(res);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Forecast failed");
    } finally {
      setRunning(false);
    }
  }

  function getMethodsForTab() {
    return activeTab === "PnL" ? methods.pnl : methods.bs;
  }

  function formatAmount(amount: number): string {
    return new Intl.NumberFormat("en-US", {
      minimumFractionDigits: 0,
      maximumFractionDigits: 0,
    }).format(amount);
  }

  function deltaIndicator(current: number, prior: number | null) {
    if (prior === null || prior === 0) return null;
    const pct = ((current - prior) / Math.abs(prior)) * 100;
    const color = pct >= 0 ? "text-green-600" : "text-red-600";
    const arrow = pct >= 0 ? "+" : "";
    return (
      <span className={`text-xs ${color}`}>
        {arrow}
        {pct.toFixed(1)}%
      </span>
    );
  }

  if (isLoading) return null;

  const forecastResults = results?.[activeTab] || [];

  return (
    <div className="flex-1 flex flex-col">
      <Navbar />
      <main className="flex-1 max-w-7xl mx-auto w-full px-6 py-8">
        <div className="flex items-center justify-between mb-6">
          <h1 className="text-2xl font-bold">
            Stage 2: Forecast
          </h1>
          <div className="flex gap-2">
            <button
              onClick={() => router.push(`/prepare/${uploadId}`)}
              className="px-3 py-1.5 text-sm rounded border border-gray-300 text-muted hover:bg-gray-50"
            >
              Back to Preparation
            </button>
            <button
              onClick={handleRun}
              disabled={running}
              className="px-4 py-1.5 text-sm rounded bg-secondary text-white font-medium hover:opacity-90 disabled:opacity-50"
            >
              {running ? "Running..." : "Run Forecast"}
            </button>
          </div>
        </div>

        {error && (
          <div className="mb-4 p-3 bg-red-50 text-red-700 text-sm rounded">
            {error}
          </div>
        )}

        {/* Tabs */}
        <div className="flex border-b mb-6">
          {(["PnL", "BS"] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab)}
              className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
                activeTab === tab
                  ? "border-primary text-primary"
                  : "border-transparent text-muted hover:text-heading"
              }`}
            >
              {tab === "PnL" ? "Income Statement" : "Balance Sheet"}
            </button>
          ))}
        </div>

        {lastQuarter.year === 0 ? (
          <div className="text-center text-muted py-12">
            <p>No analyzed data found.</p>
            <button
              onClick={() => router.push(`/prepare/${uploadId}`)}
              className="mt-2 text-primary hover:underline"
            >
              Go back to Preparation
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-6">
            {/* Actuals table */}
            <div className="border rounded-lg overflow-hidden">
              <div className="bg-gray-50 px-4 py-3 border-b">
                <h2 className="font-semibold text-heading">
                  Q{lastQuarter.quarter} {lastQuarter.year} (Actual)
                </h2>
              </div>
              <div className="overflow-auto max-h-[600px]">
                <table className="w-full text-sm">
                  <thead className="bg-gray-50 sticky top-0">
                    <tr>
                      <th className="text-left px-4 py-2 font-medium text-muted">
                        Line Item
                      </th>
                      <th className="text-right px-4 py-2 font-medium text-muted">
                        Amount
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {uniqueStatements.map((s) => (
                      <tr
                        key={s.line_item}
                        className="border-t hover:bg-gray-50"
                      >
                        <td className="px-4 py-2">{s.line_item}</td>
                        <td className="px-4 py-2 text-right font-mono">
                          {formatAmount(s.amount)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Forecast table */}
            <div className="border rounded-lg overflow-hidden">
              <div className="bg-gray-50 px-4 py-3 border-b">
                <h2 className="font-semibold text-heading">
                  Q{nextQuarter.quarter} {nextQuarter.year} (Forecast)
                </h2>
              </div>
              <div className="overflow-auto max-h-[600px]">
                <table className="w-full text-sm">
                  <thead className="bg-gray-50 sticky top-0">
                    <tr>
                      <th className="text-left px-4 py-2 font-medium text-muted">
                        Line Item
                      </th>
                      <th className="text-left px-4 py-2 font-medium text-muted">
                        Method
                      </th>
                      <th className="text-right px-4 py-2 font-medium text-muted">
                        Forecast
                      </th>
                      <th className="text-right px-4 py-2 font-medium text-muted">
                        Change
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {uniqueStatements.map((s) => {
                      const result = forecastResults.find(
                        (r) => r.line_item === s.line_item,
                      );
                      return (
                        <tr
                          key={s.line_item}
                          className="border-t hover:bg-gray-50"
                        >
                          <td className="px-4 py-2">{s.line_item}</td>
                          <td className="px-4 py-2">
                            <select
                              value={getConfig(s.line_item)}
                              onChange={(e) =>
                                setMethodForItem(s.line_item, e.target.value)
                              }
                              className="text-xs border border-gray-300 rounded px-1 py-0.5 w-full"
                            >
                              <option value="">Select method...</option>
                              {getMethodsForTab().map((m) => (
                                <option key={m.id} value={m.id}>
                                  {m.name}
                                </option>
                              ))}
                            </select>
                          </td>
                          <td className="px-4 py-2 text-right font-mono">
                            {result ? formatAmount(result.amount) : "--"}
                          </td>
                          <td className="px-4 py-2 text-right">
                            {result
                              ? deltaIndicator(result.amount, s.amount)
                              : null}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
