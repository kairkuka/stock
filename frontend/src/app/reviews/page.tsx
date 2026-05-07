"use client";

import { useEffect, useState, useCallback } from "react";
import {
  fetchReviewSummary,
  fetchMistakes,
  fetchAccuracyVsConfidence,
} from "@/lib/api";
import type { ReviewSummary, Mistake, CalibrationBucket } from "@/types";
import { Card, CardHeader, CardBody } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Skeleton } from "@/components/ui/Skeleton";
import { EmptyState, ErrorBanner } from "@/components/ui/EmptyState";
import { formatDistanceToNow } from "date-fns";
import clsx from "clsx";

// ── helpers ───────────────────────────────────────────────────────────────────

function fmtPct(v: number | null | undefined) {
  if (v == null) return "—";
  return `${(v * 100).toFixed(1)}%`;
}

function fmtDate(iso: string | undefined) {
  if (!iso) return "—";
  try {
    return formatDistanceToNow(new Date(iso), { addSuffix: true });
  } catch {
    return iso;
  }
}

function accuracyColor(acc: number | null): string {
  if (acc == null) return "text-gray-500";
  if (acc >= 0.65) return "text-emerald-400";
  if (acc >= 0.50) return "text-yellow-400";
  return "text-red-400";
}

function patternTypeLabel(type: string) {
  switch (type) {
    case "high_confidence_wrong": return "Ошибки с высокой уверенностью";
    case "bullish_bias":          return "Бычий уклон";
    case "bearish_bias":          return "Медвежий уклон";
    case "short_horizon_miss":    return "Промахи на 7 дней";
    default:                      return type.replace(/_/g, " ");
  }
}

// ── Stat Card ─────────────────────────────────────────────────────────────────

function StatCard({
  label,
  value,
  sub,
  accent,
}: {
  label: string;
  value: string;
  sub?: string;
  accent?: "green" | "red" | "yellow" | "neutral";
}) {
  const valueColor =
    accent === "green" ? "text-emerald-400" :
    accent === "red" ? "text-red-400" :
    accent === "yellow" ? "text-yellow-400" :
    "text-white";

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-xl p-5">
      <p className="text-xs font-medium text-gray-500 uppercase tracking-wider mb-2">{label}</p>
      <p className={clsx("text-3xl font-bold", valueColor)}>{value}</p>
      {sub && <p className="text-xs text-gray-600 mt-1">{sub}</p>}
    </div>
  );
}

// ── Calibration Bar ───────────────────────────────────────────────────────────

function CalibrationRow({ bucket }: { bucket: CalibrationBucket }) {
  const { confidence_range, count, accuracy } = bucket;
  const barWidth = accuracy != null ? Math.round(accuracy * 100) : 0;
  const color =
    accuracy == null ? "bg-gray-700" :
    accuracy >= 0.65 ? "bg-emerald-500" :
    accuracy >= 0.50 ? "bg-yellow-500" : "bg-red-500";

  return (
    <tr className="border-b border-gray-800/60 hover:bg-gray-800/20 transition-colors">
      <td className="px-4 py-3 text-sm font-medium text-gray-300 w-24">{confidence_range}</td>
      <td className="px-4 py-3 text-sm text-gray-400 w-16">{count}</td>
      <td className="px-4 py-3">
        <div className="flex items-center gap-3">
          <div className="flex-1 h-2 bg-gray-800 rounded-full overflow-hidden max-w-xs">
            <div
              className={clsx("h-full rounded-full transition-all", color)}
              style={{ width: `${barWidth}%` }}
            />
          </div>
          <span className={clsx("text-sm font-semibold w-12 text-right", accuracyColor(accuracy))}>
            {accuracy != null ? `${barWidth}%` : "—"}
          </span>
        </div>
      </td>
      <td className="px-4 py-3">
        {count === 0 ? (
          <span className="text-xs text-gray-600">Нет данных</span>
        ) : accuracy != null && accuracy < 0.50 ? (
          <Badge variant="red" size="sm">плохой результат</Badge>
        ) : accuracy != null && accuracy >= 0.65 ? (
          <Badge variant="green" size="sm">хорошая калибровка</Badge>
        ) : accuracy != null ? (
          <Badge variant="yellow" size="sm">около базового</Badge>
        ) : null}
      </td>
    </tr>
  );
}

