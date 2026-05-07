"use client";

import { useCallback, useEffect, useState } from "react";
import { fetchBacktestMetrics, fetchDataQuality, fetchInsights } from "@/lib/api";
import type { BacktestMetrics, DataQualityCheck, Insight } from "@/types";
import { Card, CardHeader, CardBody } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { QualitySkeleton } from "@/components/ui/Skeleton";
import { EmptyState, ErrorBanner } from "@/components/ui/EmptyState";
import { formatDistanceToNow } from "date-fns";
import clsx from "clsx";

// ── score helpers ─────────────────────────────────────────────────────────────

function scoreColorText(v: number): string {
  if (v >= 0.8) return "text-emerald-400";
  if (v >= 0.6) return "text-yellow-400";
  return "text-red-400";
}

function scoreColorBg(v: number): string {
  if (v >= 0.8) return "bg-emerald-500";
  if (v >= 0.6) return "bg-yellow-500";
  return "bg-red-500";
}

function compositeScore(c: DataQualityCheck): number {
  return 0.4 * c.freshness_score + 0.4 * c.completeness_score + 0.2 * c.reliability_score;
}

function fmtPct(v: number | null | undefined, digits = 1): string {
  if (v == null) return "—";
  return `${(v * 100).toFixed(digits)}%`;
}

function fmtDate(iso: string) {
  try { return formatDistanceToNow(new Date(iso), { addSuffix: true }); }
  catch { return iso; }
}

type BadgeVariant = "default" | "indigo" | "green" | "red" | "yellow" | "orange" | "blue" | "purple" | "gray";

function insightSeverityVariant(sev: string): BadgeVariant {
  switch (sev) {
    case "high":   return "red";
    case "medium": return "yellow";
    default:       return "blue";
  }
}

function insightTypeLabel(t: string): string {
  switch (t) {
    case "forecast_shift":   return "Сдвиг прогноза";
    case "confidence_drop":  return "Падение уверенности";
    case "signal_conflict":  return "Конфликт сигналов";
    case "regime_shift":     return "Смена режима";
    case "high_risk":        return "Высокий риск";
    default: return t.replace(/_/g, " ");
  }
}

function severityLabel(s: string): string {
  switch (s) {
    case "high":     return "высокий";
    case "medium":   return "средний";
    case "low":      return "низкий";
    case "critical": return "критический";
    default: return s;
  }
}

// ── Stat Card ─────────────────────────────────────────────────────────────────

function StatCard({
  label, value, sub, accent,
}: {
  label: string;
  value: string;
  sub?: string;
  accent?: "green" | "red" | "yellow" | "neutral";
}) {
  const col =
    accent === "green"  ? "text-emerald-400" :
    accent === "red"    ? "text-red-400" :
    accent === "yellow" ? "text-yellow-400" : "text-white";
  return (
    <div className="bg-gray-900 border border-gray-800 rounded-xl p-5">
      <p className="text-xs font-medium text-gray-500 uppercase tracking-wider mb-2">{label}</p>
      <p className={clsx("text-3xl font-bold", col)}>{value}</p>
      {sub && <p className="text-xs text-gray-600 mt-1">{sub}</p>}
    </div>
  );
}

// ── Horizon Card ──────────────────────────────────────────────────────────────

function HorizonCard({ h }: { h: { horizon_days: number; total_evaluated: number; direction_accuracy: number | null; range_hit_rate: number | null } }) {
  const acc = h.direction_accuracy;
  const accentCol =
    acc == null    ? "text-gray-500" :
    acc >= 0.65    ? "text-emerald-400" :
    acc >= 0.50    ? "text-yellow-400" : "text-red-400";
  return (
    <div className="bg-gray-900 border border-gray-800 rounded-xl p-5">
      <p className="text-xs font-medium text-gray-500 uppercase tracking-wider mb-1">Горизонт {h.horizon_days}д</p>
      <p className={clsx("text-3xl font-bold", accentCol)}>{fmtPct(acc, 0)}</p>
      <p className="text-xs text-gray-600 mt-1">точность направления</p>
      <div className="mt-3 pt-3 border-t border-gray-800 grid grid-cols-2 gap-2">
        <div>
          <p className="text-xs text-gray-600">Попадание в диапазон</p>
          <p className="text-sm font-semibold text-gray-300">{fmtPct(h.range_hit_rate)}</p>
        </div>
        <div>
          <p className="text-xs text-gray-600">Образцов</p>
          <p className="text-sm font-semibold text-gray-300">{h.total_evaluated}</p>
        </div>
      </div>
    </div>
  );
}

