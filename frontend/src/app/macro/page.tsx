"use client";

import { useEffect, useState } from "react";
import { fetchMacroOverview } from "@/lib/api";
import type { MacroOverviewItem } from "@/types";
import { Card, CardBody } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { EmptyState, ErrorBanner } from "@/components/ui/EmptyState";

const CATEGORY_LABELS: Record<string, string> = {
  all: "All",
  rates: "Rates",
  inflation: "Inflation",
  growth: "Growth",
  labor: "Labor",
  fx: "FX",
  commodities: "Commodities",
};

type BadgeVariant = "default" | "indigo" | "green" | "red" | "yellow" | "orange" | "blue" | "purple" | "gray";

function categoryVariant(cat: string): BadgeVariant {
  switch (cat) {
    case "rates":       return "indigo";
    case "inflation":   return "orange";
    case "growth":      return "green";
    case "labor":       return "blue";
    case "fx":          return "purple";
    case "commodities": return "yellow";
    default:            return "gray";
  }
}

function TrendIcon({ trend }: { trend: string }) {
  if (trend === "up") {
    return (
      <svg className="w-4 h-4 text-emerald-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 19.5l15-15m0 0H8.25m11.25 0v11.25" />
      </svg>
    );
  }
  if (trend === "down") {
    return (
      <svg className="w-4 h-4 text-red-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 4.5l15 15m0 0V8.25m0 11.25H8.25" />
      </svg>
    );
  }
  return <span className="w-4 h-4 flex items-center justify-center text-gray-600 text-xs">—</span>;
}

function MacroCard({ item }: { item: MacroOverviewItem }) {
  const formattedValue = item.latest_value != null
    ? item.latest_value.toFixed(2)
    : "—";

  const absChange = item.change != null ? Math.abs(item.change).toFixed(3) : null;
  const changeSign = item.change != null && item.change >= 0 ? "+" : "";

  return (
    <Card className="h-full">
        <CardBody className="flex flex-col gap-3">
          <div className="flex items-start justify-between gap-2">
            <p className="text-xs text-gray-400 font-medium leading-snug flex-1">{item.name}</p>
            <Badge variant={categoryVariant(item.category)} size="sm" className="shrink-0">
              {item.category}
            </Badge>
          </div>

          <div className="flex items-end justify-between gap-2">
            <div className="min-w-0">
              <span className="text-2xl font-bold text-white tabular-nums">{formattedValue}</span>
              <span className="text-sm text-gray-500 ml-1.5">{item.unit}</span>
            </div>
            <div className="flex items-center gap-1 shrink-0">
              <TrendIcon trend={item.trend} />
              {absChange && (
                <span
                  className={`text-xs font-semibold tabular-nums ${
                    item.trend === "up" ? "text-emerald-400" :
                    item.trend === "down" ? "text-red-400" : "text-gray-500"
                  }`}
                >
                  {changeSign}{item.change?.toFixed(3)}
                </span>
              )}
            </div>
          </div>

          {item.latest_date && (
            <p className="text-xs text-gray-600">
              as of{" "}
              {new Date(item.latest_date + "T00:00:00").toLocaleDateString("en-US", {
                month: "short",
                day: "numeric",
                year: "numeric",
              })}
            </p>
          )}
        </CardBody>
      </Card>
  );
}

export default function MacroPage() {
  const [items, setItems] = useState<MacroOverviewItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeCategory, setActiveCategory] = useState("all");

  useEffect(() => {
    fetchMacroOverview()
      .then(setItems)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Failed to load macro data"))
      .finally(() => setLoading(false));
  }, []);

  const presentCategories = ["all", ...Array.from(new Set(items.map((i) => i.category)))];
  const filtered = activeCategory === "all"
    ? items
    : items.filter((item) => item.category === activeCategory);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="w-8 h-8 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  if (error) return <ErrorBanner message={error} />;

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <h2 className="text-xl font-bold text-white">Macro Dashboard</h2>
          <p className="text-sm text-gray-400 mt-0.5">
            {items.length} indicator{items.length !== 1 ? "s" : ""} tracked via FRED
          </p>
        </div>
      </div>

      {/* Category filter */}
      <div className="flex items-center gap-2 flex-wrap">
        {presentCategories.map((cat) => (
          <button
            key={cat}
            onClick={() => setActiveCategory(cat)}
            className={`px-3 py-1.5 rounded-full text-xs font-semibold transition-colors ${
              activeCategory === cat
                ? "bg-indigo-600 text-white"
                : "bg-gray-800 text-gray-400 hover:bg-gray-700 hover:text-gray-200"
            }`}
          >
            {CATEGORY_LABELS[cat] ?? cat}
          </button>
        ))}
      </div>

      {filtered.length === 0 ? (
        <EmptyState
          title="No macro data"
          description="Run backfill to populate macro indicators from FRED."
        />
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {filtered.map((item) => (
            <MacroCard key={item.factor_key} item={item} />
          ))}
        </div>
      )}
    </div>
  );
}