// ── Mistake Row ───────────────────────────────────────────────────────────────

function MistakeRow({ mistake }: { mistake: Mistake }) {
  const isEval = mistake.source === "forecast_evaluation";

  return (
    <tr className="border-b border-gray-800/60 hover:bg-gray-800/20 transition-colors">
      <td className="px-4 py-3">
        <Badge variant={isEval ? "red" : "yellow"} size="sm">
          {isEval ? "прогноз" : "заметка"}
        </Badge>
      </td>
      <td className="px-4 py-3">
        {mistake.asset_symbol ? (
          <span className="font-mono text-xs text-indigo-400 bg-indigo-500/10 px-1.5 py-0.5 rounded">
            {mistake.asset_symbol}
          </span>
        ) : (
          <span className="text-gray-600 text-xs">—</span>
        )}
      </td>
      <td className="px-4 py-3 max-w-sm">
        <p className="text-xs text-gray-300 leading-relaxed">{mistake.description}</p>
      </td>
      <td className="px-4 py-3">
        {isEval && mistake.confidence != null ? (
          <span className="text-sm font-semibold text-red-400">
            {(mistake.confidence * 100).toFixed(0)}%
          </span>
        ) : (
          <span className="text-gray-600 text-xs">—</span>
        )}
      </td>
      <td className="px-4 py-3 text-xs text-gray-600">
        {fmtDate(mistake.evaluated_at ?? mistake.created_at)}
      </td>
    </tr>
  );
}

// ── Skeleton ──────────────────────────────────────────────────────────────────

