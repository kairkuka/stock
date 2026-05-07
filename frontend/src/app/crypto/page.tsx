"use client";

import { useEffect, useState } from "react";
import {
  askAnalyst,
  fetchConviction,
  fetchCryptoDerivatives,
  fetchCryptoFlows,
  fetchCryptoOverview,
  fetchCryptoRegime,
  fetchLiquidityOverview,
  fetchMacroOverview,
  fetchNarrative,
  fetchRegimeTransitions,
  fetchRiskOverview,
} from "@/lib/api";
import type {
  AnalystResponse,
  ConvictionResponse,
  CryptoDerivativesOverview,
  CryptoFlowsOverview,
  CryptoOverview,
  CryptoRegime,
  MacroOverviewItem,
  MarketNarrative,
  RegimeTransition,
  ScoredOverview,
} from "@/types";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { ErrorBanner } from "@/components/ui/EmptyState";

// ── small helpers ─────────────────────────────────────────────────────────────

function fmt(n: number | null | undefined, digits = 2): string {
  return n == null || Number.isNaN(n) ? "—" : n.toFixed(digits);
}

function pct(n: number | null | undefined, digits = 2): string {
  if (n == null || Number.isNaN(n)) return "—";
  const sign = n >= 0 ? "+" : "";
  return `${sign}${n.toFixed(digits)}%`;
}

function trendColor(n: number | null | undefined): string {
  if (n == null || Number.isNaN(n)) return "text-gray-500";
  if (n > 0) return "text-emerald-400";
  if (n < 0) return "text-red-400";
  return "text-gray-500";
}

function regimeBadge(key: string): "indigo" | "green" | "red" | "orange" | "yellow" | "gray" {
  if (key.includes("expansion") || key === "risk_on" || key === "dollar_weakness") return "green";
  if (key.includes("tightening") || key === "risk_off" || key === "leverage_flush") return "red";
  if (key === "inflation_shock") return "orange";
  if (key === "dollar_strength") return "yellow";
  return "gray";
}

// ── score gauge ───────────────────────────────────────────────────────────────

function ScoreGauge({ value, label, sub }: { value: number | null; label: string; sub?: string }) {
  const v = value == null ? 0 : Math.max(0, Math.min(100, value));
  const color = v >= 65 ? "text-emerald-400" : v >= 50 ? "text-yellow-400" : v >= 35 ? "text-orange-400" : "text-red-400";
  const bar = v >= 65 ? "bg-emerald-500" : v >= 50 ? "bg-yellow-500" : v >= 35 ? "bg-orange-500" : "bg-red-500";
  return (
    <Card>
      <CardBody className="space-y-2">
        <div className="flex items-baseline justify-between">
          <span className="text-xs font-semibold text-gray-400 uppercase tracking-wide">{label}</span>
          {sub && <span className="text-xs text-gray-600">{sub}</span>}
        </div>
        {value == null ? (
          <p className="text-sm text-gray-500 italic">Нет данных — запустите macro backfill</p>
        ) : (
          <>
            <div className="flex items-baseline gap-2">
              <span className={`text-3xl font-bold tabular-nums ${color}`}>{Math.round(v)}</span>
              <span className="text-xs text-gray-500">/ 100</span>
            </div>
            <div className="h-1.5 bg-gray-800 rounded-full overflow-hidden">
              <div className={`h-full ${bar} rounded-full`} style={{ width: `${v}%` }} />
            </div>
          </>
        )}
      </CardBody>
    </Card>
  );
}

// ── BTC/ETH overview cards ────────────────────────────────────────────────────

