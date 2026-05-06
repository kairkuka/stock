"use client";

import { useEffect, useState, useCallback } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { fetchAssetDetail, generateForecast } from "@/lib/api";
import type { AssetDetail, Forecast, Explanation, Factor, DecisionNote } from "@/types";
import { Card, CardHeader, CardBody } from "@/components/ui/Card";
import { Badge, directionVariant, riskVariant } from "@/components/ui/Badge";
import { Spinner } from "@/components/ui/Spinner";
import { AssetDetailSkeleton } from "@/components/ui/Skeleton";
import { EmptyState, ErrorBanner } from "@/components/ui/EmptyState";
import { PriceChart } from "@/components/charts/PriceChart";
import clsx from "clsx";

type TabId = "explanation" | "factors" | "notes";
type HorizonKey = "7d" | "30d" | "90d";

interface ForecastCardProps {
  label: string;
  forecast: Forecast | null;
  explanation: Explanation | null;
}

function ForecastCard({ label, forecast, explanation: _explanation }: ForecastCardProps) {
  if (!forecast) {
    return (
      <Card className="flex flex-col">
        <CardHeader>
          <span className="text-sm font-semibold text-gray-400">{label} Forecast</span>
        </CardHeader>
        <CardBody className="flex-1 flex items-center justify-center text-gray-600 text-sm">
          No forecast available
        </CardBody>
      </Card>
    );
  }

  const dirVar = directionVariant(forecast.direction);

  return (
    <Card className="flex flex-col">
      <CardHeader>
        <span className="text-sm font-semibold text-gray-300">{label} Forecast</span>
      </CardHeader>
      <CardBody className="space-y-4">
        <div className="flex items-center justify-between">
          <Badge variant={dirVar} size="md">
            {forecast.direction}
          </Badge>
          <span className="text-xs text-gray-500">
            {new Date(forecast.generated_at).toLocaleDateString()}
          </span>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div className="bg-gray-800/60 rounded-lg p-3">
            <p className="text-xs text-gray-500 mb-1">Probability</p>
            <p className="text-lg font-bold text-white">
              {(forecast.probability * 100).toFixed(1)}%
            </p>
          </div>
          <div className="bg-gray-800/60 rounded-lg p-3">
            <p className="text-xs text-gray-500 mb-1">Confidence</p>
            <p className="text-lg font-bold text-white">
              {(forecast.confidence * 100).toFixed(1)}%
            </p>
          </div>
        </div>

        <div className="bg-gray-800/60 rounded-lg p-3">
          <p className="text-xs text-gray-500 mb-2">Expected Price Range</p>
          <div className="flex items-center justify-between">
            <span className="text-sm font-semibold text-gray-200">
              ${forecast.expected_min_price.toFixed(2)}
            </span>
            <div className="flex-1 mx-3 h-1 bg-gray-700 rounded-full overflow-hidden">
              <div className="h-full bg-indigo-500 rounded-full w-full" />
            </div>
            <span className="text-sm font-semibold text-gray-200">
              ${forecast.expected_max_price.toFixed(2)}
            </span>
          </div>
        </div>
      </CardBody>
    </Card>
  );
}

interface ExplanationPanelProps {
  explanation: Explanation | null;
  horizon: string;
}