function ReviewsSkeleton() {
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-9 w-32 rounded-lg" />
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {Array.from({ length: 3 }).map((_, i) => (
          <div key={i} className="bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-2">
            <Skeleton className="h-3 w-24" />
            <Skeleton className="h-9 w-20" />
          </div>
        ))}
      </div>
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-3">
        <Skeleton className="h-5 w-32" />
        {Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-4 w-full" />)}
      </div>
      <div className="bg-gray-900 border border-gray-800 rounded-xl overflow-hidden">
        <Skeleton className="h-10 w-full" />
        {Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-12 w-full mt-0.5" />)}
      </div>
    </div>
  );
}

// ── page ──────────────────────────────────────────────────────────────────────

export default function ReviewsPage() {
  const [summary, setSummary] = useState<ReviewSummary | null>(null);
  const [mistakes, setMistakes] = useState<Mistake[]>([]);
  const [calibration, setCalibration] = useState<CalibrationBucket[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [assetFilter, setAssetFilter] = useState("");
  const [activeTab, setActiveTab] = useState<"overview" | "mistakes" | "calibration">("overview");

  const load = useCallback((asset?: string) => {
    setLoading(true);
    setError(null);
    Promise.all([
      fetchReviewSummary(asset || undefined),
      fetchMistakes(asset || undefined, 50),
      fetchAccuracyVsConfidence(asset || undefined),
    ])
      .then(([s, m, c]) => {
        setSummary(s);
        setMistakes(m);
        setCalibration(c);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Не удалось загрузить обзоры"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  const handleFilter = () => {
    load(assetFilter.trim().toUpperCase() || undefined);
  };

  const handleClearFilter = () => {
    setAssetFilter("");
    load(undefined);
  };

  const accuracyAccent =
    summary?.direction_accuracy == null ? "neutral" :
    summary.direction_accuracy >= 0.65 ? "green" :
    summary.direction_accuracy >= 0.50 ? "yellow" : "red";

  if (loading) return <ReviewsSkeleton />;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between flex-wrap gap-3">
        <div>
          <h2 className="text-xl font-bold text-white">Обзоры</h2>
          <p className="text-sm text-gray-500 mt-0.5">
            Анализ точности прогнозов, калибровки и систематических ошибок.
          </p>
        </div>
        {/* Asset filter */}
        <div className="flex items-center gap-2">
          <input
            value={assetFilter}
            onChange={(e) => setAssetFilter(e.target.value.toUpperCase())}
            onKeyDown={(e) => e.key === "Enter" && handleFilter()}
            placeholder="Фильтр по активу…"
            className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-1.5 text-sm text-white placeholder-gray-600 focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 w-36 uppercase"
          />
          <button
            onClick={handleFilter}
            className="bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium px-3 py-1.5 rounded-lg transition-colors"
          >
            Применить
          </button>
          {assetFilter && (
            <button onClick={handleClearFilter} className="text-xs text-gray-500 hover:text-gray-300 transition-colors">
              Очистить
            </button>
          )}
        </div>
      </div>

      {error && <ErrorBanner message={error} />}

      {/* Stat cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatCard
          label="Точность направления"
          value={fmtPct(summary?.direction_accuracy ?? null)}
          sub={`из ${summary?.total_forecasts_reviewed ?? 0} оценённых прогнозов`}
          accent={accuracyAccent}
        />
        <StatCard
          label="Проверено прогнозов"
          value={String(summary?.total_forecasts_reviewed ?? 0)}
          sub="с подтверждёнными результатами"
          accent="neutral"
        />
        <StatCard
          label="Заметки на пересмотр"
          value={String(summary?.notes_due_for_review?.length ?? 0)}
          sub={summary?.notes_due_for_review?.length ? "проверьте журнал" : "всё рассмотрено"}
          accent={summary?.notes_due_for_review?.length ? "yellow" : "green"}
        />
      </div>

      {/* Horizon accuracy */}
      {summary && summary.horizon_accuracy.length > 0 && (
        <Card>
          <CardHeader>
            <span className="text-sm font-semibold text-gray-300">Точность по горизонтам</span>
          </CardHeader>
          <CardBody>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              {summary.horizon_accuracy.map((h) => (
                <div key={h.horizon_days} className="bg-gray-800/50 rounded-lg p-4 text-center">
                  <p className="text-xs text-gray-500 mb-1">горизонт {h.horizon_days}д</p>
                  <p className={clsx("text-2xl font-bold", accuracyColor(h.accuracy))}>
                    {(h.accuracy * 100).toFixed(0)}%
                  </p>
                  <p className="text-xs text-gray-600 mt-1">{h.count} образцов</p>
                </div>
              ))}
            </div>
          </CardBody>
        </Card>
      )}

      {/* Tabs */}
      <div className="flex gap-1 border-b border-gray-800 -mb-3">
        {([
          { id: "overview" as const, label: "Уроки и ошибки" },
          { id: "calibration" as const, label: "Калибровка" },
          { id: "mistakes" as const, label: `Все ошибки (${mistakes.length})` },
        ]).map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={clsx(
              "px-4 py-2.5 text-sm font-medium border-b-2 transition-colors",
              activeTab === tab.id
                ? "border-indigo-500 text-indigo-400"
                : "border-transparent text-gray-500 hover:text-gray-300"
            )}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tab: Overview */}
      {activeTab === "overview" && (
        <div className="space-y-4 pt-3">
          {/* Lessons */}
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <svg className="w-4 h-4 text-yellow-400" fill="currentColor" viewBox="0 0 20 20">
                  <path d="M11 3a1 1 0 10-2 0v1a1 1 0 102 0V3zM15.657 5.757a1 1 0 00-1.414-1.414l-.707.707a1 1 0 001.414 1.414l.707-.707zM18 10a1 1 0 01-1 1h-1a1 1 0 110-2h1a1 1 0 011 1zM5.05 6.464A1 1 0 106.464 5.05l-.707-.707a1 1 0 00-1.414 1.414l.707.707zM5 10a1 1 0 01-1 1H3a1 1 0 110-2h1a1 1 0 011 1zM8 16v-1h4v1a2 2 0 11-4 0zM12 14c.015-.998.386-1.944 1-2.686V11a3 3 0 10-6 0v.314C7.614 12.056 7.985 13.002 8 14h4z" />
                </svg>
                <span className="text-sm font-semibold text-gray-300">Уроки на основе данных</span>
              </div>
            </CardHeader>
            <CardBody>
              {!summary || summary.lessons.length === 0 ? (
                <EmptyState
                  title="Уроков пока нет"
                  description="Уроки генерируются из оценённых прогнозов. Создавайте прогнозы и дождитесь окон оценки."
                />
              ) : (
                <ul className="space-y-3">
                  {summary.lessons.map((lesson, i) => (
                    <li key={i} className="flex items-start gap-3 bg-gray-800/40 rounded-lg p-3">
                      <span className="text-indigo-400 font-bold text-sm shrink-0 mt-0.5">{i + 1}.</span>
                      <p className="text-sm text-gray-300 leading-relaxed">{lesson}</p>
                    </li>
                  ))}
                </ul>
              )}
            </CardBody>
          </Card>

          {/* Common Mistake Patterns */}
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <svg className="w-4 h-4 text-red-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z" />
                </svg>
                <span className="text-sm font-semibold text-gray-300">Обнаруженные шаблоны ошибок</span>
              </div>
            </CardHeader>
            <CardBody>
              {!summary || summary.common_mistakes.length === 0 ? (
                <EmptyState
                  title="Шаблоны не обнаружены"
                  description="Систематические шаблоны ошибок не найдены. Продолжайте накапливать оценки прогнозов."
                />
              ) : (
                <div className="space-y-3">
                  {summary.common_mistakes.map((pattern, i) => (
                    <div key={i} className="flex items-start gap-4 bg-gray-800/40 rounded-lg p-4">
                      <div className="shrink-0">
                        <span className="inline-flex items-center justify-center w-8 h-8 rounded-full bg-red-500/20 text-red-400 text-sm font-bold">
                          {pattern.count}
                        </span>
                      </div>
                      <div>
                        <p className="text-sm font-semibold text-gray-200 mb-1">
                          {patternTypeLabel(pattern.type)}
                        </p>
                        <p className="text-xs text-gray-400 leading-relaxed">{pattern.description}</p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardBody>
          </Card>

          {/* Notes due for review */}
          {summary && summary.notes_due_for_review.length > 0 && (
            <Card>
              <CardHeader>
                <div className="flex items-center gap-2">
                  <svg className="w-4 h-4 text-yellow-400" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm1-12a1 1 0 10-2 0v4a1 1 0 00.293.707l2.828 2.829a1 1 0 101.415-1.415L11 9.586V6z" clipRule="evenodd" />
                  </svg>
                  <span className="text-sm font-semibold text-yellow-400">
                    Заметки на пересмотр ({summary.notes_due_for_review.length})
                  </span>
                </div>
              </CardHeader>
              <CardBody className="space-y-2">
                {summary.notes_due_for_review.map((note) => (
                  <div key={note.id} className="flex items-start justify-between gap-3 bg-yellow-500/5 border border-yellow-500/20 rounded-lg p-3">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-1">
                        <Badge variant="yellow" size="sm">{note.note_type}</Badge>
                        {note.asset_symbol && (
                          <span className="font-mono text-xs text-indigo-400 bg-indigo-500/10 px-1.5 py-0.5 rounded">
                            {note.asset_symbol}
                          </span>
                        )}
                      </div>
                      <p className="text-sm font-medium text-gray-200 truncate">{note.title}</p>
                    </div>
                    <span className="text-xs text-gray-600 shrink-0">
                      {note.review_at ? fmtDate(note.review_at) : ""}
                    </span>
                  </div>
                ))}
              </CardBody>
            </Card>
          )}
        </div>
      )}

      {/* Tab: Calibration */}
      {activeTab === "calibration" && (
        <div className="pt-3">
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-gray-300">Точность по уровню уверенности</span>
                <span className="text-xs text-gray-600">≥65% = значимое преимущество</span>
              </div>
            </CardHeader>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-800">
                    {["Диапазон уверенности", "Образцов", "Точность", "Вердикт"].map((h) => (
                      <th key={h} className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {calibration.map((bucket) => (
                    <CalibrationRow key={bucket.confidence_range} bucket={bucket} />
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
          <p className="text-xs text-gray-600 mt-3">
            Хорошо откалиброванные прогнозы должны показывать более высокую точность в более уверенных корзинах. Излишняя уверенность проявляется, когда строки с высокой уверенностью имеют низкую точность.
          </p>
        </div>
      )}

      {/* Tab: All Mistakes */}
      {activeTab === "mistakes" && (
        <div className="pt-3">
          {mistakes.length === 0 ? (
            <EmptyState
              title="Ошибок нет"
              description="Не найдено ни ошибочных прогнозов с высокой уверенностью, ни заметок об ошибках."
            />
          ) : (
            <Card>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-gray-800">
                      {["Источник", "Актив", "Описание", "Уверенность", "Когда"].map((h) => (
                        <th key={h} className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider">
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {mistakes.map((m, i) => (
                      <MistakeRow key={`${m.source}-${m.evaluated_at ?? m.created_at ?? i}`} mistake={m} />
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
