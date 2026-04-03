"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { AccountMapping, MappingsResponse } from "@/lib/types";

interface Props {
  mappings: MappingsResponse;
  onMappingChange: (updates: AccountMapping[]) => void;
}

interface Position {
  x: number;
  y: number;
}

export default function MappingCanvas({ mappings, onMappingChange }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const leftRefs = useRef<Map<number, HTMLDivElement>>(new Map());
  const rightRefs = useRef<Map<string, HTMLDivElement>>(new Map());
  const [positions, setPositions] = useState<{
    left: Map<number, Position>;
    right: Map<string, Position>;
  }>({ left: new Map(), right: new Map() });
  const [activeTab, setActiveTab] = useState<"BS" | "PnL">("PnL");
  const [draggingAccount, setDraggingAccount] = useState<number | null>(null);
  const [dropTarget, setDropTarget] = useState<string | null>(null);

  const filtered = mappings.accounts.filter((a) => a.report === activeTab);
  const lineItems = mappings.line_items[activeTab] || [];

  const computePositions = useCallback(() => {
    if (!containerRef.current) return;
    const containerRect = containerRef.current.getBoundingClientRect();

    const left = new Map<number, Position>();
    leftRefs.current.forEach((el, key) => {
      const rect = el.getBoundingClientRect();
      left.set(key, {
        x: rect.right - containerRect.left,
        y: rect.top + rect.height / 2 - containerRect.top,
      });
    });

    const right = new Map<string, Position>();
    rightRefs.current.forEach((el, key) => {
      const rect = el.getBoundingClientRect();
      right.set(key, {
        x: rect.left - containerRect.left,
        y: rect.top + rect.height / 2 - containerRect.top,
      });
    });

    setPositions({ left, right });
  }, []);

  useLayoutEffect(() => {
    computePositions();
  }, [computePositions, mappings, activeTab]);

  useEffect(() => {
    const observer = new ResizeObserver(computePositions);
    if (containerRef.current) observer.observe(containerRef.current);
    window.addEventListener("scroll", computePositions, true);
    return () => {
      observer.disconnect();
      window.removeEventListener("scroll", computePositions, true);
    };
  }, [computePositions]);

  function handleDragStart(accountKey: number) {
    setDraggingAccount(accountKey);
  }

  function handleDragOver(e: React.DragEvent, lineItem: string) {
    e.preventDefault();
    setDropTarget(lineItem);
  }

  function handleDragLeave() {
    setDropTarget(null);
  }

  function handleDrop(lineItem: string) {
    if (draggingAccount === null) return;

    const account = mappings.accounts.find(
      (a) => a.account_key === draggingAccount,
    );
    if (!account) return;

    const updated: AccountMapping = {
      ...account,
      line_item: lineItem,
      is_customized: true,
    };
    onMappingChange([updated]);
    setDraggingAccount(null);
    setDropTarget(null);
  }

  function handleDragEnd() {
    setDraggingAccount(null);
    setDropTarget(null);
  }

  function buildPath(from: Position, to: Position): string {
    const tension = Math.max(60, Math.abs(to.y - from.y) * 0.4);
    return `M ${from.x} ${from.y} C ${from.x + tension} ${from.y}, ${to.x - tension} ${to.y}, ${to.x} ${to.y}`;
  }

  // Group line items by structure (split on " > ")
  const groupedLineItems: Map<string, string[]> = new Map();
  for (const li of lineItems) {
    const parts = li.split(" > ");
    const group = parts[0];
    if (!groupedLineItems.has(group)) groupedLineItems.set(group, []);
    groupedLineItems.get(group)!.push(li);
  }

  return (
    <div className="flex-1 flex flex-col border rounded-lg bg-white overflow-hidden">
      {/* Tabs */}
      <div className="flex border-b">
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

      {/* Canvas */}
      <div
        ref={containerRef}
        className="flex-1 relative flex min-h-[500px] overflow-auto"
      >
        {/* Left column: Accounts */}
        <div className="w-[280px] shrink-0 border-r p-3 overflow-y-auto">
          <h3 className="text-xs font-semibold text-muted uppercase tracking-wider mb-2">
            GL Accounts
          </h3>
          {filtered.map((a) => (
            <div
              key={a.account_key}
              ref={(el) => {
                if (el) leftRefs.current.set(a.account_key, el);
                else leftRefs.current.delete(a.account_key);
              }}
              draggable
              onDragStart={() => handleDragStart(a.account_key)}
              onDragEnd={handleDragEnd}
              className={`px-2 py-1.5 mb-1 text-xs rounded cursor-grab active:cursor-grabbing transition-colors ${
                a.is_customized
                  ? "bg-accent/10 border border-accent/30"
                  : "bg-gray-50 border border-gray-200"
              } ${draggingAccount === a.account_key ? "opacity-50" : ""}`}
            >
              <span className="font-mono text-muted mr-1">
                {a.account_key}
              </span>
              {a.sub_account}
            </div>
          ))}
        </div>

        {/* SVG Overlay */}
        <svg
          className="absolute inset-0 w-full h-full pointer-events-none"
          style={{ zIndex: 1 }}
        >
          <defs>
            <marker
              id="arrowhead"
              markerWidth="6"
              markerHeight="4"
              refX="6"
              refY="2"
              orient="auto"
            >
              <polygon points="0 0, 6 2, 0 4" fill="var(--color-primary)" />
            </marker>
            <marker
              id="arrowhead-custom"
              markerWidth="6"
              markerHeight="4"
              refX="6"
              refY="2"
              orient="auto"
            >
              <polygon points="0 0, 6 2, 0 4" fill="var(--color-accent)" />
            </marker>
          </defs>
          {filtered.map((a) => {
            const from = positions.left.get(a.account_key);
            const to = positions.right.get(a.line_item);
            if (!from || !to) return null;
            const isCustom = a.is_customized;
            return (
              <path
                key={a.account_key}
                d={buildPath(from, to)}
                fill="none"
                stroke={
                  isCustom ? "var(--color-accent)" : "var(--color-primary)"
                }
                strokeWidth={1.5}
                strokeOpacity={isCustom ? 0.8 : 0.3}
                markerEnd={
                  isCustom
                    ? "url(#arrowhead-custom)"
                    : "url(#arrowhead)"
                }
              />
            );
          })}
        </svg>

        {/* Right column: Line Items */}
        <div className="flex-1 p-3 overflow-y-auto" style={{ zIndex: 2 }}>
          <h3 className="text-xs font-semibold text-muted uppercase tracking-wider mb-2">
            {activeTab === "PnL" ? "Income Statement" : "Balance Sheet"} Items
          </h3>
          {[...groupedLineItems.entries()].map(([group, items]) => (
            <div key={group} className="mb-3">
              <h4 className="text-xs font-semibold text-heading mb-1">
                {group}
              </h4>
              {items.map((li) => {
                const label = li.includes(" > ")
                  ? li.split(" > ").slice(1).join(" > ")
                  : li;
                const accountCount = filtered.filter(
                  (a) => a.line_item === li,
                ).length;
                return (
                  <div
                    key={li}
                    ref={(el) => {
                      if (el) rightRefs.current.set(li, el);
                      else rightRefs.current.delete(li);
                    }}
                    onDragOver={(e) => handleDragOver(e, li)}
                    onDragLeave={handleDragLeave}
                    onDrop={() => handleDrop(li)}
                    className={`px-2 py-1.5 mb-1 text-xs rounded transition-colors ${
                      dropTarget === li
                        ? "bg-primary/10 border-2 border-primary"
                        : "bg-gray-50 border border-gray-200"
                    }`}
                  >
                    {label}
                    {accountCount > 0 && (
                      <span className="ml-1 text-muted">
                        ({accountCount})
                      </span>
                    )}
                  </div>
                );
              })}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
