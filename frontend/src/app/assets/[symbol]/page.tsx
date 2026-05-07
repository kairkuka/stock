"use client";

import { useEffect, useState, useCallback } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { fetchAssetDetail, generateForecast, fetchInsights, fetchForecastConsensus, fetchActions, fetchMacroOverview } from "@/lib/api";
import type { AssetDetail, Forecast, Explanation, Factor, DecisionNote, Insight, ForecastConsensus, Action, ActionType, MacroOverviewItem } from "@/types";
import { Card, CardHeader, CardBody } from "@/components/ui/Card";
import { Badge, directionVariant, riskVariant } from "@/components/ui/Badge";
import { Spinner } from "@/components/ui/Spinner";
import { AssetDetailSkeleton } from "@/components/ui/Skeleton";
import { EmptyState, ErrorBanner } from "@/components/ui/EmptyState";
import { PriceChart } from "@/components/charts/PriceChart";
import clsx from "clsx";

type TabId = "explanation" | "factors" | "notes" | "events" | "actions";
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
          <span className="text-sm font-semibold text-gray-400">Прогноз {label}</span>
        </CardHeader>
        <CardBody className="flex-1 flex items-center justify-center text-gray-600 text-sm">
          Прогноз недоступен
        </CardBody>
      </Card>
    );
  }

  const dirVar = directionVariant(forecast.direction);

  return (
    <Card className="flex flex-col">
      <CardHeader>
        <span className="text-sm font-semibold text-gray-300">Прогноз {label}</span>
      </CardHeader>
      <CardBody className="space-y-4">
        <div className="flex items-center justify-between">
          <Badge variant={dirVar} size="md">
            {forecast.direction === "up" ? "рост" :
             forecast.direction === "down" ? "снижение" :
             forecast.direction === "neutral" ? "нейтральный" :
             forecast.direction === "bullish" ? "бычий" :
             forecast.direction === "bearish" ? "медвежий" : forecast.direction}
          </Badge>
          <span className="text-xs text-gray-500">
            {new Date(forecast.generated_at).toLocaleDateString()}
          </span>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div className="bg-gray-800/60 rounded-lg p-3">
            <p className="text-xs text-gray-500 mb-1">Вероятность</p>
            <p className="text-lg font-bold text-white">
              {(forecast.probability * 100).toFixed(1)}%
            </p>
          </div>
          <div className="bg-gray-800/60 rounded-lg p-3">
            <p className="text-xs text-gray-500 mb-1">Уверенность</p>
            <p className="text-lg font-bold text-white">
              {(forecast.confidence * 100).toFixed(1)}%
            </p>
          </div>
        </div>

        <div className="bg-gray-800/60 rounded-lg p-3">
          <p className="text-xs text-gray-500 mb-2">Ожидаемый диапазон цены</p>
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
        title={`Нет объяснения для прогноза ${horizon}`}
        description="Сгенерируйте прогноз, чтобы получить AI-объяснение."
      />
    );
  }

  return (
    <div className="space-y-6">
      {/* Summary */}
      <div>
        <h4 className="text-sm font-semibold text-gray-300 mb-2">Краткое описание</h4>
        <p className="text-sm text-gray-400 leading-relaxed">{explanation.summary}</p>
      </div>

      {/* Key Drivers */}
      {explanation.key_drivers && explanation.key_drivers.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold text-gray-300 mb-3">Ключевые факторы</h4>
          <ul className="space-y-2">
            {explanation.key_drivers.map((driver, i) => (
              <li key={i} className="flex items-start gap-3 bg-gray-800/40 rounded-lg p-3">
                <Badge
                  variant={directionVariant(driver.direction)}
                  size="sm"
                  className="shrink-0 mt-0.5"
                >
                  {driver.direction === "up" ? "рост" :
                   driver.direction === "down" ? "снижение" :
                   driver.direction === "neutral" ? "нейтральный" :
                   driver.direction === "bullish" ? "бычий" :
                   driver.direction === "bearish" ? "медвежий" : driver.direction}
                </Badge>
                <div className="min-w-0">
                  <span className="text-xs font-semibold text-indigo-400">{driver.factor_key}</span>
                  {driver.magnitude !== undefined && (
                    <span className="text-xs text-gray-500 ml-2">
                      величина: {driver.magnitude.toFixed(2)}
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
          <h4 className="text-sm font-semibold text-gray-300 mb-3">Риски</h4>
          <ul className="space-y-2">
            {explanation.risks.map((risk, i) => (
              <li key={i} className="flex items-start gap-3">
                <Badge variant={riskVariant(risk.level)} size="sm" className="shrink-0 mt-0.5">
                  {risk.level === "high" ? "высокий" :
                   risk.level === "medium" ? "средний" :
                   risk.level === "low" ? "низкий" : risk.level}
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
          <h4 className="text-sm font-semibold text-gray-300 mb-3">Заметки об уверенности</h4>
          <ul className="space-y-2">
            {explanation.confidence_notes.map((note, i) => (
              <li key={i} className="flex items-start gap-3">
                <span className="text-xs text-gray-500 font-medium uppercase tracking-wide mt-0.5 shrink-0 w-16">
                  {note.level === "high" ? "высокий" :
                   note.level === "medium" ? "средний" :
                   note.level === "low" ? "низкий" : note.level}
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
        title="Факторы отсутствуют"
        description="Факторные связи для этого актива не настроены."
      />
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-gray-800">
            {["Фактор", "Связь", "Вес", "Влияние", "Описание"].map((h) => (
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
                  {f.relationship_type === "positive" ? "позитивная" :
                   f.relationship_type === "negative" ? "негативная" :
                   f.relationship_type === "mixed" ? "смешанная" : f.relationship_type}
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
        <p className="text-sm text-gray-500">Заметок журнала для {symbol} пока нет.</p>
        <Link
          href="/journal"
          className="inline-flex items-center gap-1.5 mt-2 text-xs text-indigo-400 hover:text-indigo-300 transition-colors"
        >
          <svg className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
          </svg>
          Добавить заметку в Журнал
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {notes.slice(0, 5).map((note) => (
        <div key={note.id} className="flex items-start gap-3 bg-gray-800/40 rounded-lg p-3">
          <Badge variant={noteTypeVariant(note.note_type)} size="sm" className="shrink-0 mt-0.5">
            {note.note_type === "observation" ? "наблюдение" :
             note.note_type === "decision" ? "решение" :
             note.note_type === "hypothesis" ? "гипотеза" :
             note.note_type === "mistake" ? "ошибка" :
             note.note_type === "review" ? "обзор" : note.note_type}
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
          Открыть все {notes.length} заметок →
        </Link>
      )}
    </div>
  );
}

function ScoreBar({ value, label }: { value: number; label: string }) {
  const pct = Math.round(value * 100);
  const color = value >= 0.8 ? "bg-emerald-500" : value >= 0.6 ? "bg-yellow-500" : "bg-red-500";
  const text = value >= 0.8 ? "text-emerald-400" : value >= 0.6 ? "text-yellow-400" : "text-red-400";
  return (
    <div className="flex items-center gap-3">
      <span className="text-xs text-gray-500 w-24 shrink-0">{label}</span>
      <div className="flex-1 h-1.5 bg-gray-700 rounded-full overflow-hidden">
        <div className={`h-full rounded-full transition-all ${color}`} style={{ width: `${pct}%` }} />
      </div>
      <span className={`text-xs font-semibold w-8 text-right shrink-0 ${text}`}>{pct}%</span>
    </div>
  );
}

function ConsensusBar({ consensus }: { consensus: ForecastConsensus }) {
  const disagreement = consensus.disagreement_score;
  const disagreementColor =
    disagreement < 0.2 ? "text-emerald-400" :
    disagreement < 0.5 ? "text-yellow-400" : "text-red-400";
  const label =
    disagreement < 0.2 ? "Сильный консенсус" :
    disagreement < 0.5 ? "Умеренный консенсус" : "Сильное расхождение";
  return (
    <div className="flex items-center gap-2 px-3 py-2 bg-gray-800/60 rounded-lg">
      <svg className="w-3.5 h-3.5 text-gray-500 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M18 18.72a9.094 9.094 0 003.741-.479 3 3 0 00-4.682-2.72m.94 3.198l.001.031c0 .225-.012.447-.037.666A11.944 11.944 0 0112 21c-2.17 0-4.207-.576-5.963-1.584A6.062 6.062 0 016 18.719m12 0a5.971 5.971 0 00-.941-3.197m0 0A5.995 5.995 0 0012 12.75a5.995 5.995 0 00-5.058 2.772m0 0a3 3 0 00-4.681 2.72 8.986 8.986 0 003.74.477m.94-3.197a5.971 5.971 0 00-.94 3.197M15 6.75a3 3 0 11-6 0 3 3 0 016 0zm6 3a2.25 2.25 0 11-4.5 0 2.25 2.25 0 014.5 0zm-13.5 0a2.25 2.25 0 11-4.5 0 2.25 2.25 0 014.5 0z" />
      </svg>
      <span className="text-xs text-gray-400">{consensus.component_count} сигналов</span>
      <span className="text-xs text-gray-600 mx-1">·</span>
      <span className={`text-xs font-medium ${disagreementColor}`}>{label}</span>
    </div>
  );
}

function InsightsPanel({ insights }: { insights: Insight[] }) {
  if (insights.length === 0) {
    return <p className="text-sm text-gray-500 py-4 text-center">Активных подсказок для этого актива нет.</p>;
  }
  const severityColor = (s: string) =>
    s === "high" ? "text-red-400 bg-red-500/10 border-red-500/20" :
    s === "medium" ? "text-yellow-400 bg-yellow-500/10 border-yellow-500/20" :
    "text-blue-400 bg-blue-500/10 border-blue-500/20";

  return (
    <div className="space-y-3">
      {insights.map((ins) => (
        <div key={ins.id} className={`border rounded-lg px-3 py-2.5 ${severityColor(ins.severity)}`}>
          <div className="flex items-start justify-between gap-2 mb-1">
            <span className="text-xs font-semibold">{ins.title}</span>
            <span className="text-xs opacity-70 shrink-0">
              {ins.severity === "high" ? "высокая" :
               ins.severity === "medium" ? "средняя" :
               ins.severity === "low" ? "низкая" : ins.severity}
            </span>
          </div>
          <p className="text-xs opacity-80 leading-relaxed">{ins.message}</p>
        </div>
      ))}
    </div>
  );
}

function EventsPanel({ events }: { events: NonNullable<AssetDetail["recent_events"]> }) {
  if (events.length === 0) {
    return <p className="text-sm text-gray-500 py-4 text-center">Последних событий для этого актива нет.</p>;
  }
  const sentimentColor = (s: string) =>
    s === "positive" ? "text-emerald-400" :
    s === "negative" ? "text-red-400" : "text-gray-400";

  return (
    <div className="space-y-3">
      {events.map((ev) => (
        <div key={ev.id} className="flex items-start gap-3 bg-gray-800/40 rounded-lg p-3">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 mb-0.5">
              <span className="text-xs font-semibold text-gray-200 truncate">{ev.title}</span>
              <span className={`text-xs font-medium shrink-0 ${sentimentColor(ev.sentiment)}`}>
                {ev.sentiment === "positive" ? "позитивное" :
                 ev.sentiment === "negative" ? "негативное" :
                 ev.sentiment === "neutral" ? "нейтральное" : ev.sentiment}
              </span>
            </div>
            <p className="text-xs text-gray-500 leading-relaxed line-clamp-2">{ev.summary}</p>
            <div className="flex items-center gap-2 mt-1.5">
              <span className="text-xs text-gray-600">{ev.source}</span>
              <span className="text-gray-700">·</span>
              <span className="text-xs text-gray-600">
                {new Date(ev.occurred_at).toLocaleDateString()}
              </span>
              {ev.impact_score > 0 && (
                <>
                  <span className="text-gray-700">·</span>
                  <span className="text-xs text-gray-500">влияние {ev.impact_score.toFixed(1)}</span>
                </>
              )}
            </div>
          </div>
          {ev.url && (
            <a
              href={ev.url}
              target="_blank"
              rel="noopener noreferrer"
              onClick={(e) => e.stopPropagation()}
              className="shrink-0 text-indigo-400 hover:text-indigo-300 transition-colors"
            >
              <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M13.5 6H5.25A2.25 2.25 0 003 8.25v10.5A2.25 2.25 0 005.25 21h10.5A2.25 2.25 0 0018 18.75V10.5m-10.5 6L21 3m0 0h-5.25M21 3v5.25" />
              </svg>
            </a>
          )}
        </div>
      ))}
    </div>
  );
}

function actionTypeStyle(t: ActionType) {
  switch (t) {
    case "reduce":   return "text-red-400 bg-red-500/10 border-red-500/20";
    case "increase": return "text-emerald-400 bg-emerald-500/10 border-emerald-500/20";
    case "hedge":    return "text-purple-400 bg-purple-500/10 border-purple-500/20";
    case "wait":     return "text-yellow-400 bg-yellow-500/10 border-yellow-500/20";
    case "review":   return "text-orange-400 bg-orange-500/10 border-orange-500/20";
  }
}

function AssetActionsPanel({ actions }: { actions: Action[] }) {
  const [expandedId, setExpandedId] = useState<string | null>(null);

  if (actions.length === 0) {
    return <p className="text-sm text-gray-500 py-4 text-center">Действий для этого актива нет.</p>;
  }

  return (
    <div className="space-y-3">
      {actions.map((action) => {
        const isOpen = expandedId === action.id;
        const rationaleEntries = Object.entries(action.rationale).filter(([k]) => k !== "dedup_key");
        return (
          <div
            key={action.id}
            className={clsx(
              "border rounded-lg p-3 space-y-2",
              action.priority === "high"   ? "border-red-500/25 bg-red-500/5" :
              action.priority === "medium" ? "border-yellow-500/25 bg-yellow-500/5" :
                                             "border-gray-700 bg-gray-800/30"
            )}
          >
            <div className="flex items-start gap-2 justify-between flex-wrap">
              <div className="flex items-center gap-2 flex-wrap">
                <span className={clsx("text-xs font-semibold px-2 py-0.5 rounded-full border", actionTypeStyle(action.action_type))}>
                  {action.action_type === "reduce" ? "уменьшить" :
                   action.action_type === "increase" ? "увеличить" :
                   action.action_type === "hedge" ? "хеджировать" :
                   action.action_type === "wait" ? "ждать" :
                   action.action_type === "review" ? "пересмотреть" : action.action_type}
                </span>
                <span className={clsx(
                  "text-xs font-medium",
                  action.priority === "high" ? "text-red-400" : action.priority === "medium" ? "text-yellow-400" : "text-blue-400"
                )}>
                  {action.priority === "high" ? "высокий" :
                   action.priority === "medium" ? "средний" :
                   action.priority === "low" ? "низкий" : action.priority}
                </span>
              </div>
              <span className="text-xs text-gray-600">
                {new Date(action.created_at).toLocaleDateString()}
              </span>
            </div>
            <p className="text-xs font-semibold text-gray-200">{action.title}</p>
            <p className="text-xs text-gray-400 leading-relaxed">{action.message}</p>
            {rationaleEntries.length > 0 && (
              <>
                <button
                  onClick={() => setExpandedId(isOpen ? null : action.id)}
                  className="flex items-center gap-1 text-xs text-gray-600 hover:text-gray-400 transition-colors"
                >
                  <svg className={clsx("w-3 h-3 transition-transform", isOpen && "rotate-90")} fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M8.25 4.5l7.5 7.5-7.5 7.5" />
                  </svg>
                  {isOpen ? "Скрыть" : "Показать"} обоснование
                </button>
                {isOpen && (
                  <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 pt-1">
                    {rationaleEntries.map(([k, v]) => (
                      <div key={k}>
                        <p className="text-xs text-gray-600 capitalize">{k.replace(/_/g, " ")}</p>
                        <p className="text-xs text-gray-300">
                          {typeof v === "number" ? (Number.isInteger(v) ? String(v) : v.toFixed(3)) : String(v ?? "—")}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </div>
        );
      })}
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

  // Secondary non-blocking state
  const [insights, setInsights] = useState<Insight[]>([]);
  const [consensus, setConsensus] = useState<ForecastConsensus | null>(null);
  const [assetActions, setAssetActions] = useState<Action[]>([]);
  const [macroOverview, setMacroOverview] = useState<MacroOverviewItem[]>([]);

  const load = useCallback(() => {
    if (!symbol) return;
    setLoading(true);
    setError(null);
    fetchAssetDetail(decodeURIComponent(symbol))
      .then(setDetail)
      .catch((e: unknown) =>
        setError(e instanceof Error ? e.message : "Не удалось загрузить детали актива")
      )
      .finally(() => setLoading(false));
  }, [symbol]);

  useEffect(() => { load(); }, [load]);

  // Secondary loads — non-blocking, safe for tests with partial mocks
  useEffect(() => {
    if (!symbol) return;
    const decoded = decodeURIComponent(symbol);
    const loadSecondary = async () => {
      try {
        const ins = (await fetchInsights?.({ asset: decoded, limit: 10 })) ?? [];
        setInsights(ins);
      } catch { /* not critical */ }

      try {
        const acts = (await fetchActions?.({ asset: decoded, limit: 20 })) ?? [];
        setAssetActions(acts);
      } catch { /* not critical */ }

      try {
        const macro = (await fetchMacroOverview?.()) ?? [];
        setMacroOverview(macro);
      } catch { /* not critical */ }
    };
    loadSecondary();
  }, [symbol]);

  // Load consensus when forecast changes
  useEffect(() => {
    const fc = activeHorizon === "7d" ? detail?.forecast_7d :
               activeHorizon === "30d" ? detail?.forecast_30d : detail?.forecast_90d;
    if (!fc?.id) { setConsensus(null); return; }
    const loadConsensus = async () => {
      try {
        const c = await fetchForecastConsensus?.(fc.id!);
        if (c) setConsensus(c);
      } catch { setConsensus(null); }
    };
    loadConsensus();
  }, [detail, activeHorizon]);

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
      setGenError(e instanceof Error ? e.message : "Не удалось сгенерировать прогноз");
    } finally {
      setGenerating(false);
    }
  };

  if (loading) return <AssetDetailSkeleton />;
  if (error) return <ErrorBanner message={error} />;
  if (!detail) return <EmptyState title="Актив не найден" />;

  return (
    <div className="space-y-6">
      {/* Breadcrumb */}
      <div className="flex items-center gap-2 text-sm text-gray-500">
        <Link href="/assets" className="hover:text-gray-300 transition-colors">
          Активы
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
              Генерация...
            </>
          ) : (
            <>
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09z" />
              </svg>
              Сгенерировать прогноз
            </>
          )}
        </button>
      </div>

      {genError && <ErrorBanner message={genError} />}

      {/* Price Chart */}
      <Card>
        <CardHeader>
          <span className="text-sm font-semibold text-gray-300">История цен (90 дней)</span>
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
              {h === "7d" ? "7д" : h === "30d" ? "30д" : "90д"}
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
                  label={h === "7d" ? "7д" : h === "30d" ? "30д" : "90д"}
                  forecast={fc ?? null}
                  explanation={exp ?? null}
                />
              </div>
            );
          })}
        </div>
      </div>

      {/* Consensus + Data Quality row */}
      {(consensus || detail.data_quality) && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {consensus && (
            <Card>
              <CardHeader>
                <span className="text-sm font-semibold text-gray-300">Консенсус прогноза</span>
              </CardHeader>
              <CardBody className="space-y-3">
                <ConsensusBar consensus={consensus} />
                <div className="grid grid-cols-3 gap-3">
                  <div className="bg-gray-800/60 rounded-lg p-2.5 text-center">
                    <p className="text-xs text-gray-500 mb-1">Направление</p>
                    <p className="text-sm font-bold text-white">
                      {consensus.consensus_direction === "up" ? "рост" :
                       consensus.consensus_direction === "down" ? "снижение" :
                       consensus.consensus_direction === "neutral" ? "нейтральный" :
                       consensus.consensus_direction === "bullish" ? "бычий" :
                       consensus.consensus_direction === "bearish" ? "медвежий" : consensus.consensus_direction}
                    </p>
                  </div>
                  <div className="bg-gray-800/60 rounded-lg p-2.5 text-center">
                    <p className="text-xs text-gray-500 mb-1">Вероятность</p>
                    <p className="text-sm font-bold text-white">{(consensus.consensus_probability * 100).toFixed(0)}%</p>
                  </div>
                  <div className="bg-gray-800/60 rounded-lg p-2.5 text-center">
                    <p className="text-xs text-gray-500 mb-1">Уверенность</p>
                    <p className="text-sm font-bold text-white">{(consensus.consensus_confidence * 100).toFixed(0)}%</p>
                  </div>
                </div>
              </CardBody>
            </Card>
          )}
          {detail.data_quality && (
            <Card>
              <CardHeader>
                <span className="text-sm font-semibold text-gray-300">Качество данных</span>
                <span className="text-xs text-gray-600">
                  Проверено {new Date(detail.data_quality.checked_at).toLocaleDateString()}
                </span>
              </CardHeader>
              <CardBody className="space-y-2.5">
                <ScoreBar value={detail.data_quality.freshness_score} label="Свежесть" />
                <ScoreBar value={detail.data_quality.completeness_score} label="Полнота" />
                <ScoreBar value={detail.data_quality.reliability_score} label="Надёжность" />
                {detail.data_quality.issues && detail.data_quality.issues.length > 0 && (
                  <p className="text-xs text-orange-400 mt-1">
                    {detail.data_quality.issues.length} {detail.data_quality.issues.length === 1 ? "проблема" : "проблем"} выявлено
                  </p>
                )}
              </CardBody>
            </Card>
          )}
        </div>
      )}

      {/* Insights strip */}
      {insights.length > 0 && (
        <div className="flex items-start gap-3 bg-yellow-500/5 border border-yellow-500/20 rounded-xl px-4 py-3">
          <svg className="w-4 h-4 text-yellow-400 shrink-0 mt-0.5" fill="currentColor" viewBox="0 0 20 20">
            <path d="M11 3a1 1 0 10-2 0v1a1 1 0 102 0V3zM15.657 5.757a1 1 0 00-1.414-1.414l-.707.707a1 1 0 001.414 1.414l.707-.707zM18 10a1 1 0 01-1 1h-1a1 1 0 110-2h1a1 1 0 011 1zM5.05 6.464A1 1 0 106.464 5.05l-.707-.707a1 1 0 00-1.414 1.414l.707.707zM5 10a1 1 0 01-1 1H3a1 1 0 110-2h1a1 1 0 011 1zM8 16v-1h4v1a2 2 0 11-4 0zM12 14c.015-.998.386-1.944 1-2.686V11a3 3 0 10-6 0v.314C7.614 12.056 7.985 13.002 8 14h4z" />
          </svg>
          <div className="flex-1 min-w-0">
            <span className="text-xs font-semibold text-yellow-400">
              {insights.length} активных подсказок
            </span>
            <span className="text-xs text-gray-500 ml-2">
              {insights.slice(0, 2).map((i) => i.title).join(" · ")}
              {insights.length > 2 && ` · +${insights.length - 2} ещё`}
            </span>
          </div>
          <button
            onClick={() => setActiveTab("events")}
            className="text-xs text-indigo-400 hover:text-indigo-300 shrink-0 transition-colors"
          >
            Открыть →
          </button>
        </div>
      )}

      {/* Tabs: Explanation / Factors / Events / Notes */}
      <Card>
        <div className="flex border-b border-gray-800">
          {([
            { id: "explanation" as TabId, label: "AI-объяснение" },
            { id: "factors" as TabId, label: "Факторные связи" },
            {
              id: "events" as TabId,
              label: `События${detail.recent_events?.length ? ` (${detail.recent_events.length})` : insights.length ? ` · ${insights.length} подсказок` : ""}`,
            },
            {
              id: "actions" as TabId,
              label: `Действия${assetActions.length ? ` (${assetActions.length})` : ""}`,
            },
            {
              id: "notes" as TabId,
              label: `Заметки журнала${detail.decision_notes?.length ? ` (${detail.decision_notes.length})` : ""}`,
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
              horizon={activeHorizon === "7d" ? "7д" : activeHorizon === "30d" ? "30д" : "90д"}
            />
          )}
          {activeTab === "factors" && (
            <div className="space-y-6">
              <FactorsTable factors={detail.factors ?? []} />
              {macroOverview.length > 0 && (() => {
                const relatedKeys = new Set((detail.factors ?? []).map((f) => f.factor_key));
                const relevant = macroOverview.filter((m) => relatedKeys.has(m.factor_key));
                if (relevant.length === 0) return null;
                return (
                  <div>
                    <div className="flex items-center justify-between mb-3">
                      <h4 className="text-sm font-semibold text-gray-300">Текущая макро-обстановка</h4>
                      <Link href="/macro" className="text-xs text-indigo-400 hover:text-indigo-300 transition-colors">
                        Открыть макро →
                      </Link>
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">
                      {relevant.map((m) => {
                        const rel = (detail.factors ?? []).find((f) => f.factor_key === m.factor_key);
                        return (
                          <div key={m.factor_key} className="bg-gray-800/50 rounded-lg p-3 space-y-1">
                            <p className="text-xs text-gray-500 truncate">{m.name}</p>
                            <p className="text-base font-bold text-white tabular-nums">
                              {m.latest_value != null ? m.latest_value.toFixed(2) : "—"}
                              <span className="text-xs font-normal text-gray-500 ml-0.5">{m.unit}</span>
                            </p>
                            {m.change != null && (
                              <p className={`text-xs font-medium tabular-nums ${
                                m.trend === "up" ? "text-emerald-400" :
                                m.trend === "down" ? "text-red-400" : "text-gray-500"
                              }`}>
                                {m.change >= 0 ? "+" : ""}{m.change.toFixed(3)}
                              </p>
                            )}
                            {rel && (
                              <div className="mt-1 flex items-center justify-between gap-2">
                                <span className={`text-xs ${
                                  rel.relationship_type === "positive" ? "text-emerald-500/80" :
                                  rel.relationship_type === "negative" ? "text-red-500/80" : "text-gray-600"
                                }`}>
                                  {rel.relationship_type === "positive" ? "позитивная" :
                                   rel.relationship_type === "negative" ? "негативная" :
                                   rel.relationship_type === "mixed" ? "смешанная" : rel.relationship_type}
                                </span>
                                <span className="text-xs text-gray-600 tabular-nums">
                                  вес {rel.weight.toFixed(2)}
                                </span>
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })()}
            </div>
          )}
          {activeTab === "events" && (
            <div className="space-y-6">
              {insights.length > 0 && (
                <div>
                  <h4 className="text-sm font-semibold text-gray-300 mb-3">Активные подсказки</h4>
                  <InsightsPanel insights={insights} />
                </div>
              )}
              <div>
                <h4 className="text-sm font-semibold text-gray-300 mb-3">Последние события</h4>
                <EventsPanel events={detail.recent_events ?? []} />
              </div>
            </div>
          )}
          {activeTab === "actions" && (
            <AssetActionsPanel actions={assetActions} />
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
