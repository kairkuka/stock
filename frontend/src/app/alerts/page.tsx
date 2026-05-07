"use client";

import { useEffect, useState, useCallback } from "react";
import { fetchAlerts, markAlertRead, markAllAlertsRead } from "@/lib/api";
import type { Alert } from "@/types";
import { Badge, severityVariant } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { Spinner } from "@/components/ui/Spinner";
import { AlertsListSkeleton } from "@/components/ui/Skeleton";
import { EmptyState, ErrorBanner } from "@/components/ui/EmptyState";
import clsx from "clsx";
import { formatDistanceToNow, parseISO } from "date-fns";

function timeAgo(dateStr: string) {
  try {
    return formatDistanceToNow(parseISO(dateStr), { addSuffix: true });
  } catch {
    return dateStr;
  }
}

const severityBorderColor: Record<string, string> = {
  critical: "border-l-red-500",
  high: "border-l-orange-500",
  medium: "border-l-yellow-500",
  low: "border-l-blue-500",
};

function AlertCard({
  alert,
  onMarkRead,
  markingRead,
}: {
  alert: Alert;
  onMarkRead: (id: string) => void;
  markingRead: string | null;
}) {
  const borderColor = severityBorderColor[alert.severity?.toLowerCase()] ?? "border-l-gray-600";

  return (
    <div
      className={clsx(
        "bg-gray-900 rounded-xl border border-gray-800 border-l-4 px-5 py-4 transition-all",
        alert.is_read ? "opacity-60" : borderColor
      )}
    >
      <div className="flex items-start justify-between gap-4">
        <div className="flex-1 min-w-0">
          {/* Header row */}
          <div className="flex items-center gap-2 flex-wrap mb-1">
            {!alert.is_read && (
              <div className="w-1.5 h-1.5 rounded-full bg-indigo-400 shrink-0" />
            )}
            <Badge variant={severityVariant(alert.severity)} size="sm">
              {alert.severity}
            </Badge>
            <Badge variant="gray" size="sm">
              {alert.alert_type}
            </Badge>
            {alert.asset_symbol && (
              <span className="font-mono text-xs text-indigo-400 bg-indigo-500/10 px-1.5 py-0.5 rounded">
                {alert.asset_symbol}
              </span>
            )}
          </div>

          {/* Title */}
          <h3 className="text-sm font-semibold text-white mb-1">{alert.title}</h3>

          {/* Message */}
          <p className="text-xs text-gray-400 leading-relaxed">{alert.message}</p>

          {/* Footer */}
          <div className="flex items-center gap-3 mt-2">
            <span className="text-xs text-gray-600">
              {timeAgo(alert.triggered_at)}
            </span>
            {alert.horizon_days && (
              <span className="text-xs text-gray-600">
                Горизонт: {alert.horizon_days}д
              </span>
            )}
            {alert.is_read && alert.read_at && (
              <span className="text-xs text-gray-600">
                Прочитано {timeAgo(alert.read_at)}
              </span>
            )}
          </div>
        </div>

        {/* Actions */}
        {!alert.is_read && (
          <button
            onClick={() => onMarkRead(alert.id)}
            disabled={markingRead === alert.id}
            className="shrink-0 flex items-center gap-1.5 text-xs text-gray-400 hover:text-gray-200 bg-gray-800 hover:bg-gray-700 px-3 py-1.5 rounded-lg transition-colors disabled:opacity-50"
          >
            {markingRead === alert.id ? (
              <Spinner size="sm" />
            ) : (
              <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 12.75l6 6 9-13.5" />
              </svg>
            )}
            Отметить прочитанным
          </button>
        )}
      </div>
    </div>
  );
}