function ExplanationPanel({ explanation, horizon }: ExplanationPanelProps) {
  if (!explanation) {
    return (
      <EmptyState
        title={`No explanation for ${horizon} forecast`}
        description="Generate a forecast to get an AI explanation."
      />
    );
  }

  return (
    <div className="space-y-6">
      {/* Summary */}
      <div>
        <h4 className="text-sm font-semibold text-gray-300 mb-2">Summary</h4>
        <p className="text-sm text-gray-400 leading-relaxed">{explanation.summary}</p>
      </div>

      {/* Key Drivers */}
      {explanation.key_drivers && explanation.key_drivers.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold text-gray-300 mb-3">Key Drivers</h4>
          <ul className="space-y-2">
            {explanation.key_drivers.map((driver, i) => (
              <li key={i} className="flex items-start gap-3 bg-gray-800/40 rounded-lg p-3">
                <Badge
                  variant={directionVariant(driver.direction)}
                  size="sm"
                  className="shrink-0 mt-0.5"
                >
                  {driver.direction}
                </Badge>
                <div className="min-w-0">
                  <span className="text-xs font-semibold text-indigo-400">{driver.factor_key}</span>
                  {driver.magnitude !== undefined && (
                    <span className="text-xs text-gray-500 ml-2">
                      magnitude: {driver.magnitude.toFixed(2)}
                    </span>
                  )}
                  <p className="text-xs text-gray-400 mt-0.5">{driver.description}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Risks */}
      {explanation.risks && explanation.risks.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold text-gray-300 mb-3">Risks</h4>
          <ul className="space-y-2">
            {explanation.risks.map((risk, i) => (
              <li key={i} className="flex items-start gap-3">
                <Badge variant={riskVariant(risk.level)} size="sm" className="shrink-0 mt-0.5">
                  {risk.level}
                </Badge>
                <p className="text-sm text-gray-400">{risk.description}</p>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Confidence Notes */}
      {explanation.confidence_notes && explanation.confidence_notes.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold text-gray-300 mb-3">Confidence Notes</h4>
          <ul className="space-y-2">
            {explanation.confidence_notes.map((note, i) => (
              <li key={i} className="flex items-start gap-3">
                <span className="text-xs text-gray-500 font-medium uppercase tracking-wide mt-0.5 shrink-0 w-16">
                  {note.level}
                </span>
                <p className="text-sm text-gray-400">{note.note}</p>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

interface FactorsTableProps {
  factors: Factor[];
}

function FactorsTable({ factors }: FactorsTableProps) {
  if (!factors || factors.length === 0) {
    return (
      <EmptyState
        title="No factors available"
        description="Factor relationship data has not been configured for this asset."
      />
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-gray-800">
            {["Factor", "Relationship", "Weight", "Impact", "Description"].map((h) => (
              <th
                key={h}
                className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider"
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-800/60">
          {factors.map((f, i) => (
            <tr key={i} className="hover:bg-gray-800/30 transition-colors">
              <td className="px-4 py-3">
                <span className="font-mono text-xs text-indigo-400 bg-indigo-500/10 px-1.5 py-0.5 rounded">
                  {f.factor_key}
                </span>
              </td>
              <td className="px-4 py-3">
                <Badge
                  variant={
                    f.relationship_type === "positive" ? "green" :
                    f.relationship_type === "negative" ? "red" : "gray"
                  }
                  size="sm"
                >
                  {f.relationship_type}
                </Badge>
              </td>
              <td className="px-4 py-3">
                <div className="flex items-center gap-2">
                  <div className="w-16 h-1.5 bg-gray-700 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-indigo-500 rounded-full"
                      style={{ width: `${Math.min(100, Math.abs(f.weight) * 100)}%` }}
                    />
                  </div>
                  <span className="text-xs text-gray-300">{f.weight.toFixed(2)}</span>
                </div>
              </td>
              <td className="px-4 py-3">
                <span
                  className={clsx(
                    "text-xs font-medium",
                    f.impact > 0 ? "text-emerald-400" : f.impact < 0 ? "text-red-400" : "text-gray-400"
                  )}
                >
                  {f.impact > 0 ? "+" : ""}{f.impact.toFixed(3)}
                </span>
              </td>
              <td className="px-4 py-3">
                <span className="text-xs text-gray-400">{f.description}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function noteTypeVariant(noteType: string) {
  switch (noteType) {
    case "observation": return "blue" as const;
    case "decision":    return "indigo" as const;
    case "hypothesis":  return "purple" as const;
    case "mistake":     return "red" as const;
    case "review":      return "yellow" as const;
    default:            return "gray" as const;
  }
}

interface DecisionNotesPanelProps {
  notes: DecisionNote[];
  symbol: string;
}

function DecisionNotesPanel({ notes, symbol }: DecisionNotesPanelProps) {
  if (notes.length === 0) {
    return (
      <div className="py-6 text-center">
        <p className="text-sm text-gray-500">No journal notes for {symbol} yet.</p>
        <Link
          href="/journal"
          className="inline-flex items-center gap-1.5 mt-2 text-xs text-indigo-400 hover:text-indigo-300 transition-colors"
        >
          <svg className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
          </svg>
          Add a note in Journal
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {notes.slice(0, 5).map((note) => (
        <div key={note.id} className="flex items-start gap-3 bg-gray-800/40 rounded-lg p-3">
          <Badge variant={noteTypeVariant(note.note_type)} size="sm" className="shrink-0 mt-0.5">
            {note.note_type}
          </Badge>
          <div className="flex-1 min-w-0">
            <p className="text-xs font-semibold text-gray-200 truncate">{note.title}</p>
            <p className="text-xs text-gray-500 mt-0.5 line-clamp-2 leading-relaxed">{note.content}</p>
            {note.tags && note.tags.length > 0 && (
              <div className="flex flex-wrap gap-1 mt-1.5">
                {note.tags.map((tag) => (
                  <span key={tag} className="text-xs text-gray-600 bg-gray-800 px-1 py-0.5 rounded">
                    #{tag}
                  </span>
                ))}
              </div>
            )}
          </div>
          <span className="text-xs text-gray-700 shrink-0">
            {new Date(note.created_at).toLocaleDateString()}
          </span>
        </div>
      ))}
      {notes.length > 5 && (
        <Link
          href="/journal"
          className="block text-center text-xs text-indigo-400 hover:text-indigo-300 transition-colors pt-1"
        >
          View all {notes.length} notes →
        </Link>
      )}
    </div>
  );
}

export default function AssetDetailPage() {
  const { symbol } = useParams<{ symbol: string }>();
  const [detail, setDetail] = useState<AssetDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<TabId>("explanation");
  const [activeHorizon, setActiveHorizon] = useState<HorizonKey>("7d");
  const [generating, setGenerating] = useState(false);
  const [genError, setGenError] = useState<string | null>(null);

  const load = useCallback(() => {
    if (!symbol) return;
    setLoading(true);
    setError(null);
    fetchAssetDetail(decodeURIComponent(symbol))
      .then(setDetail)
      .catch((e: unknown) =>
        setError(e instanceof Error ? e.message : "Failed to load asset detail")
      )
      .finally(() => setLoading(false));
  }, [symbol]);

  useEffect(() => { load(); }, [load]);

  const horizonDays = activeHorizon === "7d" ? 7 : activeHorizon === "30d" ? 30 : 90;
  const forecast =
    activeHorizon === "7d" ? detail?.forecast_7d :
    activeHorizon === "30d" ? detail?.forecast_30d : detail?.forecast_90d;
  const explanation =
    activeHorizon === "7d" ? detail?.explanation_7d :
    activeHorizon === "30d" ? detail?.explanation_30d : detail?.explanation_90d;

  const handleGenerate = async () => {
    if (!detail) return;
    setGenerating(true);
    setGenError(null);
    try {
      await generateForecast({
        asset_symbol: detail.symbol,
        horizon_days: horizonDays,
      });
      load();
    } catch (e: unknown) {
      setGenError(e instanceof Error ? e.message : "Failed to generate forecast");
    } finally {
      setGenerating(false);
    }
  };

  if (loading) return <AssetDetailSkeleton />;
  if (error) return <ErrorBanner message={error} />;
  if (!detail) return <EmptyState title="Asset not found" />;

  return (
    <div className="space-y-6">
      {/* Breadcrumb */}
      <div className="flex items-center gap-2 text-sm text-gray-500">
        <Link href="/assets" className="hover:text-gray-300 transition-colors">
          Assets
        </Link>
        <span>/</span>
        <span className="text-gray-300 font-medium">{detail.symbol}</span>
      </div>

      {/* Asset Header */}
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <div className="flex items-center gap-3 mb-1">
            <h2 className="text-2xl font-bold text-white">{detail.symbol}</h2>
            <Badge variant="indigo">{detail.asset_type}</Badge>
          </div>
          <p className="text-gray-400">{detail.name}</p>
          {detail.latest_price && (
            <div className="flex items-center gap-3 mt-2">
              <span className="text-2xl font-bold text-white">
                ${detail.latest_price.close.toFixed(2)}
              </span>
              <span
                className={clsx(
                  "text-sm font-medium",
                  detail.latest_price.change_pct >= 0 ? "text-emerald-400" : "text-red-400"
                )}
              >
                {detail.latest_price.change_pct >= 0 ? "+" : ""}
                {detail.latest_price.change_pct.toFixed(2)}%
              </span>
              <span className="text-xs text-gray-500">{detail.latest_price.date}</span>
            </div>
          )}
        </div>

        <button
          onClick={handleGenerate}
          disabled={generating}
          className="flex items-center gap-2 bg-indigo-600 hover:bg-indigo-500 disabled:bg-indigo-800 disabled:cursor-not-allowed text-white text-sm font-medium px-4 py-2 rounded-lg transition-colors"
        >
          {generating ? (
            <>
              <Spinner size="sm" />
              Generating...
            </>
          ) : (
            <>
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09z" />
              </svg>
              Generate Forecast
            </>
          )}
        </button>
      </div>

      {genError && <ErrorBanner message={genError} />}

      {/* Price Chart */}
      <Card>
        <CardHeader>
          <span className="text-sm font-semibold text-gray-300">Price History (90 days)</span>
        </CardHeader>
        <CardBody>
          <PriceChart data={detail.price_history} height={280} />
        </CardBody>
      </Card>

      {/* Horizon selector + Forecast cards */}
      <div>
        <div className="flex gap-1 mb-4">
          {(["7d", "30d", "90d"] as HorizonKey[]).map((h) => (
            <button
              key={h}
              onClick={() => setActiveHorizon(h)}
              className={clsx(
                "px-4 py-1.5 rounded-lg text-sm font-medium transition-colors",
                activeHorizon === h
                  ? "bg-indigo-600 text-white"
                  : "bg-gray-800 text-gray-400 hover:text-gray-200 hover:bg-gray-700"
              )}
            >
              {h.toUpperCase()}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 mb-4">
          {(["7d", "30d", "90d"] as HorizonKey[]).map((h) => {
            const fc =
              h === "7d" ? detail.forecast_7d :
              h === "30d" ? detail.forecast_30d : detail.forecast_90d;
            const exp =
              h === "7d" ? detail.explanation_7d :
              h === "30d" ? detail.explanation_30d : detail.explanation_90d;
            return (
              <div
                key={h}
                onClick={() => setActiveHorizon(h)}
                className={clsx(
                  "cursor-pointer rounded-xl border transition-colors",
                  activeHorizon === h
                    ? "border-indigo-500/60"
                    : "border-gray-800 hover:border-gray-700"
                )}
              >
                <ForecastCard
                  label={h.toUpperCase()}
                  forecast={fc ?? null}
                  explanation={exp ?? null}
                />
              </div>
            );
          })}
        </div>
      </div>

      {/* Tabs: Explanation / Factors / Notes */}
      <Card>
        <div className="flex border-b border-gray-800">
          {([
            { id: "explanation" as TabId, label: "AI Explanation" },
            { id: "factors" as TabId, label: "Factor Relations" },
            {
              id: "notes" as TabId,
              label: `Journal Notes${detail.decision_notes?.length ? ` (${detail.decision_notes.length})` : ""}`,
            },
          ]).map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={clsx(
                "px-5 py-3 text-sm font-medium border-b-2 -mb-px transition-colors",
                activeTab === tab.id
                  ? "border-indigo-500 text-indigo-400"
                  : "border-transparent text-gray-500 hover:text-gray-300"
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>
        <CardBody>
          {activeTab === "explanation" && (
            <ExplanationPanel
              explanation={explanation ?? null}
              horizon={activeHorizon}
            />
          )}
          {activeTab === "factors" && (
            <FactorsTable factors={detail.factors ?? []} />
          )}
          {activeTab === "notes" && (
            <DecisionNotesPanel
              notes={detail.decision_notes ?? []}
              symbol={detail.symbol}
            />
          )}
        </CardBody>
      </Card>
    </div>
  );
}
