"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Navbar from "@/components/Navbar";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/api";
import type { QuarterInfo, MappingsResponse, AccountMapping } from "@/lib/types";
import QuarterSelector from "./QuarterSelector";
import MappingCanvas from "./MappingCanvas";

type Step = "quarters" | "mapping";

export default function PreparePage() {
  const { uploadId } = useParams<{ uploadId: string }>();
  const { email, isLoading } = useAuth();
  const router = useRouter();
  const [step, setStep] = useState<Step>("quarters");
  const [quarters, setQuarters] = useState<QuarterInfo[]>([]);
  const [selected, setSelected] = useState<QuarterInfo[]>([]);
  const [mappings, setMappings] = useState<MappingsResponse | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!isLoading && !email) router.replace("/login");
  }, [isLoading, email, router]);

  useEffect(() => {
    if (!email) return;
    api
      .get<QuarterInfo[]>(`/api/v1/uploads/${uploadId}/quarters`)
      .then(setQuarters)
      .catch(() => {});
  }, [email, uploadId]);

  const loadMappings = useCallback(async () => {
    try {
      const data = await api.get<MappingsResponse>(
        `/api/v1/uploads/${uploadId}/mappings`,
      );
      setMappings(data);
    } catch {
      // ignore
    }
  }, [uploadId]);

  useEffect(() => {
    if (email) loadMappings();
  }, [email, loadMappings]);

  async function handleAnalyze() {
    if (selected.length === 0) {
      setError("Please select at least one quarter");
      return;
    }
    setError("");
    setAnalyzing(true);
    try {
      await api.post(`/api/v1/uploads/${uploadId}/analyze`, {
        quarters: selected,
      });
      setStep("mapping");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Analysis failed");
    } finally {
      setAnalyzing(false);
    }
  }

  async function handleMappingChange(updates: AccountMapping[]) {
    const body = updates.map((u) => ({
      account_key: u.account_key,
      report: u.report,
      line_item: u.line_item,
      class_name: u.class_name,
      sub_class: u.sub_class,
    }));
    await api.put(`/api/v1/uploads/${uploadId}/mappings`, body);
    await loadMappings();
  }

  async function handleResetMappings() {
    await api.post(`/api/v1/uploads/${uploadId}/mappings/reset`);
    await loadMappings();
  }

  async function handleContinue() {
    // Re-analyze with current mappings
    if (selected.length > 0) {
      await api.post(`/api/v1/uploads/${uploadId}/analyze`, {
        quarters: selected,
      });
    }
    router.push(`/forecast/${uploadId}`);
  }

  if (isLoading) return null;

  return (
    <div className="flex-1 flex flex-col">
      <Navbar />
      <main className="flex-1 flex flex-col max-w-7xl mx-auto w-full px-6 py-8">
        <div className="flex items-center justify-between mb-6">
          <h1 className="text-2xl font-bold">
            Stage 1: Preparation
          </h1>
          <div className="flex gap-2">
            <button
              onClick={() => setStep("quarters")}
              className={`px-3 py-1.5 text-sm rounded font-medium ${
                step === "quarters"
                  ? "bg-primary text-white"
                  : "bg-gray-100 text-muted"
              }`}
            >
              1. Select Quarters
            </button>
            <button
              onClick={() => setStep("mapping")}
              className={`px-3 py-1.5 text-sm rounded font-medium ${
                step === "mapping"
                  ? "bg-primary text-white"
                  : "bg-gray-100 text-muted"
              }`}
            >
              2. Account Mapping
            </button>
          </div>
        </div>

        {error && (
          <div className="mb-4 p-3 bg-red-50 text-red-700 text-sm rounded">
            {error}
          </div>
        )}

        {step === "quarters" && (
          <QuarterSelector
            quarters={quarters}
            selected={selected}
            onSelectionChange={setSelected}
            onAnalyze={handleAnalyze}
            analyzing={analyzing}
          />
        )}

        {step === "mapping" && mappings && (
          <div className="flex-1 flex flex-col">
            <div className="flex items-center justify-between mb-4">
              <p className="text-sm text-muted">
                Drag accounts to remap them to different financial statement
                line items.
              </p>
              <div className="flex gap-2">
                <button
                  onClick={handleResetMappings}
                  className="px-3 py-1.5 text-sm rounded border border-gray-300 text-muted hover:bg-gray-50"
                >
                  Reset to Defaults
                </button>
                <button
                  onClick={handleContinue}
                  className="px-4 py-1.5 text-sm rounded bg-secondary text-white font-medium hover:opacity-90"
                >
                  Save & Continue to Forecast
                </button>
              </div>
            </div>
            <MappingCanvas
              mappings={mappings}
              onMappingChange={handleMappingChange}
            />
          </div>
        )}
      </main>
    </div>
  );
}
