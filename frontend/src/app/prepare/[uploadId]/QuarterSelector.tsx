"use client";

import type { QuarterInfo } from "@/lib/types";

interface Props {
  quarters: QuarterInfo[];
  selected: QuarterInfo[];
  onSelectionChange: (selected: QuarterInfo[]) => void;
  onAnalyze: () => void;
  analyzing: boolean;
}

export default function QuarterSelector({
  quarters,
  selected,
  onSelectionChange,
  onAnalyze,
  analyzing,
}: Props) {
  function isSelected(q: QuarterInfo) {
    return selected.some((s) => s.year === q.year && s.quarter === q.quarter);
  }

  function toggle(q: QuarterInfo) {
    if (isSelected(q)) {
      onSelectionChange(
        selected.filter((s) => !(s.year === q.year && s.quarter === q.quarter)),
      );
    } else {
      onSelectionChange([...selected, q]);
    }
  }

  function selectAll() {
    onSelectionChange([...quarters]);
  }

  function selectNone() {
    onSelectionChange([]);
  }

  // Group quarters by year
  const byYear: Record<number, QuarterInfo[]> = {};
  for (const q of quarters) {
    if (!byYear[q.year]) byYear[q.year] = [];
    byYear[q.year].push(q);
  }

  return (
    <div className="bg-white rounded-lg border p-6">
      <h2 className="text-lg font-semibold mb-4">
        Select Quarters to Analyze
      </h2>
      <p className="text-sm text-muted mb-4">
        Choose which calendar quarters from the GL data to include in the
        analysis. The data will be grouped into Balance Sheet and Income
        Statement format.
      </p>

      <div className="flex gap-2 mb-4">
        <button
          onClick={selectAll}
          className="text-xs text-primary hover:underline"
        >
          Select all
        </button>
        <span className="text-muted">|</span>
        <button
          onClick={selectNone}
          className="text-xs text-primary hover:underline"
        >
          Clear
        </button>
      </div>

      <div className="space-y-4">
        {Object.entries(byYear)
          .sort(([a], [b]) => Number(a) - Number(b))
          .map(([year, qs]) => (
            <div key={year}>
              <h3 className="text-sm font-medium text-heading mb-2">{year}</h3>
              <div className="flex gap-3">
                {qs
                  .sort((a, b) => a.quarter - b.quarter)
                  .map((q) => (
                    <button
                      key={q.label}
                      onClick={() => toggle(q)}
                      className={`px-4 py-2 rounded border text-sm font-medium transition-colors ${
                        isSelected(q)
                          ? "bg-primary text-white border-primary"
                          : "bg-white text-heading border-gray-300 hover:border-primary"
                      }`}
                    >
                      {q.label}
                    </button>
                  ))}
              </div>
            </div>
          ))}
      </div>

      <div className="mt-6">
        <button
          onClick={onAnalyze}
          disabled={analyzing || selected.length === 0}
          className="px-6 py-2 bg-secondary text-white rounded font-medium hover:opacity-90 disabled:opacity-50"
        >
          {analyzing
            ? "Analyzing..."
            : `Analyze ${selected.length} Quarter${selected.length !== 1 ? "s" : ""}`}
        </button>
      </div>
    </div>
  );
}
