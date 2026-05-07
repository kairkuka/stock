"use client";

import { useEffect, useState } from "react";
import { fetchActions } from "@/lib/api";
import type { Action, ActionType, ActionPriority } from "@/types";
import { Card, CardBody } from "@/components/ui/Card";
import { EmptyState, ErrorBanner } from "@/components/ui/EmptyState";
import { ActionsSkeleton } from "@/components/ui/Skeleton";
import clsx from "clsx";

// ── helpers ───────────────────────────────────────────────────────────────────

function actionTypeStyle(t: ActionType) {
  switch (t) {
    case "reduce":   return { bg: "bg-red-500/10 border-red-500/25 text-red-400",    dot: "bg-red-400"    };
    case "increase": return { bg: "bg-emerald-500/10 border-emerald-500/25 text-emerald-400", dot: "bg-emerald-400" };
    case "hedge":    return { bg: "bg-purple-500/10 border-purple-500/25 text-purple-400", dot: "bg-purple-400" };
    case "wait":     return { bg: "bg-yellow-500/10 border-yellow-500/25 text-yellow-400", dot: "bg-yellow-400" };
    case "review":   return { bg: "bg-orange-500/10 border-orange-500/25 text-orange-400", dot: "bg-orange-400" };
  }
}

function actionTypeLabel(t: ActionType): string {
  switch (t) {
    case "reduce":   return "сократить";
    case "increase": return "увеличить";
    case "hedge":    return "хеджировать";
    case "wait":     return "подождать";
    case "review":   return "пересмотреть";
  }
}

function priorityLabel(p: ActionPriority): string {
  switch (p) {
    case "high":   return "высокий";
    case "medium": return "средний";
    case "low":    return "низкий";
  }
}

function priorityStyle(p: ActionPriority) {
  switch (p) {
    case "high":   return "text-red-400 bg-red-500/10 border border-red-500/20";
    case "medium": return "text-yellow-400 bg-yellow-500/10 border border-yellow-500/20";
    case "low":    return "text-blue-400 bg-blue-500/10 border border-blue-500/20";
  }
}

function triggerLabel(t: unknown): string {
  if (typeof t !== "string") return "";
  return t.replace(/_/g, " ");
}

// ── ActionCard ────────────────────────────────────────────────────────────────

function ActionCard({ action }: { action: Action }) {
  const [expanded, setExpanded] = useState(false);
  const typeStyle = actionTypeStyle(action.action_type);

  const rationaleEntries = Object.entries(action.rationale).filter(
    ([k]) => k !== "dedup_key"
  );

  return (
    <Card className={clsx("border-l-2", {
      "border-l-red-500":    action.priority === "high",
      "border-l-yellow-500": action.priority === "medium",
      "border-l-blue-500":   action.priority === "low",
    })}>
      <CardBody className="space-y-3">
        {/* Header row */}
        <div className="flex items-start justify-between gap-3 flex-wrap">
          <div className="flex items-center gap-2 flex-wrap min-w-0">
            <span className={clsx("inline-flex items-center gap-1.5 text-xs font-semibold px-2 py-0.5 rounded-full border", typeStyle.bg)}>
              <span className={clsx("w-1.5 h-1.5 rounded-full", typeStyle.dot)} />
              {actionTypeLabel(action.action_type)}
            </span>
            <span className={clsx("text-xs font-medium px-2 py-0.5 rounded-full", priorityStyle(action.priority))}>
              {priorityLabel(action.priority)}
            </span>
            {action.asset_symbol && (
              <span className="text-xs font-mono text-indigo-400 bg-indigo-500/10 border border-indigo-500/20 px-1.5 py-0.5 rounded">
                {action.asset_symbol}
              </span>
            )}
          </div>
          <span className="text-xs text-gray-600 shrink-0">
            {new Date(action.created_at).toLocaleDateString()}
          </span>
        </div>

        {/* Title */}
        <p className="text-sm font-semibold text-gray-100">{action.title}</p>

        {/* Message */}
        <p className="text-sm text-gray-400 leading-relaxed">{action.message}</p>

        {/* Rationale accordion */}
        {rationaleEntries.length > 0 && (
          <button
            onClick={() => setExpanded((v) => !v)}
            className="flex items-center gap-1.5 text-xs text-gray-500 hover:text-gray-300 transition-colors mt-1"
          >
            <svg
              className={clsx("w-3.5 h-3.5 transition-transform", expanded && "rotate-90")}
              fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}
            >
              <path strokeLinecap="round" strokeLinejoin="round" d="M8.25 4.5l7.5 7.5-7.5 7.5" />
            </svg>
            {expanded ? "Скрыть обоснование" : "Показать обоснование"}
          </button>
        )}

        {expanded && (
          <div className="bg-gray-800/50 rounded-lg px-3 py-3 grid grid-cols-2 sm:grid-cols-3 gap-x-4 gap-y-2">
            {rationaleEntries.map(([k, v]) => (
              <div key={k}>
                <p className="text-xs text-gray-600 capitalize">{triggerLabel(k)}</p>
                <p className="text-xs font-medium text-gray-300 mt-0.5">
                  {typeof v === "number"
                    ? Number.isInteger(v) ? String(v) : v.toFixed(3)
                    : typeof v === "boolean"
                    ? v ? "да" : "нет"
                    : String(v ?? "—")}
                </p>
              </div>
            ))}
          </div>
        )}
      </CardBody>
    </Card>
  );
}

