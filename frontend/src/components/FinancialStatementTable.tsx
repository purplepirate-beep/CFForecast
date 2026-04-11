"use client";

import type { ForecastMethod } from "@/lib/types";

// ── Public types ──────────────────────────────────────────────────────────────

export interface LineItem {
  line_item: string;
  class_name?: string | null;
  sub_class?: string | null;
}

export interface FinancialStatementTableProps {
  /** Master list of line items (carries classification metadata) */
  lineItems: LineItem[];
  /** Amounts to display — keyed by line_item string */
  amounts: Record<string, number | undefined>;
  report: "PnL" | "BS";
  /** Tax rate 0–1 (P&L only). Used to compute Tax Expense and Net Profit. */
  taxRate?: number;
  /** When provided, method dropdowns are rendered next to each line item */
  methods?: ForecastMethod[];
  getMethod?: (lineItem: string) => string;
  onMethodChange?: (lineItem: string, method: string) => void;
}

// ── Classification helpers ────────────────────────────────────────────────────

type PnLBucket = "revenue" | "cogs" | "opex" | "da" | "other";
// Tax line items from GL are excluded from section sums; Tax Expense is always
// calculated from EBT × taxRate so we get a consistent view across actuals/forecast.

function pnlBucket(item: LineItem): PnLBucket {
  const all = [item.class_name, item.sub_class, item.line_item]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();

  // Finance / below-the-line
  if (/\binterest\b|\bfinance.cost|\bfinancial.cost|\bother.income|\bother.expense\b/.test(all))
    return "other";

  // Revenue
  if (/\brevenue\b|\bsales\b|\bturnover\b|\bincome\b|\bgain\b/.test(all)) return "revenue";

  // Cost of Sales
  if (/\bcost.of.sales\b|\bcost.of.goods\b|\bcogs\b|\bdirect.cost\b/.test(all)) return "cogs";

  // D&A (subset of operating expenses — kept separate for EBITDA calc)
  if (/\bdepreciation\b|\bamortization\b|\bamortisation\b/.test(all)) return "da";

  return "opex";
}

type BSBucket = "ca" | "nca" | "cl" | "ncl" | "eq";

function bsBucket(item: LineItem): BSBucket {
  const cls = (item.class_name ?? "").toLowerCase();
  const sub = (item.sub_class ?? "").toLowerCase();
  const all = [cls, sub, item.line_item].filter(Boolean).join(" ").toLowerCase();

  if (/\basset/.test(cls)) {
    if (/non.current|long.term|fixed|intangib|goodwill|investment/.test(sub)) return "nca";
    if (/\bcurrent\b/.test(sub)) return "ca";
    // Keyword fallback on full text
    if (/fixed|plant|property|equipment|ppe|intangib|goodwill|investment/.test(all)) return "nca";
    return "ca";
  }
  if (/liabilit/.test(cls)) {
    if (/non.current|long.term/.test(sub)) return "ncl";
    if (/\bcurrent\b/.test(sub)) return "cl";
    if (/loan|debt|bond|mortgage|borrow/.test(all)) return "ncl";
    return "cl";
  }
  if (/equity/.test(cls)) return "eq";

  // Pure keyword fallback for files with no class info
  if (/cash|bank|receiv|inventor|prepa/.test(all)) return "ca";
  if (/payable|accru|deferred.rev/.test(all)) return "cl";
  if (/loan|debt|bond|mortgage/.test(all)) return "ncl";
  if (/capital|retained|reserve|equity/.test(all)) return "eq";
  if (/fixed|plant|property|equipment|intangib|goodwill/.test(all)) return "nca";
  return "ca";
}

// ── Number formatting (accounting convention) ─────────────────────────────────

function fmt(n: number | undefined): string {
  if (n === undefined || n === null || isNaN(n as number)) return "—";
  const abs = Math.abs(n);
  const s = new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(abs);
  return n < 0 ? `(${s})` : s;
}

// ── Internal render-row DSL ───────────────────────────────────────────────────

type RenderRow =
  | { kind: "major_header"; label: string }
  | { kind: "section_header"; label: string }
  | { kind: "item"; lineItem: string; amount: number | undefined }
  | { kind: "subtotal"; label: string; amount: number }
  | { kind: "derived"; label: string; amount: number; emphasis: "normal" | "accent" | "strong" }
  | { kind: "spacer" };