function AssetCard({ snap }: { snap: CryptoOverview["btc"] }) {
  return (
    <Card>
      <CardBody className="space-y-3">
        <div className="flex items-baseline justify-between">
          <span className="text-base font-bold text-white">{snap.symbol}</span>
          <span className="text-xs text-gray-600">{snap.date ?? "—"}</span>
        </div>
        <div className="flex items-baseline gap-3">
          <span className="text-2xl font-bold text-white tabular-nums">
            {snap.close == null ? "—" : `$${snap.close.toLocaleString(undefined, { maximumFractionDigits: 2 })}`}
          </span>
          <span className={`text-sm font-medium ${trendColor(snap.change_pct)}`}>
            {pct(snap.change_pct)}
          </span>
        </div>
        <div className="grid grid-cols-3 gap-2 text-xs">
          <div className="bg-gray-800/50 rounded-md p-2">
            <p className="text-gray-500">7d</p>
            <p className={`font-semibold tabular-nums ${trendColor(snap.momentum_7d_pct)}`}>{pct(snap.momentum_7d_pct, 1)}</p>
          </div>
          <div className="bg-gray-800/50 rounded-md p-2">
            <p className="text-gray-500">30d</p>
            <p className={`font-semibold tabular-nums ${trendColor(snap.momentum_30d_pct)}`}>{pct(snap.momentum_30d_pct, 1)}</p>
          </div>
          <div className="bg-gray-800/50 rounded-md p-2">
            <p className="text-gray-500">RV30</p>
            <p className="font-semibold tabular-nums text-gray-300">{fmt(snap.realized_volatility_30d_pct, 1)}%</p>
          </div>
        </div>
      </CardBody>
    </Card>
  );
}

// ── compact metric card (used for missing-data sections) ──────────────────────

function MetricRow({ label, value, unit, missing, reason }: { label: string; value: number | null; unit?: string; missing?: boolean; reason?: string }) {
  return (
    <div className="flex items-center justify-between py-1.5 border-b border-gray-800/60 last:border-b-0">
      <span className="text-xs text-gray-400">{label}</span>
      {missing ? (
        <span className="text-xs text-gray-600 italic" title={reason}>нет данных</span>
      ) : (
        <span className="text-sm font-medium text-gray-200 tabular-nums">
          {fmt(value)}{unit ? ` ${unit}` : ""}
        </span>
      )}
    </div>
  );
}

// ── analyst Q&A ───────────────────────────────────────────────────────────────