// ── Filters ───────────────────────────────────────────────────────────────────

const ACTION_TYPES: Array<{ value: ActionType | ""; label: string }> = [
  { value: "",         label: "Все типы"      },
  { value: "reduce",   label: "Сократить"     },
  { value: "increase", label: "Увеличить"     },
  { value: "hedge",    label: "Хеджировать"   },
  { value: "wait",     label: "Подождать"     },
  { value: "review",   label: "Пересмотреть"  },
];

const PRIORITIES: Array<{ value: ActionPriority | ""; label: string }> = [
  { value: "",       label: "Все приоритеты" },
  { value: "high",   label: "Высокий"        },
  { value: "medium", label: "Средний"        },
  { value: "low",    label: "Низкий"         },
];

const SELECT_CLS =
  "bg-gray-800 border border-gray-700 text-gray-300 text-xs rounded-lg px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500";

// ── Page ──────────────────────────────────────────────────────────────────────

export default function ActionsPage() {
  const [actions, setActions]   = useState<Action[]>([]);
  const [loading, setLoading]   = useState(true);
  const [error, setError]       = useState<string | null>(null);

  const [assetFilter, setAssetFilter]     = useState("");
  const [typeFilter, setTypeFilter]       = useState<ActionType | "">("");
  const [priorityFilter, setPriorityFilter] = useState<ActionPriority | "">("");

  const load = () => {
    setLoading(true);
    setError(null);
    fetchActions({ limit: 100 })
      .then(setActions)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Не удалось загрузить действия"))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  const filtered = actions.filter((a) => {
    if (assetFilter && (!a.asset_symbol || !a.asset_symbol.toUpperCase().includes(assetFilter.toUpperCase()))) return false;
    if (typeFilter && a.action_type !== typeFilter) return false;
    if (priorityFilter && a.priority !== priorityFilter) return false;
    return true;
  });

  const highCount   = actions.filter((a) => a.priority === "high").length;
  const mediumCount = actions.filter((a) => a.priority === "medium").length;

  if (loading) return <ActionsSkeleton />;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <div className="flex items-center gap-3 flex-wrap">
            <h2 className="text-xl font-bold text-white">Действия</h2>
            {highCount > 0 && (
              <span className="text-xs font-semibold text-red-400 bg-red-500/10 border border-red-500/20 px-2 py-0.5 rounded-full">
                {highCount} высокий приоритет
              </span>
            )}
            {mediumCount > 0 && (
              <span className="text-xs font-semibold text-yellow-400 bg-yellow-500/10 border border-yellow-500/20 px-2 py-0.5 rounded-full">
                {mediumCount} средний
              </span>
            )}
          </div>
          <p className="text-sm text-gray-400 mt-0.5">
            {actions.length} рекомендуемых действий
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

      {/* Filters */}
      <div className="flex flex-wrap gap-2 items-center">
        <input
          type="text"
          placeholder="Фильтр по активу…"
          value={assetFilter}
          onChange={(e) => setAssetFilter(e.target.value.toUpperCase())}
          className="bg-gray-800 border border-gray-700 text-gray-300 text-xs rounded-lg px-2.5 py-1.5 w-36 focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 placeholder:text-gray-600"
        />
        <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value as ActionType | "")} className={SELECT_CLS}>
          {ACTION_TYPES.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        <select value={priorityFilter} onChange={(e) => setPriorityFilter(e.target.value as ActionPriority | "")} className={SELECT_CLS}>
          {PRIORITIES.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        {(assetFilter || typeFilter || priorityFilter) && (
          <button
            onClick={() => { setAssetFilter(""); setTypeFilter(""); setPriorityFilter(""); }}
            className="text-xs text-gray-500 hover:text-gray-300 transition-colors"
          >
            Очистить фильтры
          </button>
        )}
        {(assetFilter || typeFilter || priorityFilter) && (
          <span className="text-xs text-gray-600">
            показано {filtered.length} из {actions.length}
          </span>
        )}
      </div>

      {error && <ErrorBanner message={error} />}

      {!error && filtered.length === 0 && (
        <EmptyState
          title="Действий нет"
          description={
            assetFilter || typeFilter || priorityFilter
              ? "Нет действий, соответствующих вашим фильтрам."
              : "На данный момент нет рекомендуемых действий. Действия генерируются автоматически при срабатывании условий."
          }
        />
      )}

      <div className="space-y-3">
        {filtered.map((action) => (
          <ActionCard key={action.id} action={action} />
        ))}
      </div>
    </div>
  );
}