// ── Score Bar ─────────────────────────────────────────────────────────────────

function ScoreBar({ value, label }: { value: number; label: string }) {
  return (
    <div className="flex items-center gap-2">
      <span className="text-xs text-gray-500 w-20 shrink-0">{label}</span>
      <div className="flex-1 h-1.5 bg-gray-800 rounded-full overflow-hidden">
        <div
          className={clsx("h-full rounded-full", scoreColorBg(value))}
          style={{ width: `${Math.round(value * 100)}%` }}
        />
      </div>
      <span className={clsx("text-xs font-semibold w-8 text-right", scoreColorText(value))}>
        {Math.round(value * 100)}
      </span>
    </div>
  );
}

// ── page ──────────────────────────────────────────────────────────────────────

export default function QualityPage() {
  const [metrics, setMetrics] = useState<BacktestMetrics | null>(null);
  const [quality, setQuality] = useState<DataQualityCheck[]>([]);
  const [insights, setInsights] = useState<Insight[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([
      fetchBacktestMetrics(),
      fetchDataQuality(),
      fetchInsights({ limit: 20 }),
    ])
      .then(([m, q, i]) => {
        setMetrics(m);
        setQuality(q);
        setInsights(i);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Не удалось загрузить данные качества"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  if (loading) return <QualitySkeleton />;

  const accAccent =
    metrics?.direction_accuracy == null     ? "neutral" :
    metrics.direction_accuracy >= 0.65      ? "green" :
    metrics.direction_accuracy >= 0.50      ? "yellow" : "red";

  // Only asset_price entity types for the main table
  const assetQuality = quality.filter((c) => c.entity_type === "asset_price");

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between flex-wrap gap-3">
        <div>
          <h2 className="text-xl font-bold text-white">Качество прогнозов</h2>
          <p className="text-sm text-gray-500 mt-0.5">
            Точность модели, качество данных и недавние подсказки по сигналам.
          </p>
        </div>
        <button
          onClick={load}
          className="flex items-center gap-1.5 text-xs text-gray-400 hover:text-gray-200 bg-gray-800 hover:bg-gray-700 px-3 py-1.5 rounded-lg transition-colors"
        >
          <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M16.023 9.348h4.992v-.001M2.985 19.644v-4.992m0 0h4.992m-4.993 0l3.181 3.183a8.25 8.25 0 0013.803-3.7M4.031 9.865a8.25 8.25 0 0113.803-3.7l3.181 3.182m0-4.991v4.99" />
          </svg>
          Обновить
        </button>
      </div>

      {error && <ErrorBanner message={error} />}

      {/* Summary stat cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          label="Точность направления"
          value={fmtPct(metrics?.direction_accuracy ?? null, 1)}
          sub={`оценено ${metrics?.total_evaluated ?? 0}`}
          accent={accAccent}
        />
        <StatCard
          label="Попадание в диапазон"
          value={fmtPct(metrics?.range_hit_rate ?? null, 1)}
          sub="прогнозы ценового диапазона"
          accent={
            metrics?.range_hit_rate == null ? "neutral" :
            metrics.range_hit_rate >= 0.5 ? "green" :
            metrics.range_hit_rate >= 0.35 ? "yellow" : "red"
          }
        />
        <StatCard
          label="Всего оценено"
          value={String(metrics?.total_evaluated ?? 0)}
          sub="разрешённые прогнозы"
          accent="neutral"
        />
        <StatCard
          label="Средняя уверенность"
          value={fmtPct(metrics?.avg_confidence ?? null, 1)}
          sub="самооценка модели"
          accent="neutral"
        />
      </div>

      {/* Horizon breakdown */}
      {metrics && metrics.accuracy_by_horizon.length > 0 && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          {metrics.accuracy_by_horizon.map((h) => (
            <HorizonCard key={h.horizon_days} h={h} />
          ))}
        </div>
      )}

      {/* Two-column: asset accuracy table + recent insights */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        {/* Accuracy by asset */}
        <div className="lg:col-span-3">
          <Card>
            <CardHeader>
              <span className="text-sm font-semibold text-gray-300">Точность по активам</span>
            </CardHeader>
            {!metrics || metrics.accuracy_by_asset.length === 0 ? (
              <CardBody>
                <EmptyState
                  title="Оценок пока нет"
                  description="Запустите бэктесты, чтобы увидеть метрики точности по активам."
                />
              </CardBody>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-gray-800">
                      {["Актив", "Образцов", "Точность направления", "Попадание в диапазон"].map((h) => (
                        <th key={h} className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider">
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-800/60">
                    {[...metrics.accuracy_by_asset]
                      .sort((a, b) => (b.direction_accuracy ?? 0) - (a.direction_accuracy ?? 0))
                      .map((row) => {
                        const acc = row.direction_accuracy;
                        const col =
                          acc == null    ? "text-gray-500" :
                          acc >= 0.65    ? "text-emerald-400" :
                          acc >= 0.50    ? "text-yellow-400" : "text-red-400";
                        return (
                          <tr key={row.asset_symbol} className="hover:bg-gray-800/20 transition-colors">
                            <td className="px-4 py-3">
                              <span className="font-mono text-xs text-indigo-400 bg-indigo-500/10 px-1.5 py-0.5 rounded">
                                {row.asset_symbol}
                              </span>
                            </td>
                            <td className="px-4 py-3 text-sm text-gray-400">{row.total_evaluated}</td>
                            <td className="px-4 py-3">
                              <span className={clsx("text-sm font-semibold", col)}>
                                {fmtPct(acc)}
                              </span>
                            </td>
                            <td className="px-4 py-3 text-sm text-gray-400">
                              {fmtPct(row.range_hit_rate)}
                            </td>
                          </tr>
                        );
                      })}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>

        {/* Recent insights */}
        <div className="lg:col-span-2">
          <Card className="h-full">
            <CardHeader>
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-gray-300">Недавние подсказки</span>
                <span className="text-xs text-gray-600">всего {insights.length}</span>
              </div>
            </CardHeader>
            <CardBody className="space-y-3 overflow-y-auto max-h-96">
              {insights.length === 0 ? (
                <EmptyState
                  title="Подсказок пока нет"
                  description="Подсказки генерируются автоматически после обнаружения режима и генерации прогнозов."
                />
              ) : (
                insights.map((ins) => (
                  <div
                    key={ins.id}
                    className={clsx(
                      "rounded-lg p-3 border",
                      ins.severity === "high"
                        ? "bg-red-500/5 border-red-500/20"
                        : ins.severity === "medium"
                        ? "bg-yellow-500/5 border-yellow-500/20"
                        : "bg-blue-500/5 border-blue-500/20"
                    )}
                  >
                    <div className="flex items-center gap-2 mb-1.5 flex-wrap">
                      <Badge variant={insightSeverityVariant(ins.severity)} size="sm">
                        {severityLabel(ins.severity)}
                      </Badge>
                      <span className="text-xs text-gray-500">{insightTypeLabel(ins.insight_type)}</span>
                      {ins.asset_symbol && (
                        <span className="font-mono text-xs text-indigo-400 bg-indigo-500/10 px-1 py-0.5 rounded">
                          {ins.asset_symbol}
                        </span>
                      )}
                    </div>
                    <p className="text-xs font-semibold text-gray-200 mb-0.5">{ins.title}</p>
                    <p className="text-xs text-gray-500 leading-relaxed line-clamp-2">{ins.message}</p>
                    <p className="text-xs text-gray-700 mt-1.5">{fmtDate(ins.created_at)}</p>
                  </div>
                ))
              )}
            </CardBody>
          </Card>
        </div>
      </div>

      {/* Data Quality table */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <span className="text-sm font-semibold text-gray-300">Качество данных</span>
            <span className="text-xs text-gray-600">{assetQuality.length} активов</span>
          </div>
        </CardHeader>
        {assetQuality.length === 0 ? (
          <CardBody>
            <EmptyState
              title="Проверок качества пока нет"
              description="Выполните POST /data-quality/run, чтобы провести проверки качества данных."
            />
          </CardBody>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-800">
                  {["Актив", "Источник", "Свежесть", "Полнота", "Надёжность", "Композит", "Проблемы", "Проверено"].map((h) => (
                    <th key={h} className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider whitespace-nowrap">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-800/60">
                {[...assetQuality]
                  .sort((a, b) => compositeScore(a) - compositeScore(b))
                  .map((c) => {
                    const composite = compositeScore(c);
                    return (
                      <tr key={c.id} className="hover:bg-gray-800/20 transition-colors">
                        <td className="px-4 py-3">
                          <span className="font-mono text-xs text-indigo-400 bg-indigo-500/10 px-1.5 py-0.5 rounded">
                            {c.entity_key}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-xs text-gray-500">{c.source}</td>
                        <td className="px-4 py-3">
                          <ScoreBar value={c.freshness_score} label="" />
                        </td>
                        <td className="px-4 py-3">
                          <ScoreBar value={c.completeness_score} label="" />
                        </td>
                        <td className="px-4 py-3">
                          <ScoreBar value={c.reliability_score} label="" />
                        </td>
                        <td className="px-4 py-3">
                          <span className={clsx("text-sm font-bold", scoreColorText(composite))}>
                            {Math.round(composite * 100)}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          {Array.isArray(c.issues) && c.issues.length > 0 ? (
                            <Badge variant="orange" size="sm">{c.issues.length} проблем</Badge>
                          ) : (
                            <Badge variant="green" size="sm">чисто</Badge>
                          )}
                        </td>
                        <td className="px-4 py-3 text-xs text-gray-600 whitespace-nowrap">
                          {fmtDate(c.checked_at)}
                        </td>
                      </tr>
                    );
                  })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* All quality checks (macro + events) if any */}
      {quality.some((c) => c.entity_type !== "asset_price") && (
        <Card>
          <CardHeader>
            <span className="text-sm font-semibold text-gray-300">Другие проверки качества</span>
          </CardHeader>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-800">
                  {["Тип", "Ключ", "Композит", "Свежесть", "Полнота", "Проверено"].map((h) => (
                    <th key={h} className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-800/60">
                {quality
                  .filter((c) => c.entity_type !== "asset_price")
                  .map((c) => {
                    const composite = compositeScore(c);
                    return (
                      <tr key={c.id} className="hover:bg-gray-800/20 transition-colors">
                        <td className="px-4 py-3 text-xs text-gray-400">{c.entity_type.replace(/_/g, " ")}</td>
                        <td className="px-4 py-3">
                          <span className="font-mono text-xs text-gray-400 bg-gray-800 px-1.5 py-0.5 rounded">
                            {c.entity_key}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <span className={clsx("text-sm font-bold", scoreColorText(composite))}>
                            {Math.round(composite * 100)}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <span className={clsx("text-xs", scoreColorText(c.freshness_score))}>
                            {Math.round(c.freshness_score * 100)}%
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <span className={clsx("text-xs", scoreColorText(c.completeness_score))}>
                            {Math.round(c.completeness_score * 100)}%
                          </span>
                        </td>
                        <td className="px-4 py-3 text-xs text-gray-600">{fmtDate(c.checked_at)}</td>
                      </tr>
                    );
                  })}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