// ── Build P&L rows ────────────────────────────────────────────────────────────

function buildPnLRows(
  lineItems: LineItem[],
  amounts: Record<string, number | undefined>,
  taxRate: number,
): RenderRow[] {
  const groups: Record<PnLBucket, LineItem[]> = {
    revenue: [], cogs: [], opex: [], da: [], other: [],
  };

  for (const item of lineItems) {
    // Exclude GL tax line items — Tax Expense is always the calculated row
    const all = [item.class_name, item.sub_class, item.line_item]
      .filter(Boolean).join(" ").toLowerCase();
    if (/\btax.expense\b|\bincome.tax\b|\bprovision.for.tax\b/.test(all)) continue;
    groups[pnlBucket(item)].push(item);
  }

  const getAmt = (i: LineItem) => amounts[i.line_item];
  const sumBucket = (b: PnLBucket) =>
    groups[b].reduce((s, i) => s + (amounts[i.line_item] ?? 0), 0);

  const revTotal  = sumBucket("revenue");
  const cogsTotal = sumBucket("cogs");
  const opexTotal = sumBucket("opex");
  const daTotal   = sumBucket("da");
  const otherTotal = sumBucket("other");

  const grossProfit = revTotal - cogsTotal;
  const totalOpEx   = opexTotal + daTotal;
  const ebit        = grossProfit - totalOpEx;
  const ebitda      = ebit + daTotal;          // add back D&A
  const ebt         = ebit + otherTotal;
  const taxExpense  = Math.max(0, ebt) * taxRate;
  const netProfit   = ebt - taxExpense;

  const rows: RenderRow[] = [];

  // ── Revenue ────────────────────────────────────────────────────────────────
  if (groups.revenue.length) {
    rows.push({ kind: "section_header", label: "Revenue" });
    for (const i of groups.revenue)
      rows.push({ kind: "item", lineItem: i.line_item, amount: getAmt(i) });
    rows.push({ kind: "subtotal", label: "Total Revenue", amount: revTotal });
    rows.push({ kind: "spacer" });
  }

  // ── Cost of Sales ──────────────────────────────────────────────────────────
  if (groups.cogs.length) {
    rows.push({ kind: "section_header", label: "Cost of Sales" });
    for (const i of groups.cogs)
      rows.push({ kind: "item", lineItem: i.line_item, amount: getAmt(i) });
    rows.push({ kind: "subtotal", label: "Total Cost of Sales", amount: cogsTotal });
    rows.push({ kind: "spacer" });
  }

  rows.push({ kind: "derived", label: "Gross Profit", amount: grossProfit, emphasis: "accent" });
  rows.push({ kind: "spacer" });

  // ── Operating Expenses ─────────────────────────────────────────────────────
  if (groups.opex.length) {
    rows.push({ kind: "section_header", label: "Operating Expenses" });
    for (const i of groups.opex)
      rows.push({ kind: "item", lineItem: i.line_item, amount: getAmt(i) });
    rows.push({ kind: "subtotal", label: "Total Operating Expenses", amount: opexTotal });
    rows.push({ kind: "spacer" });
  }

  // ── Depreciation & Amortisation ────────────────────────────────────────────
  if (groups.da.length) {
    rows.push({ kind: "section_header", label: "Depreciation & Amortisation" });
    for (const i of groups.da)
      rows.push({ kind: "item", lineItem: i.line_item, amount: getAmt(i) });
    rows.push({ kind: "subtotal", label: "Total D&A", amount: daTotal });
    rows.push({ kind: "spacer" });
  }

  // EBITDA / EBIT
  rows.push({ kind: "derived", label: "EBITDA", amount: ebitda, emphasis: "normal" });
  rows.push({ kind: "derived", label: "EBIT  (Operating Profit)", amount: ebit, emphasis: "normal" });
  rows.push({ kind: "spacer" });

  // ── Other Income / (Expense) ───────────────────────────────────────────────
  if (groups.other.length) {
    rows.push({ kind: "section_header", label: "Other Income / (Expense)" });
    for (const i of groups.other)
      rows.push({ kind: "item", lineItem: i.line_item, amount: getAmt(i) });
    rows.push({ kind: "subtotal", label: "Total Other", amount: otherTotal });
    rows.push({ kind: "spacer" });
  }

  rows.push({ kind: "derived", label: "EBT  (Earnings Before Tax)", amount: ebt, emphasis: "normal" });
  rows.push({ kind: "spacer" });

  // Tax Expense — always calculated
  rows.push({ kind: "item", lineItem: "__tax__", amount: -taxExpense });
  rows.push({ kind: "spacer" });

  rows.push({ kind: "derived", label: "Net Profit", amount: netProfit, emphasis: "strong" });

  return rows;
}

