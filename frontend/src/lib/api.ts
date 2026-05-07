import type {
  DashboardAsset,
  Asset,
  AssetDetail,
  ScenarioRequest,
  ScenarioResult,
  Alert,
  Portfolio,
  PortfolioAnalysis,
  PositionCreate,
  AnalystRequest,
  AnalystResponse,
  ForecastRequest,
  Forecast,
  DecisionNote,
  NoteCreate,
  NoteUpdate,
  ReviewSummary,
  Mistake,
  CalibrationBucket,
  BacktestMetrics,
  DataQualityCheck,
  Insight,
  MarketEvent,
  MarketRegime,
  ForecastComponent,
  ForecastConsensus,
  Action,
  MacroOverviewItem,
  MacroHistoryPoint,
  ScoredOverview,
  CryptoOverview,
  CryptoDerivativesOverview,
  CryptoFlowsOverview,
  CryptoRegime,
  ConvictionResponse,
  MarketNarrative,
  RegimeTransition,
} from "@/types";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const MAX_RETRIES = 3;
const RETRY_BASE_MS = 300;

function isRetryable(err: unknown): boolean {
  // Only retry on network-level failures (TypeError), not HTTP errors
  return err instanceof TypeError;
}

async function apiFetch<T>(
  path: string,
  options?: RequestInit
): Promise<T> {
  let lastError: unknown;

  for (let attempt = 0; attempt < MAX_RETRIES; attempt++) {
    if (attempt > 0) {
      await new Promise((r) => setTimeout(r, RETRY_BASE_MS * 2 ** (attempt - 1)));
    }

    try {
      const res = await fetch(`${BASE}${path}`, {
        cache: "no-store",
        headers: {
          "Content-Type": "application/json",
          ...(options?.headers ?? {}),
        },
        ...options,
      });

      if (!res.ok) {
        const text = await res.text().catch(() => res.statusText);
        throw new Error(`API ${res.status}: ${text}`);
      }

      if (res.status === 204) return undefined as T;

      return res.json() as Promise<T>;
    } catch (err) {
      lastError = err;
      if (!isRetryable(err)) throw err;
    }
  }

  throw lastError;
}

// ── Dashboard ─────────────────────────────────────────────────────────────────

export async function fetchDashboard(): Promise<DashboardAsset[]> {
  return apiFetch<DashboardAsset[]>("/dashboard");
}

// ── Assets ────────────────────────────────────────────────────────────────────

export async function fetchAssets(): Promise<Asset[]> {
  return apiFetch<Asset[]>("/assets");
}

export async function fetchAssetDetail(symbol: string): Promise<AssetDetail> {
  return apiFetch<AssetDetail>(`/assets/${encodeURIComponent(symbol)}/detail`);
}

// ── Scenario ──────────────────────────────────────────────────────────────────

