"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  fetchDashboard,
  fetchLatestRegime,
  fetchInsights,
  fetchDataQuality,
  fetchActions,
  fetchMacroOverview,
  fetchCryptoRegime,
  fetchLiquidityScore,
  fetchRiskScore,
} from "@/lib/api";
import type {
  DashboardAsset, Forecast, MarketRegime, Insight, Action, MacroOverviewItem,
  CryptoRegime, ScoredOverview,
} from "@/types";
import { Card, CardBody } from "@/components/ui/Card";
import { Badge, directionVariant } from "@/components/ui/Badge";
import { EmptyState, ErrorBanner } from "@/components/ui/EmptyState";
import { DashboardSkeleton } from "@/components/ui/Skeleton";
import Link from "next/link";
import clsx from "clsx";

// ── helpers ───────────────────────────────────────────────────────────────────

type BadgeVariant = "default" | "indigo" | "green" | "red" | "yellow" | "orange" | "blue" | "purple" | "gray";

function regimeBadgeVariant(key: string): BadgeVariant {
  switch (key) {
    case "risk_on":      return "green";
    case "risk_off":     return "red";
    case "inflationary": return "orange";
    case "recessionary": return "red";
    case "crisis":       return "red";
    default:             return "gray";
  }
}

// ── sub-components ────────────────────────────────────────────────────────────

function DirectionArrow({ direction }: { direction: string }) {
  const lower = direction?.toLowerCase();
  if (lower === "bullish" || lower === "up" || lower === "positive") {
    return <span className="text-emerald-400">&#9650;</span>;
  }
  if (lower === "bearish" || lower === "down" || lower === "negative") {
    return <span className="text-red-400">&#9660;</span>;
  }
  return <span className="text-gray-500">&#8212;</span>;
}

function ForecastPill({ forecast }: { forecast: Forecast }) {
  return (
    <div className="flex items-center gap-1 bg-gray-800 rounded-md px-2 py-1">
      <span className="text-xs text-gray-400 font-medium">{forecast.horizon_days}d</span>
      <DirectionArrow direction={forecast.direction} />
      <span className="text-xs font-semibold text-gray-200">
        {(forecast.probability * 100).toFixed(0)}%
      </span>
    </div>
  );
}

function AssetCard({
  asset,
  lowQuality,
  hasInsight,
  hasAction,
}: {
  asset: DashboardAsset;
  lowQuality?: boolean;
  hasInsight?: boolean;
  hasAction?: boolean;
}) {
  const router = useRouter();
  const changePct = asset.latest_price?.change_pct;
  const isPositive = changePct !== undefined && changePct !== null && changePct >= 0;
  const isNegative = changePct !== undefined && changePct !== null && changePct < 0;

  const forecastsByHorizon = [7, 30, 90].map((h) =>
    asset.forecasts?.find((f) => f.horizon_days === h) ?? null
  );

  return (
    <Card
      hover
      onClick={() => router.push(`/assets/${encodeURIComponent(asset.symbol)}`)}
      className="group"
    >
      <CardBody className="flex flex-col gap-3">
        {/* Header */}
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="flex items-center gap-2 mb-0.5 flex-wrap">
              <span className="text-base font-bold text-white group-hover:text-indigo-300 transition-colors">
                {asset.symbol}
              </span>
              <Badge variant="indigo" size="sm">
                {asset.asset_type}
              </Badge>
              {lowQuality && (
                <span
                  className="inline-flex items-center gap-0.5 text-xs text-orange-400 bg-orange-500/10 border border-orange-500/20 px-1.5 py-0.5 rounded-full"
                  title="Низкое качество данных"
                >
                  <svg className="w-2.5 h-2.5" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clipRule="evenodd" />
                  </svg>
                  Данные
                </span>
              )}
              {hasInsight && (
                <span
                  className="inline-flex items-center gap-0.5 text-xs text-yellow-400 bg-yellow-500/10 border border-yellow-500/20 px-1.5 py-0.5 rounded-full"
                  title="Активная подсказка"
                >
                  <svg className="w-2.5 h-2.5" fill="currentColor" viewBox="0 0 20 20">
                    <path d="M11 3a1 1 0 10-2 0v1a1 1 0 102 0V3zM15.657 5.757a1 1 0 00-1.414-1.414l-.707.707a1 1 0 001.414 1.414l.707-.707zM18 10a1 1 0 01-1 1h-1a1 1 0 110-2h1a1 1 0 011 1zM5.05 6.464A1 1 0 106.464 5.05l-.707-.707a1 1 0 00-1.414 1.414l.707.707zM5 10a1 1 0 01-1 1H3a1 1 0 110-2h1a1 1 0 011 1zM8 16v-1h4v1a2 2 0 11-4 0zM12 14c.015-.998.386-1.944 1-2.686V11a3 3 0 10-6 0v.314C7.614 12.056 7.985 13.002 8 14h4z" />
                  </svg>
                  Подсказка
                </span>
              )}
              {hasAction && (
                <span
                  className="inline-flex items-center gap-0.5 text-xs text-red-400 bg-red-500/10 border border-red-500/20 px-1.5 py-0.5 rounded-full"
                  title="Активное действие"
                >
                  <svg className="w-2.5 h-2.5" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M11.3 1.046A1 1 0 0112 2v5h4a1 1 0 01.82 1.573l-7 10A1 1 0 018 18v-5H4a1 1 0 01-.82-1.573l7-10a1 1 0 011.12-.38z" clipRule="evenodd" />
                  </svg>
                  Действие
                </span>
              )}
            </div>
            <p className="text-xs text-gray-400 truncate max-w-[180px]">{asset.name}</p>
          </div>
          {asset.latest_price && (
            <div className="text-right shrink-0">
              <div className="text-base font-bold text-white">
                ${asset.latest_price.close.toFixed(2)}
              </div>
              <div
                className={clsx(
                  "text-xs font-medium",
                  isPositive && "text-emerald-400",
                  isNegative && "text-red-400",
                  !isPositive && !isNegative && "text-gray-400"
                )}
              >
                {isPositive ? "+" : ""}
                {changePct?.toFixed(2)}%
              </div>
            </div>
          )}
          {!asset.latest_price && (
            <span className="text-xs text-gray-600 italic">Нет цены</span>
          )}
        </div>

        {/* Forecasts */}
        {forecastsByHorizon.some(Boolean) ? (
          <div className="flex gap-1.5 flex-wrap">
            {forecastsByHorizon.map((f, i) =>
              f ? (
                <ForecastPill key={f.horizon_days} forecast={f} />
              ) : (
                <div
                  key={i}
                  className="flex items-center gap-1 bg-gray-800/50 rounded-md px-2 py-1 text-xs text-gray-600"
                >
                  {[7, 30, 90][i]}d —
                </div>
              )
            )}
          </div>
        ) : (
          <div className="text-xs text-gray-600 italic">Прогнозов пока нет</div>
        )}
      </CardBody>
    </Card>
  );
}