// ── Build BS rows ─────────────────────────────────────────────────────────────

function buildBSRows(
  lineItems: LineItem[],
  amounts: Record<string, number | undefined>,
): RenderRow[] {
  const groups: Record<BSBucket, LineItem[]> = {
    ca: [], nca: [], cl: [], ncl: [], eq: [],
  };

  for (const item of lineItems) groups[bsBucket(item)].push(item);

  const getAmt = (i: LineItem) => amounts[i.line_item];
  const sumBucket = (b: BSBucket) =>
    groups[b].reduce((s, i) => s + (amounts[i.line_item] ?? 0), 0);

  const caTotal  = sumBucket("ca");
  const ncaTotal = sumBucket("nca");
  const clTotal  = sumBucket("cl");
  const nclTotal = sumBucket("ncl");
  const eqTotal  = sumBucket("eq");
  const totalAssets = caTotal + ncaTotal;
  const totalLiab   = clTotal + nclTotal;
  const totalLiabEq = totalLiab + eqTotal;

  const rows: RenderRow[] = [];

  // ── Assets ─────────────────────────────────────────────────────────────────
  rows.push({ kind: "major_header", label: "ASSETS" });

  if (groups.ca.length) {
    rows.push({ kind: "section_header", label: "Current Assets" });
    for (const i of groups.ca)
      rows.push({ kind: "item", lineItem: i.line_item, amount: getAmt(i) });
    rows.push({ kind: "subtotal", label: "Total Current Assets", amount: caTotal });
    rows.push({ kind: "spacer" });
  }

  if (groups.nca.length) {
    rows.push({ kind: "section_header", label: "Non-Current Assets" });
    for (const i of groups.nca)
      rows.push({ kind: "item", lineItem: i.line_item, amount: getAmt(i) });
    rows.push({ kind: "subtotal", label: "Total Non-Current Assets", amount: ncaTotal });
    rows.push({ kind: "spacer" });
  }

  rows.push({ kind: "derived", label: "TOTAL ASSETS", amount: totalAssets, emphasis: "strong" });
  rows.push({ kind: "spacer" });

  // ── Liabilities ────────────────────────────────────────────────────────────
  rows.push({ kind: "major_header", label: "LIABILITIES & EQUITY" });

  if (groups.cl.length) {
    rows.push({ kind: "section_header", label: "Current Liabilities" });
    for (const i of groups.cl)
      rows.push({ kind: "item", lineItem: i.line_item, amount: getAmt(i) });
    rows.push({ kind: "subtotal", label: "Total Current Liabilities", amount: clTotal });
    rows.push({ kind: "spacer" });
  }

  if (groups.ncl.length) {
    rows.push({ kind: "section_header", label: "Non-Current Liabilities" });
    for (const i of groups.ncl)
      rows.push({ kind: "item", lineItem: i.line_item, amount: getAmt(i) });
    rows.push({ kind: "subtotal", label: "Total Non-Current Liabilities", amount: nclTotal });
    rows.push({ kind: "spacer" });
  }

  rows.push({ kind: "derived", label: "Total Liabilities", amount: totalLiab, emphasis: "normal" });
  rows.push({ kind: "spacer" });

  // ── Equity ─────────────────────────────────────────────────────────────────
  if (groups.eq.length) {
    rows.push({ kind: "section_header", label: "Equity" });
    for (const i of groups.eq)
      rows.push({ kind: "item", lineItem: i.line_item, amount: getAmt(i) });
    rows.push({ kind: "subtotal", label: "Total Equity", amount: eqTotal });
    rows.push({ kind: "spacer" });
  }

  rows.push({ kind: "derived", label: "TOTAL LIABILITIES & EQUITY", amount: totalLiabEq, emphasis: "strong" });

  return rows;
}

// ── Component ─────────────────────────────────────────────────────────────────

