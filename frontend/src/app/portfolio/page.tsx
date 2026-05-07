"use client";

import { useEffect, useState, useCallback } from "react";
import {
  fetchPortfolios,
  createPortfolio,
  fetchPortfolioAnalysis,
  addPosition,
  deletePosition,
  fetchAssets,
  fetchActions,
} from "@/lib/api";
import type { Portfolio, PortfolioAnalysis, Asset, Position, Action, ActionType } from "@/types";
import Link from "next/link";
import { Card, CardHeader, CardBody } from "@/components/ui/Card";
import { Badge, riskVariant, directionVariant } from "@/components/ui/Badge";
import { Spinner } from "@/components/ui/Spinner";
import { PortfolioSkeleton } from "@/components/ui/Skeleton";
import { EmptyState, ErrorBanner } from "@/components/ui/EmptyState";
import clsx from "clsx";

// ── Add Position Modal ────────────────────────────────────────────────────────

interface AddPositionModalProps {
  portfolioId: string;
  assets: Asset[];
  onClose: () => void;
  onAdded: () => void;
}

function AddPositionModal({ portfolioId, assets, onClose, onAdded }: AddPositionModalProps) {
  const [symbol, setSymbol] = useState(assets[0]?.symbol ?? "");
  const [quantity, setQuantity] = useState("");
  const [avgPrice, setAvgPrice] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await addPosition(portfolioId, {
        asset_symbol: symbol,
        quantity: parseFloat(quantity),
        avg_price: parseFloat(avgPrice),
      });
      onAdded();
      onClose();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Не удалось добавить позицию");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div className="bg-gray-900 border border-gray-700 rounded-2xl w-full max-w-md shadow-2xl">
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-800">
          <h3 className="text-sm font-semibold text-white">Добавить позицию</h3>
          <button
            onClick={onClose}
            className="text-gray-500 hover:text-gray-300 transition-colors"
          >
            <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1.5">
              Символ актива
            </label>
            <select
              value={symbol}
              onChange={(e) => setSymbol(e.target.value)}
              required
              className="w-full bg-gray-800 border border-gray-700 text-gray-200 text-sm rounded-lg px-3 py-2 focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
            >
              {assets.map((a) => (
                <option key={a.symbol} value={a.symbol}>
                  {a.symbol} — {a.name}
                </option>
              ))}
              {assets.length === 0 && (
                <option value="">Активы недоступны</option>
              )}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1.5">
              Количество
            </label>
            <input
              type="number"
              step="any"
              min="0"
              placeholder="напр. 100"
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              required
              className="w-full bg-gray-800 border border-gray-700 text-gray-200 text-sm rounded-lg px-3 py-2 focus:outline-none focus:ring-1 focus:ring-indigo-500 placeholder-gray-600"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1.5">
              Средняя цена ($)
            </label>
            <input
              type="number"
              step="any"
              min="0"
              placeholder="напр. 150.00"
              value={avgPrice}
              onChange={(e) => setAvgPrice(e.target.value)}
              required
              className="w-full bg-gray-800 border border-gray-700 text-gray-200 text-sm rounded-lg px-3 py-2 focus:outline-none focus:ring-1 focus:ring-indigo-500 placeholder-gray-600"
            />
          </div>

          {error && <ErrorBanner message={error} />}

          <div className="flex gap-3 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 py-2 rounded-lg border border-gray-700 text-gray-400 hover:text-gray-200 hover:border-gray-600 text-sm transition-colors"
            >
              Отмена
            </button>
            <button
              type="submit"
              disabled={saving}
              className="flex-1 flex items-center justify-center gap-2 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:bg-indigo-900 text-white text-sm font-medium transition-colors"
            >
              {saving ? <Spinner size="sm" /> : null}
              {saving ? "Добавление..." : "Добавить позицию"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Create Portfolio Modal ─────────────────────────────────────────────────────

function CreatePortfolioModal({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: (p: Portfolio) => void;
}) {
  const [name, setName] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const portfolio = await createPortfolio(name.trim());
      onCreated(portfolio);
      onClose();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Не удалось создать портфель");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div className="bg-gray-900 border border-gray-700 rounded-2xl w-full max-w-sm shadow-2xl">
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-800">
          <h3 className="text-sm font-semibold text-white">Создать портфель</h3>
          <button onClick={onClose} className="text-gray-500 hover:text-gray-300">
            <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1.5">
              Название портфеля
            </label>
            <input
              type="text"
              placeholder="напр. Мой портфель"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              className="w-full bg-gray-800 border border-gray-700 text-gray-200 text-sm rounded-lg px-3 py-2 focus:outline-none focus:ring-1 focus:ring-indigo-500 placeholder-gray-600"
            />
          </div>
          {error && <ErrorBanner message={error} />}
          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose} className="flex-1 py-2 rounded-lg border border-gray-700 text-gray-400 hover:text-gray-200 text-sm transition-colors">
              Отмена
            </button>
            <button type="submit" disabled={saving} className="flex-1 flex items-center justify-center gap-2 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:bg-indigo-900 text-white text-sm font-medium transition-colors">
              {saving ? <Spinner size="sm" /> : null}
              {saving ? "Создание..." : "Создать"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────────

export default function PortfolioPage() {
  const [portfolios, setPortfolios] = useState<Portfolio[]>([]);
  const [activePortfolioId, setActivePortfolioId] = useState<string | null>(null);
  const [analysis, setAnalysis] = useState<PortfolioAnalysis | null>(null);
  const [assets, setAssets] = useState<Asset[]>([]);
  const [loading, setLoading] = useState(true);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showAddModal, setShowAddModal] = useState(false);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [portfolioActions, setPortfolioActions] = useState<Action[]>([]);

  const loadAnalysis = useCallback(async (id: string) => {
    setAnalysisLoading(true);
    setError(null);
    try {
      const data = await fetchPortfolioAnalysis(id);
      setAnalysis(data);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Не удалось загрузить анализ портфеля");
    } finally {
      setAnalysisLoading(false);
    }
    // Load portfolio-level actions non-blocking
    try {
      const acts = (await fetchActions?.({ portfolio_id: id, limit: 20 })) ?? [];
      setPortfolioActions(acts);
    } catch { /* not critical */ }
  }, []);

  useEffect(() => {
    Promise.all([fetchPortfolios(), fetchAssets()])
      .then(([ps, as]) => {
        setPortfolios(ps);
        setAssets(as);
        if (ps.length > 0) {
          setActivePortfolioId(ps[0].id);
          loadAnalysis(ps[0].id);
        }
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Не удалось загрузить"))
      .finally(() => setLoading(false));
  }, [loadAnalysis]);

  useEffect(() => {
    if (activePortfolioId) loadAnalysis(activePortfolioId);
  }, [activePortfolioId, loadAnalysis]);

  const handleDeletePosition = async (position: Position) => {
    if (!activePortfolioId || !position.id) return;
    setDeletingId(position.id);
    try {
      await deletePosition(activePortfolioId, position.id);
      if (activePortfolioId) loadAnalysis(activePortfolioId);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Не удалось удалить позицию");
    } finally {
      setDeletingId(null);
    }
  };

  if (loading) return <PortfolioSkeleton />;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <div>
          <h2 className="text-xl font-bold text-white">Портфель</h2>
          <p className="text-sm text-gray-400 mt-0.5">Отслеживайте и анализируйте свои позиции</p>
        </div>

        <div className="flex items-center gap-2">
          {activePortfolioId && (
            <button
              onClick={() => setShowAddModal(true)}
              className="flex items-center gap-1.5 text-sm font-medium bg-indigo-600 hover:bg-indigo-500 text-white px-3 py-1.5 rounded-lg transition-colors"
            >
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
              </svg>
              Добавить позицию
            </button>
          )}
          <button
            onClick={() => setShowCreateModal(true)}
            className="flex items-center gap-1.5 text-sm text-gray-400 hover:text-gray-200 bg-gray-800 hover:bg-gray-700 px-3 py-1.5 rounded-lg transition-colors"
          >
            Новый портфель
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} />}

      {/* Portfolio selector tabs */}
      {portfolios.length > 1 && (
        <div className="flex gap-1 flex-wrap">
          {portfolios.map((p) => (
            <button
              key={p.id}
              onClick={() => setActivePortfolioId(p.id)}
              className={clsx(
                "px-3 py-1.5 rounded-lg text-sm font-medium transition-colors",
                activePortfolioId === p.id
                  ? "bg-indigo-600 text-white"
                  : "bg-gray-800 text-gray-400 hover:text-gray-200"
              )}
            >
              {p.name}
            </button>
          ))}
        </div>
      )}

      {/* No portfolios */}
      {portfolios.length === 0 && (
        <EmptyState
          title="Портфелей пока нет"
          description="Создайте портфель, чтобы начать отслеживать позиции и получать AI-аналитику."
          action={
            <button
              onClick={() => setShowCreateModal(true)}
              className="bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium px-4 py-2 rounded-lg transition-colors"
            >
              Создать портфель
            </button>
          }
        />
      )}

      {/* Analysis */}
      {analysisLoading && (
        <div className="flex items-center justify-center min-h-[200px]">
          <Spinner size="lg" />
        </div>
      )}

      {!analysisLoading && analysis && (
        <div className="space-y-6">
          {/* Summary cards */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <Card>
              <CardBody>
                <p className="text-xs text-gray-500 mb-1">Общая стоимость</p>
                <p className="text-2xl font-bold text-white">
                  {analysis.total_value != null
                    ? `$${analysis.total_value.toLocaleString("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
                    : "—"}
                </p>
              </CardBody>
            </Card>
            <Card>
              <CardBody>
                <p className="text-xs text-gray-500 mb-1">Общий риск</p>
                <div className="mt-1">
                  <Badge variant={riskVariant(analysis.overall_risk)} size="md">
                    {analysis.overall_risk === "low" ? "низкий" :
                     analysis.overall_risk === "medium" ? "средний" :
                     analysis.overall_risk === "high" ? "высокий" :
                     analysis.overall_risk}
                  </Badge>
                </div>
              </CardBody>
            </Card>
            <Card>
              <CardBody>
                <p className="text-xs text-gray-500 mb-1">Позиции</p>
                <p className="text-2xl font-bold text-white">
                  {analysis.positions.length}
                </p>
              </CardBody>
            </Card>
          </div>

          {/* Portfolio actions */}
          {portfolioActions.length > 0 && (
            <Card>
              <CardHeader>
                <span className="text-sm font-semibold text-gray-300">Рекомендуемые действия</span>
                <Link href="/actions" className="text-xs text-indigo-400 hover:text-indigo-300 transition-colors">
                  Открыть все →
                </Link>
              </CardHeader>
              <CardBody className="space-y-3">
                {portfolioActions.map((action) => (
                  <div
                    key={action.id}
                    className={clsx(
                      "flex items-start gap-3 rounded-lg px-3 py-2.5 border",
                      action.priority === "high"   ? "bg-red-500/5 border-red-500/20" :
                      action.priority === "medium" ? "bg-yellow-500/5 border-yellow-500/20" :
                                                     "bg-gray-800/50 border-gray-700"
                    )}
                  >
                    <span className={clsx(
                      "text-xs font-semibold px-2 py-0.5 rounded-full border shrink-0 mt-0.5",
                      action.action_type === "reduce"   ? "text-red-400 bg-red-500/10 border-red-500/20" :
                      action.action_type === "review"   ? "text-orange-400 bg-orange-500/10 border-orange-500/20" :
                      action.action_type === "wait"     ? "text-yellow-400 bg-yellow-500/10 border-yellow-500/20" :
                      action.action_type === "hedge"    ? "text-purple-400 bg-purple-500/10 border-purple-500/20" :
                                                         "text-emerald-400 bg-emerald-500/10 border-emerald-500/20"
                    )}>
                      {action.action_type}
                    </span>
                    <div className="flex-1 min-w-0">
                      <p className="text-xs font-semibold text-gray-200">{action.title}</p>
                      <p className="text-xs text-gray-500 mt-0.5 leading-relaxed">{action.message}</p>
                    </div>
                  </div>
                ))}
              </CardBody>
            </Card>
          )}

          {/* Risk drivers */}
          {analysis.risk_drivers && analysis.risk_drivers.length > 0 && (
            <Card>
              <CardHeader>
                <span className="text-sm font-semibold text-gray-300">Драйверы риска</span>
              </CardHeader>
              <CardBody>
                <ul className="space-y-1.5">
                  {analysis.risk_drivers.map((d, i) => (
                    <li key={i} className="flex items-start gap-2 text-sm text-gray-400">
                      <span className="text-orange-400 mt-0.5 shrink-0">&#9888;</span>
                      {d}
                    </li>
                  ))}
                </ul>
              </CardBody>
            </Card>
          )}

          {/* Positions table */}
          <Card>
            <CardHeader>
              <span className="text-sm font-semibold text-gray-300">Позиции</span>
            </CardHeader>
            {analysis.positions.length === 0 ? (
              <CardBody>
                <EmptyState
                  title="Позиций пока нет"
                  description="Добавьте первую позицию, чтобы начать отслеживание."
                  action={
                    <button
                      onClick={() => setShowAddModal(true)}
                      className="text-sm text-indigo-400 hover:text-indigo-300"
                    >
                      Добавить позицию
                    </button>
                  }
                />
              </CardBody>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-gray-800">
                      {[
                        "Символ",
                        "Кол-во",
                        "Средняя цена",
                        "Текущая",
                        "Стоимость",
                        "Вес",
                        "P&L",
                        "Риск",
                        "Прогноз",
                        "",
                      ].map((h) => (
                        <th
                          key={h}
                          className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider whitespace-nowrap"
                        >
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-800/60">
                    {analysis.positions.map((pos, i) => {
                      const pnlPositive = pos.pnl != null && pos.pnl >= 0;
                      return (
                        <tr key={i} className="hover:bg-gray-800/30 transition-colors group">
                          <td className="px-4 py-3">
                            <span className="font-bold text-white">{pos.asset_symbol}</span>
                          </td>
                          <td className="px-4 py-3 text-gray-300">{pos.quantity}</td>
                          <td className="px-4 py-3 text-gray-300">
                            ${pos.avg_price.toFixed(2)}
                          </td>
                          <td className="px-4 py-3 text-gray-300">
                            {pos.current_price != null
                              ? `$${pos.current_price.toFixed(2)}`
                              : "—"}
                          </td>
                          <td className="px-4 py-3 text-gray-200 font-medium">
                            {pos.value != null
                              ? `$${pos.value.toLocaleString("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
                              : "—"}
                          </td>
                          <td className="px-4 py-3 text-gray-300">
                            {pos.weight != null
                              ? `${(pos.weight * 100).toFixed(1)}%`
                              : "—"}
                          </td>
                          <td className="px-4 py-3">
                            {pos.pnl != null ? (
                              <div>
                                <span
                                  className={clsx(
                                    "font-medium",
                                    pnlPositive ? "text-emerald-400" : "text-red-400"
                                  )}
                                >
                                  {pnlPositive ? "+" : ""}$
                                  {Math.abs(pos.pnl).toLocaleString("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                                </span>
                                {pos.pnl_pct != null && (
                                  <span
                                    className={clsx(
                                      "text-xs ml-1",
                                      pnlPositive ? "text-emerald-500" : "text-red-500"
                                    )}
                                  >
                                    ({pnlPositive ? "+" : ""}{(pos.pnl_pct * 100).toFixed(2)}%)
                                  </span>
                                )}
                              </div>
                            ) : "—"}
                          </td>
                          <td className="px-4 py-3">
                            <Badge variant={riskVariant(pos.risk_level)} size="sm">
                              {pos.risk_level === "low" ? "низкий" :
                               pos.risk_level === "medium" ? "средний" :
                               pos.risk_level === "high" ? "высокий" :
                               pos.risk_level}
                            </Badge>
                          </td>
                          <td className="px-4 py-3">
                            {pos.forecast ? (
                              <Badge variant={directionVariant(pos.forecast.direction)} size="sm">
                                {pos.forecast.direction}
                              </Badge>
                            ) : (
                              <span className="text-gray-600 text-xs">—</span>
                            )}
                          </td>
                          <td className="px-4 py-3">
                            {pos.id && (
                              <button
                                onClick={() => handleDeletePosition(pos)}
                                disabled={deletingId === pos.id}
                                className="text-gray-600 hover:text-red-400 opacity-0 group-hover:opacity-100 transition-all"
                                title="Удалить позицию"
                              >
                                {deletingId === pos.id ? (
                                  <Spinner size="sm" />
                                ) : (
                                  <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                                    <path strokeLinecap="round" strokeLinejoin="round" d="M14.74 9l-.346 9m-4.788 0L9.26 9m9.968-3.21c.342.052.682.107 1.022.166m-1.022-.165L18.16 19.673a2.25 2.25 0 01-2.244 2.077H8.084a2.25 2.25 0 01-2.244-2.077L4.772 5.79m14.456 0a48.108 48.108 0 00-3.478-.397m-12 .562c.34-.059.68-.114 1.022-.165m0 0a48.11 48.11 0 013.478-.397m7.5 0v-.916c0-1.18-.91-2.164-2.09-2.201a51.964 51.964 0 00-3.32 0c-1.18.037-2.09 1.022-2.09 2.201v.916m7.5 0a48.667 48.667 0 00-7.5 0" />
                                  </svg>
                                )}
                              </button>
                            )}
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
      )}

      {/* Modals */}
      {showAddModal && activePortfolioId && (
        <AddPositionModal
          portfolioId={activePortfolioId}
          assets={assets}
          onClose={() => setShowAddModal(false)}
          onAdded={() => activePortfolioId && loadAnalysis(activePortfolioId)}
        />
      )}

      {showCreateModal && (
        <CreatePortfolioModal
          onClose={() => setShowCreateModal(false)}
          onCreated={(p) => {
            setPortfolios((prev) => [...prev, p]);
            setActivePortfolioId(p.id);
          }}
        />
      )}
    </div>
  );
}
