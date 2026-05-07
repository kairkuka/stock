"use client";

import { useEffect, useState } from "react";
import { fetchAssets, runScenario } from "@/lib/api";
import { useDebounce } from "@/lib/hooks";
import type { Asset, ScenarioResult } from "@/types";
import { Card, CardHeader, CardBody } from "@/components/ui/Card";
import { Badge, directionVariant } from "@/components/ui/Badge";
import { Spinner } from "@/components/ui/Spinner";
import { ErrorBanner } from "@/components/ui/EmptyState";
import clsx from "clsx";

interface Override {
  key: string;
  value: string;
}

function ScenarioForecastCard({
  title,
  forecast,
  accent,
}: {
  title: string;
  forecast: ScenarioResult["baseline"] | ScenarioResult["scenario"];
  accent?: boolean;
}) {
  return (
    <Card className={clsx(accent && "border-indigo-500/40")}>
      <CardHeader>
        <div className="flex items-center gap-2">
          {accent && (
            <div className="w-2 h-2 rounded-full bg-indigo-400" />
          )}
          <span className="text-sm font-semibold text-gray-300">{title}</span>
        </div>
      </CardHeader>
      <CardBody className="space-y-4">
        <Badge variant={directionVariant(forecast.direction)} size="md">
          {forecast.direction}
        </Badge>

        <div className="grid grid-cols-2 gap-3">
          <div className="bg-gray-800/60 rounded-lg p-3">
            <p className="text-xs text-gray-500 mb-1">Вероятность</p>
            <p className="text-xl font-bold text-white">
              {(forecast.probability * 100).toFixed(1)}%
            </p>
          </div>
          <div className="bg-gray-800/60 rounded-lg p-3">
            <p className="text-xs text-gray-500 mb-1">Уверенность</p>
            <p className="text-xl font-bold text-white">
              {(forecast.confidence * 100).toFixed(1)}%
            </p>
          </div>
        </div>

        <div className="bg-gray-800/60 rounded-lg p-3">
          <p className="text-xs text-gray-500 mb-2">Диапазон цены</p>
          <div className="flex items-center justify-between gap-2">
            <span className="text-sm font-semibold text-gray-200">
              ${forecast.expected_min_price.toFixed(2)}
            </span>
            <div className="flex-1 h-1.5 bg-gray-700 rounded-full overflow-hidden">
              <div className="h-full bg-indigo-500 w-full rounded-full" />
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

export default function ScenarioPage() {
  const [assets, setAssets] = useState<Asset[]>([]);
  const [assetsLoading, setAssetsLoading] = useState(true);
  const [symbol, setSymbol] = useState("");
  const [horizon, setHorizon] = useState<number>(30);
  const [overrides, setOverrides] = useState<Override[]>([{ key: "", value: "" }]);
  const [region, setRegion] = useState("us");
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<ScenarioResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const debouncedSymbol = useDebounce(symbol, 300);

  useEffect(() => {
    fetchAssets()
      .then((a) => {
        setAssets(a);
        if (a.length > 0) setSymbol(a[0].symbol);
      })
      .catch(() => {})
      .finally(() => setAssetsLoading(false));
  }, []);

  const addOverride = () => setOverrides((prev) => [...prev, { key: "", value: "" }]);
  const removeOverride = (i: number) =>
    setOverrides((prev) => prev.filter((_, idx) => idx !== i));
  const updateOverride = (i: number, field: "key" | "value", val: string) =>
    setOverrides((prev) =>
      prev.map((o, idx) => (idx === i ? { ...o, [field]: val } : o))
    );

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!symbol) return;
    setRunning(true);
    setError(null);
    setResult(null);

    const overrideMap: Record<string, number> = {};
    for (const o of overrides) {
      if (o.key.trim() && o.value.trim()) {
        const num = parseFloat(o.value);
        if (!isNaN(num)) overrideMap[o.key.trim()] = num;
      }
    }

    try {
      const res = await runScenario({
        asset_symbol: symbol,
        horizon_days: horizon,
        overrides: overrideMap,
        region_key: region,
      });
      setResult(res);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Не удалось запустить сценарий");
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6 max-w-5xl">
      <div>
        <h2 className="text-xl font-bold text-white">Симулятор сценариев</h2>
        <p className="text-sm text-gray-400 mt-1">
          Изменяйте рыночные факторы, чтобы смоделировать альтернативные прогнозы и оценить их влияние.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        {/* Form */}
        <Card className="lg:col-span-2">
          <CardHeader>
            <span className="text-sm font-semibold text-gray-300">Параметры симуляции</span>
          </CardHeader>
          <CardBody>
            <form onSubmit={handleSubmit} className="space-y-5">
              {/* Asset selector */}
              <div>
                <label className="block text-xs font-medium text-gray-400 mb-1.5">
                  Символ актива
                </label>
                {assetsLoading ? (
                  <div className="flex items-center gap-2 text-xs text-gray-500">
                    <Spinner size="sm" /> Загрузка активов...
                  </div>
                ) : (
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
                  </select>
                )}
              </div>

              {/* Horizon */}
              <div>
                <label className="block text-xs font-medium text-gray-400 mb-1.5">
                  Горизонт
                </label>
                <div className="flex gap-2">
                  {[7, 30, 90].map((h) => (
                    <button
                      key={h}
                      type="button"
                      onClick={() => setHorizon(h)}
                      className={clsx(
                        "flex-1 py-1.5 rounded-lg text-sm font-medium border transition-colors",
                        horizon === h
                          ? "bg-indigo-600 border-indigo-600 text-white"
                          : "bg-gray-800 border-gray-700 text-gray-400 hover:border-gray-600 hover:text-gray-200"
                      )}
                    >
                      {h}д
                    </button>
                  ))}
                </div>
              </div>

              {/* Region */}
              <div>
                <label className="block text-xs font-medium text-gray-400 mb-1.5">
                  Регион
                </label>
                <select
                  value={region}
                  onChange={(e) => setRegion(e.target.value)}
                  className="w-full bg-gray-800 border border-gray-700 text-gray-200 text-sm rounded-lg px-3 py-2 focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
                >
                  <option value="global">Глобальный</option>
                  <option value="us">США</option>
                  <option value="kz">Казахстан</option>
                  <option value="cn">Китай</option>
                </select>
              </div>

              {/* Factor Overrides */}
              <div>
                <div className="flex items-center justify-between mb-2">
                  <label className="text-xs font-medium text-gray-400">
                    Изменения факторов
                  </label>
                  <button
                    type="button"
                    onClick={addOverride}
                    className="text-xs text-indigo-400 hover:text-indigo-300 flex items-center gap-1"
                  >
                    <svg className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
                    </svg>
                    Добавить фактор
                  </button>
                </div>
                <div className="space-y-2">
                  {overrides.map((o, i) => (
                    <div key={i} className="flex gap-2 items-center">
                      <input
                        type="text"
                        placeholder="Ключ фактора"
                        value={o.key}
                        onChange={(e) => updateOverride(i, "key", e.target.value)}
                        className="flex-1 bg-gray-800 border border-gray-700 text-gray-200 text-xs rounded-lg px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-indigo-500 placeholder-gray-600"
                      />
                      <input
                        type="number"
                        placeholder="Значение"
                        value={o.value}
                        onChange={(e) => updateOverride(i, "value", e.target.value)}
                        className="w-20 bg-gray-800 border border-gray-700 text-gray-200 text-xs rounded-lg px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-indigo-500 placeholder-gray-600"
                      />
                      <button
                        type="button"
                        onClick={() => removeOverride(i)}
                        className="text-gray-600 hover:text-red-400 transition-colors"
                        title="Удалить"
                      >
                        <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                          <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                        </svg>
                      </button>
                    </div>
                  ))}
                </div>
              </div>

              {error && <ErrorBanner message={error} />}

              <button
                type="submit"
                disabled={running || !debouncedSymbol}
                className="w-full flex items-center justify-center gap-2 bg-indigo-600 hover:bg-indigo-500 disabled:bg-indigo-900 disabled:cursor-not-allowed text-white font-medium text-sm py-2.5 rounded-lg transition-colors"
              >
                {running ? (
                  <>
                    <Spinner size="sm" />
                    Запуск симуляции...
                  </>
                ) : (
                  <>
                    <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M5.25 5.653c0-.856.917-1.398 1.667-.986l11.54 6.348a1.125 1.125 0 010 1.971l-11.54 6.347a1.125 1.125 0 01-1.667-.985V5.653z" />
                    </svg>
                    Запустить симуляцию
                  </>
                )}
              </button>
            </form>
          </CardBody>
        </Card>

        {/* Results */}
        <div className="lg:col-span-3 space-y-4">
          {!result && !running && (
            <div className="flex items-center justify-center h-full min-h-[300px] text-center">
              <div>
                <div className="w-16 h-16 rounded-full bg-gray-800 flex items-center justify-center mx-auto mb-4">
                  <svg className="w-7 h-7 text-gray-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M9.75 3.104v5.714a2.25 2.25 0 01-.659 1.591L5 14.5M9.75 3.104c-.251.023-.501.05-.75.082m.75-.082a24.301 24.301 0 014.5 0m0 0v5.714c0 .597.237 1.17.659 1.591L19.8 15.3M14.25 3.104c.251.023.501.05.75.082M19.8 15.3l-1.57.393A9.065 9.065 0 0112 15a9.065 9.065 0 00-6.23-.693L5 14.5m14.8.8l1.402 1.402c1.232 1.232.65 3.318-1.067 3.611A48.309 48.309 0 0112 21c-2.773 0-5.491-.235-8.135-.687-1.718-.293-2.3-2.379-1.067-3.61L5 14.5" />
                  </svg>
                </div>
                <p className="text-gray-500 text-sm">
                  Настройте параметры и запустите симуляцию, чтобы увидеть результаты
                </p>
              </div>
            </div>
          )}

          {running && (
            <div className="flex items-center justify-center h-full min-h-[300px]">
              <div className="text-center space-y-3">
                <Spinner size="lg" />
                <p className="text-gray-400 text-sm">Запуск симуляции сценария...</p>
              </div>
            </div>
          )}

          {result && !running && (
            <>
              {/* Baseline vs Scenario */}
              <div className="grid grid-cols-2 gap-4">
                <ScenarioForecastCard title="Базовый" forecast={result.baseline} />
                <ScenarioForecastCard title="Сценарий" forecast={result.scenario} accent />
              </div>

              {/* Delta */}
              <Card>
                <CardHeader>
                  <span className="text-sm font-semibold text-gray-300">Анализ изменений</span>
                </CardHeader>
                <CardBody>
                  <div className="grid grid-cols-3 gap-4">
                    <div className="text-center">
                      <p className="text-xs text-gray-500 mb-1">Изменение вероятности</p>
                      <p
                        className={clsx(
                          "text-xl font-bold",
                          result.delta.probability_change > 0 ? "text-emerald-400" :
                          result.delta.probability_change < 0 ? "text-red-400" : "text-gray-400"
                        )}
                      >
                        {result.delta.probability_change > 0 ? "+" : ""}
                        {(result.delta.probability_change * 100).toFixed(1)}%
                      </p>
                    </div>
                    <div className="text-center">
                      <p className="text-xs text-gray-500 mb-1">Изменение уверенности</p>
                      <p
                        className={clsx(
                          "text-xl font-bold",
                          result.delta.confidence_change > 0 ? "text-emerald-400" :
                          result.delta.confidence_change < 0 ? "text-red-400" : "text-gray-400"
                        )}
                      >
                        {result.delta.confidence_change > 0 ? "+" : ""}
                        {(result.delta.confidence_change * 100).toFixed(1)}%
                      </p>
                    </div>
                    <div className="text-center">
                      <p className="text-xs text-gray-500 mb-1">Направление изменилось</p>
                      <p className={clsx(
                        "text-xl font-bold",
                        result.delta.direction_changed ? "text-orange-400" : "text-emerald-400"
                      )}>
                        {result.delta.direction_changed ? "Да" : "Нет"}
                      </p>
                    </div>
                  </div>
                </CardBody>
              </Card>

              {/* Impact Explanation */}
              {result.impact_explanation && result.impact_explanation.length > 0 && (
                <Card>
                  <CardHeader>
                    <span className="text-sm font-semibold text-gray-300">Анализ влияния</span>
                  </CardHeader>
                  <CardBody>
                    <ul className="space-y-2">
                      {result.impact_explanation.map((line, i) => (
                        <li key={i} className="flex items-start gap-2.5 text-sm text-gray-300">
                          <span className="text-indigo-400 mt-0.5 shrink-0">&#8226;</span>
                          <span>{line}</span>
                        </li>
                      ))}
                    </ul>
                  </CardBody>
                </Card>
              )}

              {/* Applied overrides */}
              {Object.keys(result.applied_overrides).length > 0 && (
                <Card>
                  <CardHeader>
                    <span className="text-sm font-semibold text-gray-300">Применённые изменения</span>
                  </CardHeader>
                  <CardBody>
                    <div className="flex flex-wrap gap-2">
                      {Object.entries(result.applied_overrides).map(([k, v]) => (
                        <div key={k} className="flex items-center gap-1.5 bg-gray-800 rounded-lg px-3 py-1.5">
                          <span className="font-mono text-xs text-indigo-400">{k}</span>
                          <span className="text-gray-500 text-xs">=</span>
                          <span className="text-xs font-semibold text-gray-200">{v}</span>
                        </div>
                      ))}
                    </div>
                  </CardBody>
                </Card>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