export default function FinancialStatementTable({
  lineItems,
  amounts,
  report,
  taxRate = 0.4,
  methods,
  getMethod,
  onMethodChange,
}: FinancialStatementTableProps) {
  const rows =
    report === "PnL"
      ? buildPnLRows(lineItems, amounts, taxRate)
      : buildBSRows(lineItems, amounts);

  const hasMethods = !!methods && !!onMethodChange;
  const cols = hasMethods ? 3 : 2;

  // Style maps
  const emphasisClass: Record<"normal" | "accent" | "strong", string> = {
    normal:  "bg-gray-100 text-[#032147]",
    accent:  "bg-[#ecad0a]/10 text-[#032147]",
    strong:  "bg-[#032147] text-white",
  };
  const emphasisAmtClass: Record<"normal" | "accent" | "strong", string> = {
    normal:  "text-[#032147]",
    accent:  "text-[#032147]",
    strong:  "text-white",
  };

  return (
    <table className="w-full text-sm border-collapse">
      <tbody>
        {rows.map((row, idx) => {
          switch (row.kind) {

            // ── Spacer ──────────────────────────────────────────────────────
            case "spacer":
              return <tr key={idx}><td colSpan={cols} className="h-2" /></tr>;

            // ── Major header (ASSETS / LIABILITIES & EQUITY) ────────────────
            case "major_header":
              return (
                <tr key={idx} className="bg-[#209dd7]">
                  <td
                    colSpan={cols}
                    className="px-4 py-2 text-white font-bold text-xs tracking-widest uppercase"
                  >
                    {row.label}
                  </td>
                </tr>
              );

            // ── Section header ───────────────────────────────────────────────
            case "section_header":
              return (
                <tr key={idx} className="bg-gray-50">
                  <td
                    colSpan={cols}
                    className="px-4 py-1.5 text-[#888888] font-semibold text-xs uppercase tracking-wide"
                  >
                    {row.label}
                  </td>
                </tr>
              );

            // ── Line item ────────────────────────────────────────────────────
            case "item": {
              const isTax = row.lineItem === "__tax__";
              return (
                <tr key={idx} className="border-t border-gray-100 hover:bg-gray-50">
                  <td className="px-4 py-1.5 pl-8">
                    {isTax
                      ? <span className="italic text-[#888888]">
                          Tax Expense ({(taxRate * 100).toFixed(0)}%)
                        </span>
                      : row.lineItem}
                  </td>
                  {hasMethods && !isTax && (
                    <td className="px-2 py-1 w-40">
                      <select
                        value={getMethod?.(row.lineItem) ?? "straight_line"}
                        onChange={(e) => onMethodChange?.(row.lineItem, e.target.value)}
                        className="text-xs border border-gray-300 rounded px-1.5 py-0.5 w-full bg-white"
                      >
                        {methods!.map((m) => (
                          <option key={m.id} value={m.id}>{m.name}</option>
                        ))}
                      </select>
                    </td>
                  )}
                  {hasMethods && isTax && <td />}
                  <td className="px-4 py-1.5 text-right font-mono tabular-nums">
                    {fmt(row.amount)}
                  </td>
                </tr>
              );
            }

            // ── Subtotal ─────────────────────────────────────────────────────
            case "subtotal":
              return (
                <tr key={idx} className="border-t border-gray-300">
                  <td className="px-4 py-1.5 pl-8 font-semibold text-[#032147]">
                    {row.label}
                  </td>
                  {hasMethods && <td />}
                  <td className="px-4 py-1.5 text-right font-mono font-semibold tabular-nums text-[#032147] border-t border-gray-400">
                    {fmt(row.amount)}
                  </td>
                </tr>
              );

            // ── Derived / calculated total ────────────────────────────────────
            case "derived":
              return (
                <tr key={idx} className={emphasisClass[row.emphasis]}>
                  <td className="px-4 py-2 font-bold">
                    {row.label}
                  </td>
                  {hasMethods && <td />}
                  <td
                    className={`px-4 py-2 text-right font-mono font-bold tabular-nums ${emphasisAmtClass[row.emphasis]}`}
                  >
                    {fmt(row.amount)}
                  </td>
                </tr>
              );

            default:
              return null;
          }
        })}
      </tbody>
    </table>
  );
}