// ── page ──────────────────────────────────────────────────────────────────────

export default function DashboardPage() {
  const [assets, setAssets] = useState<DashboardAsset[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Secondary non-blocking state — never prevents render
  const [regime, setRegime] = useState<MarketRegime | null>(null);
  const [activeInsights, setActiveInsights] = useState<Insight[]>([]);
  const [qualityMap, setQualityMap] = useState<Record<string, number>>({});
  const [highActions, setHighActions] = useState<Action[]>([]);
  const [actionAssets, setActionAssets] = useState<Set<string>>(new Set());
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const [macroSnapshot, setMacroSnapshot] = useState<MacroOverviewItem[]>([]);
  const [cryptoRegime, setCryptoRegime] = useState<CryptoRegime | null>(null);
  const [liquidityScore, setLiquidityScore] = useState<ScoredOverview | null>(null);
  const [riskScore, setRiskScore] = useState<ScoredOverview | null>(null);

  const loadDashboard = () => {
    setLoading(true);
    fetchDashboard()
      .then((data) => { setAssets(data); setLastUpdated(new Date()); })
      .catch((e: unknown) =>
        setError(e instanceof Error ? e.message : "Не удалось загрузить панель")
      )
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadDashboard();
  }, []);

  // Secondary loads — use optional chaining so tests that only mock fetchDashboard
  // never see undefined-function errors
  useEffect(() => {
    const loadSecondary = async () => {
      try {
        const r = await fetchLatestRegime?.();
        if (r) setRegime(r);
      } catch { /* not critical */ }

      try {
        const ins = (await fetchInsights?.({ limit: 20 })) ?? [];
        // keep only high/medium severity active insights
        setActiveInsights(ins.filter((i) => i.severity === "high" || i.severity === "medium"));
      } catch { /* not critical */ }

      try {
        const checks = (await fetchDataQuality?.()) ?? [];
        const map: Record<string, number> = {};
        for (const c of checks) {
          if (c.entity_type === "asset_price") {
            map[c.entity_key] =
              0.4 * c.freshness_score + 0.4 * c.completeness_score + 0.2 * c.reliability_score;
          }
        }
        setQualityMap(map);
      } catch { /* not critical */ }

      try {
        const acts = (await fetchActions?.({ limit: 50 })) ?? [];
        const hi = acts.filter((a) => a.priority === "high");
        setHighActions(hi);
        const assetSet = new Set(
          acts.map((a) => a.asset_symbol).filter((s): s is string => Boolean(s))
        );
        setActionAssets(assetSet);
      } catch { /* not critical */ }

      try {
        const macro = (await fetchMacroOverview?.()) ?? [];
        const KEY_ORDER = ["fed_rate", "us10y", "inflation", "unemployment", "gdp_growth"];
        const snapshot = KEY_ORDER
          .map((k) => macro.find((m) => m.factor_key === k))
          .filter((m): m is MacroOverviewItem => Boolean(m));
        setMacroSnapshot(snapshot.length ? snapshot : macro.slice(0, 5));
      } catch { /* not critical */ }

      try { setCryptoRegime((await fetchCryptoRegime?.()) ?? null); } catch { /* not critical */ }
      try { setLiquidityScore((await fetchLiquidityScore?.()) ?? null); } catch { /* not critical */ }
      try { setRiskScore((await fetchRiskScore?.()) ?? null); } catch { /* not critical */ }
    };
    loadSecondary();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Build per-asset sets for badge display
  const insightAssets = new Set(activeInsights.map((i) => i.asset_symbol).filter(Boolean));

  if (loading) return <DashboardSkeleton />;

  return (
    <div className="space-y-6">
      {/* Header row */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <div className="flex items-center gap-3 flex-wrap">
            <h2 className="text-xl font-bold text-white">Обзор рынка</h2>
            {regime && (
              <Badge variant={regimeBadgeVariant(regime.regime_key)} size="sm">
                {regime.label}
              </Badge>
            )}
          </div>
          <p className="text-sm text-gray-400 mt-0.5">
            {assets.length} {assets.length !== 1 ? "отслеживаемых активов" : "отслеживаемый актив"}
            {lastUpdated && (
              <span className="ml-2 text-xs text-gray-600">
                · обновлено {lastUpdated.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
              </span>
            )}
          </p>
        </div>
        <button
          onClick={loadDashboard}
          className="flex items-center gap-1.5 text-xs text-gray-400 hover:text-gray-200 bg-gray-800 hover:bg-gray-700 px-3 py-1.5 rounded-lg transition-colors"
        >
          <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M16.023 9.348h4.992v-.001M2.985 19.644v-4.992m0 0h4.992m-4.993 0l3.181 3.183a8.25 8.25 0 0013.803-3.7M4.031 9.865a8.25 8.25 0 0113.803-3.7l3.181 3.182m0-4.991v4.99" />
          </svg>
          Обновить
        </button>
      </div>

      {/* High-priority actions banner */}
      {highActions.length > 0 && (
        <div className="flex items-start gap-3 bg-red-500/5 border border-red-500/20 rounded-xl px-4 py-3">
          <svg className="w-4 h-4 text-red-400 shrink-0 mt-0.5" fill="currentColor" viewBox="0 0 20 20">
            <path fillRule="evenodd" d="M11.3 1.046A1 1 0 0112 2v5h4a1 1 0 01.82 1.573l-7 10A1 1 0 018 18v-5H4a1 1 0 01-.82-1.573l7-10a1 1 0 011.12-.38z" clipRule="evenodd" />
          </svg>
          <div className="flex-1 min-w-0">
            <span className="text-xs font-semibold text-red-400">
              {highActions.length} приоритетных действий
            </span>
            <span className="text-xs text-gray-500 ml-2">
              {highActions.slice(0, 2).map((a) => a.title).join(" · ")}
              {highActions.length > 2 && ` · +${highActions.length - 2} more`}
            </span>
          </div>
          <Link href="/actions" className="text-xs text-indigo-400 hover:text-indigo-300 shrink-0 transition-colors">
            Открыть →
          </Link>
        </div>
      )}

      {/* Active insights banner */}
      {activeInsights.length > 0 && (
        <div className="flex items-start gap-3 bg-yellow-500/5 border border-yellow-500/20 rounded-xl px-4 py-3">
          <svg className="w-4 h-4 text-yellow-400 shrink-0 mt-0.5" fill="currentColor" viewBox="0 0 20 20">
            <path d="M11 3a1 1 0 10-2 0v1a1 1 0 102 0V3zM15.657 5.757a1 1 0 00-1.414-1.414l-.707.707a1 1 0 001.414 1.414l.707-.707zM18 10a1 1 0 01-1 1h-1a1 1 0 110-2h1a1 1 0 011 1zM5.05 6.464A1 1 0 106.464 5.05l-.707-.707a1 1 0 00-1.414 1.414l.707.707zM5 10a1 1 0 01-1 1H3a1 1 0 110-2h1a1 1 0 011 1zM8 16v-1h4v1a2 2 0 11-4 0zM12 14c.015-.998.386-1.944 1-2.686V11a3 3 0 10-6 0v.314C7.614 12.056 7.985 13.002 8 14h4z" />
          </svg>
          <div className="flex-1 min-w-0">
            <span className="text-xs font-semibold text-yellow-400">
              {activeInsights.length} активных подсказок
            </span>
            <span className="text-xs text-gray-500 ml-2">
              {activeInsights.slice(0, 2).map((i) => i.title).join(" · ")}
              {activeInsights.length > 2 && ` · +${activeInsights.length - 2} more`}
            </span>
          </div>
          <Link href="/quality" className="text-xs text-indigo-400 hover:text-indigo-300 shrink-0 transition-colors">
            Открыть →
          </Link>
        </div>
      )}

      {/* Crypto Macro Snapshot */}
      {(cryptoRegime || liquidityScore || riskScore) && (
        <div className="bg-gradient-to-br from-indigo-900/20 to-gray-900 border border-indigo-500/20 rounded-xl px-4 py-3">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-indigo-300 uppercase tracking-wide">Крипто макро-снимок</span>
              {cryptoRegime && <Badge variant="indigo" size="sm">{cryptoRegime.label}</Badge>}
            </div>
            <Link href="/crypto" className="text-xs text-indigo-400 hover:text-indigo-300 transition-colors">
              Открыть терминал →
            </Link>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-3 text-center">
            <div>
              <p className="text-xs text-gray-500">Ликвидность</p>
              <p className="text-sm font-bold text-white tabular-nums">
                {liquidityScore?.liquidity_score != null ? Math.round(liquidityScore.liquidity_score) : "—"}
              </p>
            </div>
            <div>
              <p className="text-xs text-gray-500">Аппетит к риску</p>
              <p className="text-sm font-bold text-white tabular-nums">
                {riskScore?.risk_score != null ? Math.round(riskScore.risk_score) : "—"}
              </p>
            </div>
            {assets
              .filter((a) => a.symbol === "BTC" || a.symbol === "ETH")
              .map((a) => {
                const f7 = a.forecasts?.find((x) => x.horizon_days === 7);
                return (
                  <div key={a.symbol}>
                    <p className="text-xs text-gray-500">{a.symbol} 7d</p>
                    <p className="text-sm font-bold text-white">
                      {f7 ? `${f7.direction} ${(f7.probability * 100).toFixed(0)}%` : "—"}
                    </p>
                  </div>
                );
              })}
            {macroSnapshot
              .filter((m) => ["dxy", "us10y", "vix", "fed_rate"].includes(m.factor_key))
              .map((m) => (
                <div key={m.factor_key}>
                  <p className="text-xs text-gray-500 truncate">{m.factor_key.toUpperCase()}</p>
                  <p className="text-sm font-bold text-white tabular-nums">
                    {m.latest_value != null ? m.latest_value.toFixed(2) : "—"}
                  </p>
                </div>
              ))}
          </div>
        </div>
      )}

      {/* Macro Snapshot */}
      {macroSnapshot.length > 0 && (
        <div className="bg-gray-900 border border-gray-800 rounded-xl px-4 py-3">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-semibold text-gray-500 uppercase tracking-wide">Макро-снимок</span>
            <Link href="/macro" className="text-xs text-indigo-400 hover:text-indigo-300 transition-colors">
              Открыть панель →
            </Link>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-3">
            {macroSnapshot.map((item) => (
              <div key={item.factor_key} className="text-center">
                <p className="text-xs text-gray-600 truncate mb-1">{item.name}</p>
                <p className="text-sm font-bold text-white tabular-nums">
                  {item.latest_value != null ? item.latest_value.toFixed(2) : "—"}
                  <span className="text-xs font-normal text-gray-500 ml-0.5">{item.unit}</span>
                </p>
                {item.change != null && (
                  <p className={`text-xs font-medium tabular-nums ${
                    item.trend === "up" ? "text-emerald-400" :
                    item.trend === "down" ? "text-red-400" : "text-gray-600"
                  }`}>
                    {item.change >= 0 ? "+" : ""}{item.change.toFixed(2)}
                  </p>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {error && <ErrorBanner message={error} />}

      {!error && assets.length === 0 && (
        <EmptyState
          title="Активы не отслеживаются"
          description="Добавьте активы, чтобы начать отслеживать рыночную аналитику."
        />
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        {assets.map((asset) => (
          <AssetCard
            key={asset.symbol}
            asset={asset}
            lowQuality={
              qualityMap[asset.symbol] !== undefined &&
              qualityMap[asset.symbol] < 0.6
            }
            hasInsight={insightAssets.has(asset.symbol)}
            hasAction={actionAssets.has(asset.symbol)}
          />
        ))}
      </div>
    </div>
  );
}
