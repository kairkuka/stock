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