export async function runScenario(body: ScenarioRequest): Promise<ScenarioResult> {
  return apiFetch<ScenarioResult>("/scenario", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

// ── Alerts ────────────────────────────────────────────────────────────────────

export interface AlertsParams {
  unread?: boolean;
  severity?: string;
  asset?: string;
  limit?: number;
}

export async function fetchAlerts(params?: AlertsParams): Promise<Alert[]> {
  const qs = new URLSearchParams();
  if (params?.unread !== undefined) qs.set("unread", String(params.unread));
  if (params?.severity) qs.set("severity", params.severity);
  if (params?.asset) qs.set("asset", params.asset);
  if (params?.limit !== undefined) qs.set("limit", String(params.limit));
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<Alert[]>(`/alerts${query}`);
}

export async function markAlertRead(id: string): Promise<Alert> {
  return apiFetch<Alert>(`/alerts/${encodeURIComponent(id)}/read`, {
    method: "PATCH",
  });
}

export async function markAllAlertsRead(): Promise<{ marked_read: number }> {
  return apiFetch<{ marked_read: number }>("/alerts/read-all", {
    method: "PATCH",
  });
}

// ── Portfolios ────────────────────────────────────────────────────────────────

export async function fetchPortfolios(): Promise<Portfolio[]> {
  return apiFetch<Portfolio[]>("/portfolios");
}

export async function createPortfolio(name: string): Promise<Portfolio> {
  return apiFetch<Portfolio>("/portfolios", {
    method: "POST",
    body: JSON.stringify({ name }),
  });
}

export async function fetchPortfolioAnalysis(id: string): Promise<PortfolioAnalysis> {
  return apiFetch<PortfolioAnalysis>(`/portfolios/${encodeURIComponent(id)}/analysis`);
}

export async function addPosition(
  portfolioId: string,
  body: PositionCreate
): Promise<unknown> {
  return apiFetch<unknown>(`/portfolios/${encodeURIComponent(portfolioId)}/positions`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function deletePosition(
  portfolioId: string,
  positionId: string
): Promise<void> {
  await apiFetch<void>(
    `/portfolios/${encodeURIComponent(portfolioId)}/positions/${encodeURIComponent(positionId)}`,
    { method: "DELETE" }
  );
}

// ── Analyst ───────────────────────────────────────────────────────────────────

export async function askAnalyst(body: AnalystRequest): Promise<AnalystResponse> {
  return apiFetch<AnalystResponse>("/analyst/ask", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

// ── Forecasts ─────────────────────────────────────────────────────────────────

export async function generateForecast(body: ForecastRequest): Promise<Forecast> {
  return apiFetch<Forecast>("/forecasts/generate", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

// ── Decision Notes ────────────────────────────────────────────────────────────

export interface NotesParams {
  asset_symbol?: string;
  note_type?: string;
  tag?: string;
  limit?: number;
  offset?: number;
}

export async function fetchNotes(params?: NotesParams): Promise<DecisionNote[]> {
  const qs = new URLSearchParams();
  if (params?.asset_symbol) qs.set("asset_symbol", params.asset_symbol);
  if (params?.note_type) qs.set("note_type", params.note_type);
  if (params?.tag) qs.set("tag", params.tag);
  if (params?.limit !== undefined) qs.set("limit", String(params.limit));
  if (params?.offset !== undefined) qs.set("offset", String(params.offset));
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<DecisionNote[]>(`/decision-notes${query}`);
}

export async function fetchReviewDue(limit?: number): Promise<DecisionNote[]> {
  const query = limit !== undefined ? `?limit=${limit}` : "";
  return apiFetch<DecisionNote[]>(`/decision-notes/review-due${query}`);
}

export async function createNote(body: NoteCreate): Promise<DecisionNote> {
  return apiFetch<DecisionNote>("/decision-notes", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function updateNote(id: string, body: NoteUpdate): Promise<DecisionNote> {
  return apiFetch<DecisionNote>(`/decision-notes/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export async function deleteNote(id: string): Promise<void> {
  await apiFetch<void>(`/decision-notes/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });
}

// ── Reviews ───────────────────────────────────────────────────────────────────

export async function fetchReviewSummary(asset?: string): Promise<ReviewSummary> {
  const query = asset ? `?asset=${encodeURIComponent(asset)}` : "";
  return apiFetch<ReviewSummary>(`/reviews/summary${query}`);
}

export async function fetchMistakes(asset?: string, limit?: number): Promise<Mistake[]> {
  const qs = new URLSearchParams();
  if (asset) qs.set("asset", asset);
  if (limit !== undefined) qs.set("limit", String(limit));
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<Mistake[]>(`/reviews/mistakes${query}`);
}

export async function fetchAccuracyVsConfidence(asset?: string): Promise<CalibrationBucket[]> {
  const query = asset ? `?asset=${encodeURIComponent(asset)}` : "";
  return apiFetch<CalibrationBucket[]>(`/reviews/accuracy-vs-confidence${query}`);
}

// ── Backtest Metrics ──────────────────────────────────────────────────────────

export async function fetchBacktestMetrics(
  asset?: string,
  horizonDays?: number,
): Promise<BacktestMetrics> {
  const qs = new URLSearchParams();
  if (asset) qs.set("asset", asset);
  if (horizonDays !== undefined) qs.set("horizon_days", String(horizonDays));
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<BacktestMetrics>(`/backtests/metrics${query}`);
}

// ── Data Quality ──────────────────────────────────────────────────────────────

export async function fetchDataQuality(entityType?: string): Promise<DataQualityCheck[]> {
  const query = entityType ? `?entity_type=${encodeURIComponent(entityType)}` : "";
  return apiFetch<DataQualityCheck[]>(`/data-quality${query}`);
}

// ── Insights ──────────────────────────────────────────────────────────────────

export interface InsightsParams {
  asset?: string;
  severity?: string;
  type?: string;
  limit?: number;
}

export async function fetchInsights(params?: InsightsParams): Promise<Insight[]> {
  const qs = new URLSearchParams();
  if (params?.asset) qs.set("asset", params.asset);
  if (params?.severity) qs.set("severity", params.severity);
  if (params?.type) qs.set("type", params.type);
  if (params?.limit !== undefined) qs.set("limit", String(params.limit));
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<Insight[]>(`/insights${query}`);
}

// ── Events ────────────────────────────────────────────────────────────────────

export async function fetchRecentEvents(limit?: number): Promise<MarketEvent[]> {
  const query = limit !== undefined ? `?limit=${limit}` : "";
  return apiFetch<MarketEvent[]>(`/events/recent${query}`);
}

// ── Market Regime ─────────────────────────────────────────────────────────────

export async function fetchLatestRegime(): Promise<MarketRegime> {
  return apiFetch<MarketRegime>("/market-regimes/latest");
}

// ── Forecast Components ───────────────────────────────────────────────────────

export async function fetchForecastComponents(forecastId: string): Promise<ForecastComponent[]> {
  return apiFetch<ForecastComponent[]>(`/forecasts/${encodeURIComponent(forecastId)}/components`);
}

export async function fetchForecastConsensus(forecastId: string): Promise<ForecastConsensus> {
  return apiFetch<ForecastConsensus>(`/forecasts/${encodeURIComponent(forecastId)}/consensus`);
}

export async function fetchLatestForecast(asset: string, horizonDays: number): Promise<Forecast> {
  return apiFetch<Forecast>(
    `/forecasts/latest?asset=${encodeURIComponent(asset)}&horizon_days=${horizonDays}`,
  );
}

// ── Actions ───────────────────────────────────────────────────────────────────

export interface ActionsParams {
  asset?: string;
  portfolio_id?: string;
  action_type?: string;
  priority?: string;
  limit?: number;
}

export async function fetchActions(params?: ActionsParams): Promise<Action[]> {
  const qs = new URLSearchParams();
  if (params?.asset) qs.set("asset", params.asset);
  if (params?.portfolio_id) qs.set("portfolio_id", params.portfolio_id);
  if (params?.action_type) qs.set("action_type", params.action_type);
  if (params?.priority) qs.set("priority", params.priority);
  if (params?.limit !== undefined) qs.set("limit", String(params.limit));
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<Action[]>(`/actions${query}`);
}

// ── Macro ─────────────────────────────────────────────────────────────────────

export async function fetchMacroOverview(): Promise<MacroOverviewItem[]> {
  return apiFetch<MacroOverviewItem[]>("/macro/overview");
}

export async function fetchMacroHistory(
  factor: string,
  from?: string,
  to?: string,
): Promise<MacroHistoryPoint[]> {
  const qs = new URLSearchParams({ factor });
  if (from) qs.set("from", from);
  if (to) qs.set("to", to);
  return apiFetch<MacroHistoryPoint[]>(`/macro/history?${qs.toString()}`);
}

// ── Liquidity / Risk / Crypto ────────────────────────────────────────────────

export async function fetchLiquidityOverview(): Promise<ScoredOverview> {
  return apiFetch<ScoredOverview>("/liquidity/overview");
}

export async function fetchLiquidityScore(): Promise<ScoredOverview> {
  return apiFetch<ScoredOverview>("/liquidity/score");
}

export async function fetchRiskOverview(): Promise<ScoredOverview> {
  return apiFetch<ScoredOverview>("/risk/overview");
}

export async function fetchRiskScore(): Promise<ScoredOverview> {
  return apiFetch<ScoredOverview>("/risk/score");
}

export async function fetchCryptoOverview(): Promise<CryptoOverview> {
  return apiFetch<CryptoOverview>("/crypto/overview");
}

export async function fetchCryptoDerivatives(): Promise<CryptoDerivativesOverview> {
  return apiFetch<CryptoDerivativesOverview>("/crypto/derivatives");
}

export async function fetchCryptoFlows(): Promise<CryptoFlowsOverview> {
  return apiFetch<CryptoFlowsOverview>("/crypto/flows");
}

export async function fetchCryptoRegime(): Promise<CryptoRegime> {
  return apiFetch<CryptoRegime>("/crypto/regime/latest");
}

// ── Conviction / Narrative / Regime Transitions ──────────────────────────────

export async function fetchConviction(asset: string, horizon: number = 7): Promise<ConvictionResponse> {
  return apiFetch<ConvictionResponse>(
    `/conviction?asset=${encodeURIComponent(asset)}&horizon_days=${horizon}`
  );
}

export async function fetchNarrative(asset: string): Promise<MarketNarrative> {
  return apiFetch<MarketNarrative>(`/narrative?asset=${encodeURIComponent(asset)}`);
}

export async function fetchRegimeTransitions(): Promise<RegimeTransition> {
  return apiFetch<RegimeTransition>("/regime/transitions");
}