function AnalystBox() {
  const [q, setQ] = useState("Как текущая макро-обстановка влияет на BTC?");
  const [resp, setResp] = useState<AnalystResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const ask = async () => {
    if (!q.trim()) return;
    setLoading(true); setErr(null);
    try {
      const r = await askAnalyst({ question: q, asset_symbol: "BTC" });
      setResp(r);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Не удалось получить ответ аналитика");
    } finally {
      setLoading(false);
    }
  };

  return (
    <Card>
      <CardHeader>
        <span className="text-sm font-semibold text-gray-300">Спросить AI-аналитика (крипто-макро)</span>
      </CardHeader>
      <CardBody className="space-y-3">
        <div className="flex gap-2">
          <input
            type="text"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") ask(); }}
            placeholder="напр. Как ликвидность сейчас влияет на BTC?"
            className="flex-1 bg-gray-800 border border-gray-700 text-sm text-gray-200 rounded-md px-3 py-2 focus:outline-none focus:ring-1 focus:ring-indigo-500"
          />
          <button
            onClick={ask}
            disabled={loading}
            className="bg-indigo-600 hover:bg-indigo-500 disabled:bg-indigo-800 text-white text-sm font-medium px-4 py-2 rounded-md transition-colors"
          >
            {loading ? "Думаю..." : "Спросить"}
          </button>
        </div>
        {err && <ErrorBanner message={err} />}
        {resp && (
          <div className="bg-gray-800/40 rounded-lg p-3 space-y-2">
            <p className="text-sm text-gray-200 whitespace-pre-wrap leading-relaxed">{resp.answer}</p>
            {resp.suggested_followups?.length > 0 && (
              <div className="flex gap-2 flex-wrap pt-2 border-t border-gray-800">
                {resp.suggested_followups.map((f, i) => (
                  <button
                    key={i}
                    onClick={() => { setQ(f); }}
                    className="text-xs text-indigo-400 hover:text-indigo-300 bg-gray-800 px-2 py-1 rounded"
                  >
                    {f}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </CardBody>
    </Card>
  );
}

// ── page ──────────────────────────────────────────────────────────────────────

export default function CryptoPage() {
  const [overview, setOverview] = useState<CryptoOverview | null>(null);
  const [regime, setRegime] = useState<CryptoRegime | null>(null);
  const [liquidity, setLiquidity] = useState<ScoredOverview | null>(null);
  const [risk, setRisk] = useState<ScoredOverview | null>(null);
  const [macro, setMacro] = useState<MacroOverviewItem[]>([]);
  const [derivs, setDerivs] = useState<CryptoDerivativesOverview | null>(null);
  const [flows, setFlows] = useState<CryptoFlowsOverview | null>(null);
  const [conviction, setConviction] = useState<ConvictionResponse | null>(null);
  const [narrative, setNarrative] = useState<MarketNarrative | null>(null);
  const [transition, setTransition] = useState<RegimeTransition | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.allSettled([
      fetchCryptoOverview(),
      fetchCryptoRegime(),
      fetchLiquidityOverview(),
      fetchRiskOverview(),
      fetchMacroOverview(),
      fetchCryptoDerivatives(),
      fetchCryptoFlows(),
      fetchConviction("BTC", 7),
      fetchNarrative("BTC"),
      fetchRegimeTransitions(),
    ]).then(([ovr, rgm, liq, rsk, mac, drv, flw, cnv, nar, trn]) => {
      if (ovr.status === "fulfilled") setOverview(ovr.value); else setError(ovr.reason?.message ?? "Не удалось загрузить обзор");
      if (rgm.status === "fulfilled") setRegime(rgm.value);
      if (liq.status === "fulfilled") setLiquidity(liq.value);
      if (rsk.status === "fulfilled") setRisk(rsk.value);
      if (mac.status === "fulfilled") setMacro(mac.value);
      if (drv.status === "fulfilled") setDerivs(drv.value);
      if (flw.status === "fulfilled") setFlows(flw.value);
      if (cnv.status === "fulfilled") setConviction(cnv.value);
      if (nar.status === "fulfilled") setNarrative(nar.value);
      if (trn.status === "fulfilled") setTransition(trn.value);
      setLoading(false);
    });
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="w-8 h-8 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  // Macro strip values
  const macroMap = Object.fromEntries(macro.map((m) => [m.factor_key, m]));
  const stripKeys = ["dxy", "us10y", "real_yields", "vix"];

  return (
    <div className="space-y-6">
      {/* Page header */}
      <div>
        <h2 className="text-xl font-bold text-white">Крипто макро-терминал</h2>
        <p className="text-sm text-gray-400 mt-0.5">
          BTC / ETH через призму макро, ликвидности, аппетита к риску, потоков и деривативов.
        </p>
      </div>

      {error && <ErrorBanner message={error} />}

      {/* Regime Transition Banner — shown only when a transition is active */}
      {transition && transition.transition_key && transition.transition_strength >= 0.5 && (
        <div className="bg-gradient-to-r from-amber-900/30 to-amber-700/10 border border-amber-500/40 rounded-xl px-4 py-3">
          <div className="flex items-start gap-3">
            <svg className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m9-.75a9 9 0 11-18 0 9 9 0 0118 0zm-9 3.75h.008v.008H12v-.008z" />
            </svg>
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-sm font-semibold text-amber-300">{transition.label}</span>
                <Badge variant="orange" size="sm">
                  Сила {Math.round(transition.transition_strength * 100)}%
                </Badge>
                <span className="text-xs text-amber-400/70">
                  редкость: {transition.historical_rarity === "rare" ? "редко" : transition.historical_rarity === "uncommon" ? "нечасто" : transition.historical_rarity === "common" ? "часто" : transition.historical_rarity}
                </span>
              </div>
              <p className="text-xs text-gray-300 mt-1 leading-relaxed">{transition.explanation}</p>
              {transition.signals.length > 0 && (
                <ul className="text-xs text-gray-400 mt-1.5 space-y-0.5">
                  {transition.signals.slice(0, 4).map((s, i) => <li key={i}>· {s}</li>)}
                </ul>
              )}
            </div>
          </div>
        </div>
      )}

      {/* 1. BTC / ETH overview cards */}
      {overview && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <AssetCard snap={overview.btc} />
          <AssetCard snap={overview.eth} />
        </div>
      )}

      {/* 2-3-4. Scores + Regime */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <Card>
          <CardBody className="space-y-2">
            <span className="text-xs font-semibold text-gray-400 uppercase tracking-wide">Крипто макро-режим</span>
            {regime ? (
              <>
                <div className="flex items-center gap-2">
                  <Badge variant={regimeBadge(regime.regime_key)} size="md">{regime.label}</Badge>
                  <span className="text-xs text-gray-500">уверенность {Math.round(regime.confidence * 100)}%</span>
                </div>
                <p className="text-xs text-gray-400 leading-relaxed">{regime.description}</p>
                {regime.signals.length > 0 && (
                  <ul className="text-xs text-gray-500 space-y-0.5 pt-1">
                    {regime.signals.slice(0, 4).map((s, i) => <li key={i}>· {s}</li>)}
                  </ul>
                )}
              </>
            ) : <p className="text-sm text-gray-500 italic">Нет данных о режиме</p>}
          </CardBody>
        </Card>
        <ScoreGauge value={liquidity?.liquidity_score ?? null} label="Оценка ликвидности" sub={liquidity?.regime} />
        <ScoreGauge value={risk?.risk_score ?? null} label="Аппетит к риску" sub={risk?.regime} />
      </div>

      {/* Score explanations */}
      {(liquidity || risk) && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {liquidity && (
            <Card>
              <CardBody>
                <p className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-1">Ликвидность</p>
                <p className="text-xs text-gray-400 leading-relaxed">{liquidity.explanation}</p>
              </CardBody>
            </Card>
          )}
          {risk && (
            <Card>
              <CardBody>
                <p className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-1">Аппетит к риску</p>
                <p className="text-xs text-gray-400 leading-relaxed">{risk.explanation}</p>
              </CardBody>
            </Card>
          )}
        </div>
      )}

      {/* Conviction + Narrative */}
      {(conviction || narrative) && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {/* Conviction card */}
          {conviction && (
            <Card>
              <CardHeader>
                <div className="flex items-baseline justify-between gap-2">
                  <span className="text-sm font-semibold text-gray-300">
                    Уверенность ({conviction.asset_symbol} {conviction.horizon_days}д)
                  </span>
                  <Badge
                    size="sm"
                    variant={
                      conviction.conviction_level === "extreme" ? "green" :
                      conviction.conviction_level === "high" ? "green" :
                      conviction.conviction_level === "medium" ? "indigo" :
                      conviction.conviction_level === "low" ? "orange" :
                      "red"
                    }
                  >
                    {conviction.conviction_level === "very_low" ? "очень низкая" :
                     conviction.conviction_level === "low" ? "низкая" :
                     conviction.conviction_level === "medium" ? "средняя" :
                     conviction.conviction_level === "high" ? "высокая" : "экстремальная"}
                  </Badge>
                </div>
              </CardHeader>
              <CardBody className="space-y-3">
                <div className="flex items-baseline gap-2">
                  <span className="text-3xl font-bold text-white tabular-nums">
                    {Math.round(conviction.conviction_score)}
                  </span>
                  <span className="text-xs text-gray-500">/ 100</span>
                </div>
                <div className="h-1.5 bg-gray-800 rounded-full overflow-hidden">
                  <div
                    className={`h-full rounded-full ${
                      conviction.conviction_score >= 80 ? "bg-emerald-500" :
                      conviction.conviction_score >= 60 ? "bg-emerald-400" :
                      conviction.conviction_score >= 40 ? "bg-yellow-500" :
                      conviction.conviction_score >= 20 ? "bg-orange-500" : "bg-red-500"
                    }`}
                    style={{ width: `${Math.max(2, Math.min(100, conviction.conviction_score))}%` }}
                  />
                </div>

                {/* Component alignment bars */}
                <div className="space-y-1.5 pt-2">
                  {Object.entries(conviction.components).map(([k, v]) => (
                    <div key={k} className="flex items-center gap-2">
                      <span className="text-xs text-gray-500 w-32 truncate" title={k}>
                        {k.replace(/_/g, " ")}
                      </span>
                      {v == null ? (
                        <span className="text-xs text-gray-600 italic">нет данных</span>
                      ) : (
                        <>
                          <div className="flex-1 h-1 bg-gray-800 rounded-full overflow-hidden">
                            <div
                              className={`h-full rounded-full ${
                                v >= 0.7 ? "bg-emerald-500" :
                                v >= 0.4 ? "bg-yellow-500" : "bg-red-500"
                              }`}
                              style={{ width: `${Math.round(v * 100)}%` }}
                            />
                          </div>
                          <span className="text-xs text-gray-400 tabular-nums w-8 text-right">
                            {Math.round(v * 100)}
                          </span>
                        </>
                      )}
                    </div>
                  ))}
                </div>

                <p className="text-xs text-gray-400 leading-relaxed pt-2">{conviction.conviction_explanation}</p>
              </CardBody>
            </Card>
          )}

          {/* Narrative panel */}
          {narrative && (
            <Card className="lg:col-span-2">
              <CardHeader>
                <div className="flex items-baseline justify-between gap-2">
                  <span className="text-sm font-semibold text-gray-300">Нарратив рынка ({narrative.asset_symbol})</span>
                  <span className="text-xs text-gray-500">сила {Math.round(narrative.narrative_strength)}/100</span>
                </div>
              </CardHeader>
              <CardBody className="space-y-3">
                <p className="text-sm text-gray-200 leading-relaxed">{narrative.summary}</p>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {/* Tailwinds */}
                  <div>
                    <p className="text-xs font-semibold text-emerald-400 uppercase tracking-wide mb-2">
                      Попутный ветер ({narrative.tailwinds.length})
                    </p>
                    {narrative.tailwinds.length === 0 ? (
                      <p className="text-xs text-gray-600 italic">нет</p>
                    ) : (
                      <ul className="text-xs text-gray-300 space-y-1">
                        {narrative.tailwinds.slice(0, 5).map((t, i) => (
                          <li key={i} className="flex gap-2">
                            <span className="text-emerald-400">▲</span>
                            <span>{t}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>

                  {/* Headwinds */}
                  <div>
                    <p className="text-xs font-semibold text-red-400 uppercase tracking-wide mb-2">
                      Встречный ветер ({narrative.headwinds.length})
                    </p>
                    {narrative.headwinds.length === 0 ? (
                      <p className="text-xs text-gray-600 italic">нет</p>
                    ) : (
                      <ul className="text-xs text-gray-300 space-y-1">
                        {narrative.headwinds.slice(0, 5).map((h, i) => (
                          <li key={i} className="flex gap-2">
                            <span className="text-red-400">▼</span>
                            <span>{h}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </div>

                {narrative.regime_transition.transition_key && narrative.regime_transition.transition_strength >= 0.5 && (
                  <div className="bg-amber-500/10 border border-amber-500/30 rounded-lg px-3 py-2 mt-2">
                    <span className="text-xs font-semibold text-amber-300">Переход режима:</span>
                    <span className="text-xs text-amber-200 ml-2">{narrative.regime_transition.label}</span>
                  </div>
                )}
              </CardBody>
            </Card>
          )}
        </div>
      )}

      {/* 5. Macro strip */}
      <Card>
        <CardBody>
          <p className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-3">Макро-показатели</p>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {stripKeys.map((k) => {
              const m = macroMap[k];
              return (
                <div key={k} className="text-center">
                  <p className="text-xs text-gray-600 truncate">{m?.name ?? k.toUpperCase()}</p>
                  <p className="text-lg font-bold text-white tabular-nums">{m?.latest_value != null ? m.latest_value.toFixed(2) : "—"}</p>
                  <p className={`text-xs tabular-nums ${trendColor(m?.change ?? 0)}`}>
                    {m?.change != null ? `${m.change >= 0 ? "+" : ""}${m.change.toFixed(2)}` : "—"}
                  </p>
                </div>
              );
            })}
          </div>
        </CardBody>
      </Card>

      {/* 6. Market structure */}
      {overview && (
        <Card>
          <CardHeader>
            <span className="text-sm font-semibold text-gray-300">Структура рынка</span>
          </CardHeader>
          <CardBody>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="text-center">
                <p className="text-xs text-gray-600">Доминирование BTC</p>
                <p className="text-lg font-bold text-white tabular-nums">{overview.market_structure.btc_dominance_pct != null ? `${overview.market_structure.btc_dominance_pct.toFixed(1)}%` : <span className="text-xs text-gray-600 italic">нет данных</span>}</p>
              </div>
              <div className="text-center">
                <p className="text-xs text-gray-600">ETH / BTC</p>
                <p className="text-lg font-bold text-white tabular-nums">{fmt(overview.market_structure.eth_btc_ratio, 4)}</p>
              </div>
              <div className="text-center">
                <p className="text-xs text-gray-600">Общая капитализация</p>
                <p className="text-lg font-bold text-white tabular-nums">{overview.market_structure.total_crypto_market_cap_usd_bn != null ? `$${overview.market_structure.total_crypto_market_cap_usd_bn.toFixed(0)}B` : <span className="text-xs text-gray-600 italic">нет данных</span>}</p>
              </div>
              <div className="text-center">
                <p className="text-xs text-gray-600">Капитализация альткоинов</p>
                <p className="text-lg font-bold text-white tabular-nums">{overview.market_structure.altcoin_market_cap_usd_bn != null ? `$${overview.market_structure.altcoin_market_cap_usd_bn.toFixed(0)}B` : <span className="text-xs text-gray-600 italic">нет данных</span>}</p>
              </div>
            </div>
            <p className="text-xs text-gray-500 mt-3">{overview.market_structure.summary}</p>
          </CardBody>
        </Card>
      )}

      {/* 7. Derivatives + 8. Flows */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {derivs && (
          <Card>
            <CardHeader>
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-sm font-semibold text-gray-300">Деривативы</span>
                {derivs.leverage_risk_score != null && (
                  <span className="text-xs text-gray-500">риск плеча {Math.round(derivs.leverage_risk_score)}/100</span>
                )}
              </div>
            </CardHeader>
            <CardBody>
              <MetricRow label="Фандинг BTC" value={derivs.components.btc_funding_rate?.value ?? null} unit="%" missing={derivs.components.btc_funding_rate?.missing} reason={derivs.components.btc_funding_rate?.reason} />
              <MetricRow label="Фандинг ETH" value={derivs.components.eth_funding_rate?.value ?? null} unit="%" missing={derivs.components.eth_funding_rate?.missing} reason={derivs.components.eth_funding_rate?.reason} />
              <MetricRow label="OI BTC" value={derivs.components.btc_open_interest?.value ?? null} unit="USD bn" missing={derivs.components.btc_open_interest?.missing} reason={derivs.components.btc_open_interest?.reason} />
              <MetricRow label="OI ETH" value={derivs.components.eth_open_interest?.value ?? null} unit="USD bn" missing={derivs.components.eth_open_interest?.missing} reason={derivs.components.eth_open_interest?.reason} />
              <MetricRow label="Ликвидации 24ч" value={derivs.components.liquidations?.value ?? null} unit="USD mn" missing={derivs.components.liquidations?.missing} reason={derivs.components.liquidations?.reason} />
              <MetricRow label="Long/Short" value={derivs.components.long_short_ratio?.value ?? null} missing={derivs.components.long_short_ratio?.missing} reason={derivs.components.long_short_ratio?.reason} />
              <p className="text-xs text-gray-500 mt-3 italic">{derivs.explanation}</p>
            </CardBody>
          </Card>
        )}
        {flows && (
          <Card>
            <CardHeader>
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-sm font-semibold text-gray-300">Потоки</span>
                {flows.flow_score != null && (
                  <span className="text-xs text-gray-500">оценка потоков {Math.round(flows.flow_score)}/100</span>
                )}
              </div>
            </CardHeader>
            <CardBody>
              <MetricRow label="Потоки BTC ETF" value={flows.components.btc_etf_flows?.value ?? null} unit="USD mn" missing={flows.components.btc_etf_flows?.missing} reason={flows.components.btc_etf_flows?.reason} />
              <MetricRow label="Потоки ETH ETF" value={flows.components.eth_etf_flows?.value ?? null} unit="USD mn" missing={flows.components.eth_etf_flows?.missing} reason={flows.components.eth_etf_flows?.reason} />
              <MetricRow label="Эмиссия стейблкоинов" value={flows.components.stablecoin_supply?.value ?? null} unit="USD bn" missing={flows.components.stablecoin_supply?.missing} reason={flows.components.stablecoin_supply?.reason} />
              <MetricRow label="BTC на биржу" value={flows.components.exchange_inflows_btc?.value ?? null} missing={flows.components.exchange_inflows_btc?.missing} reason={flows.components.exchange_inflows_btc?.reason} />
              <MetricRow label="BTC с биржи" value={flows.components.exchange_outflows_btc?.value ?? null} missing={flows.components.exchange_outflows_btc?.missing} reason={flows.components.exchange_outflows_btc?.reason} />
              <p className="text-xs text-gray-500 mt-3 italic">{flows.explanation}</p>
            </CardBody>
          </Card>
        )}
      </div>

      {/* 9. Analyst Q&A */}
      <AnalystBox />
    </div>
  );
}