export default function AlertsPage() {
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filterUnread, setFilterUnread] = useState(false);
  const [filterSeverity, setFilterSeverity] = useState("");
  const [markingRead, setMarkingRead] = useState<string | null>(null);
  const [markingAll, setMarkingAll] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    fetchAlerts()
      .then(setAlerts)
      .catch((e: unknown) =>
        setError(e instanceof Error ? e.message : "Не удалось загрузить уведомления")
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  const handleMarkRead = async (id: string) => {
    setMarkingRead(id);
    try {
      const updated = await markAlertRead(id);
      setAlerts((prev) =>
        prev.map((a) => (a.id === id ? updated : a))
      );
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Не удалось отметить уведомление прочитанным");
    } finally {
      setMarkingRead(null);
    }
  };

  const handleMarkAll = async () => {
    setMarkingAll(true);
    try {
      await markAllAlertsRead();
      setAlerts((prev) => prev.map((a) => ({ ...a, is_read: true })));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Не удалось отметить все прочитанными");
    } finally {
      setMarkingAll(false);
    }
  };

  const filtered = alerts.filter((a) => {
    if (filterUnread && a.is_read) return false;
    if (filterSeverity && a.severity?.toLowerCase() !== filterSeverity.toLowerCase()) return false;
    return true;
  });

  const unreadCount = alerts.filter((a) => !a.is_read).length;

  if (loading) return <AlertsListSkeleton />;

  return (
    <div className="space-y-6 max-w-3xl">
      {/* Header */}
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <div>
          <h2 className="text-xl font-bold text-white">
            Уведомления
            {unreadCount > 0 && (
              <span className="ml-2 text-sm font-normal text-indigo-400">
                ({unreadCount} непрочитано)
              </span>
            )}
          </h2>
          <p className="text-sm text-gray-400 mt-0.5">{alerts.length} всего уведомлений</p>
        </div>

        <div className="flex items-center gap-2">
          {unreadCount > 0 && (
            <button
              onClick={handleMarkAll}
              disabled={markingAll}
              className="flex items-center gap-1.5 text-xs font-medium bg-indigo-600 hover:bg-indigo-500 disabled:bg-indigo-900 text-white px-3 py-1.5 rounded-lg transition-colors"
            >
              {markingAll ? <Spinner size="sm" /> : (
                <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 12.75l6 6 9-13.5" />
                </svg>
              )}
              Отметить все прочитанными
            </button>
          )}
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
      </div>

      {/* Filters */}
      <Card>
        <div className="px-5 py-3 flex items-center gap-4 flex-wrap">
          <label className="flex items-center gap-2 text-sm text-gray-400 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={filterUnread}
              onChange={(e) => setFilterUnread(e.target.checked)}
              className="w-4 h-4 rounded border-gray-600 bg-gray-800 text-indigo-600 focus:ring-indigo-500 focus:ring-offset-gray-900"
            />
            Только непрочитанные
          </label>

          <div className="flex items-center gap-2">
            <span className="text-xs text-gray-500">Важность:</span>
            {["", "critical", "high", "medium", "low"].map((s) => {
              const labelMap: Record<string, string> = {
                "": "Все",
                critical: "Критический",
                high: "Высокий",
                medium: "Средний",
                low: "Низкий",
              };
              return (
                <button
                  key={s}
                  onClick={() => setFilterSeverity(s)}
                  className={clsx(
                    "px-2.5 py-1 rounded-md text-xs font-medium transition-colors",
                    filterSeverity === s
                      ? "bg-indigo-600 text-white"
                      : "bg-gray-800 text-gray-400 hover:text-gray-200"
                  )}
                >
                  {labelMap[s]}
                </button>
              );
            })}
          </div>
        </div>
      </Card>

      {error && <ErrorBanner message={error} />}

      {!error && alerts.length === 0 && (
        <EmptyState
          title="Уведомлений нет"
          description="У вас нет уведомлений. Система будет уведомлять вас о важных рыночных событиях здесь."
        />
      )}

      {!error && alerts.length > 0 && filtered.length === 0 && (
        <EmptyState
          title="Подходящих уведомлений нет"
          description="Нет уведомлений, соответствующих текущему фильтру."
          action={
            <button
              onClick={() => { setFilterUnread(false); setFilterSeverity(""); }}
              className="text-sm text-indigo-400 hover:text-indigo-300"
            >
              Очистить фильтры
            </button>
          }
        />
      )}

      <div className="space-y-3">
        {filtered.map((alert) => (
          <AlertCard
            key={alert.id}
            alert={alert}
            onMarkRead={handleMarkRead}
            markingRead={markingRead}
          />
        ))}
      </div>
    </div>
  );
}
