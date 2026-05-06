// ── Price & Forecast ────────────────────────────────────────────────────────

export interface LatestPrice {
  date: string;
  close: number;
  change_pct: number;
}

export interface Forecast {
  horizon_days: number;
  direction: string;
  probability: number;
  confidence: number;
  expected_min_price: number;
  expected_max_price: number;
  generated_at: string;
}

// ── Dashboard ────────────────────────────────────────────────────────────────

export interface DashboardAsset {
  symbol: string;
  name: string;
  asset_type: string;
  latest_price: LatestPrice | null;
  forecasts: Forecast[];
}

// ── Assets ───────────────────────────────────────────────────────────────────

export interface Asset {
  id: string;
  symbol: string;
  name: string;
  type: string;
  description: string;
  unit: string;
  source: string;
  created_at: string;
}

// ── Asset Detail ─────────────────────────────────────────────────────────────

export interface PriceHistory {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface KeyDriver {
  factor_key: string;
  direction: string;
  magnitude: number;
  description: string;
}

export interface Risk {
  level: string;
  description: string;
}

export interface ConfidenceNote {
  level: string;
  note: string;
}

export interface Explanation {
  id: string;
  forecast_id: string;
  asset_symbol: string;
  summary: string;
  key_drivers: KeyDriver[];
  risks: Risk[];
  confidence_notes: ConfidenceNote[];
  created_at: string;
}

export interface Factor {
  factor_key: string;
  relationship_type: string;
  weight: number;
  impact: number;
  description: string;
}

export interface AssetDetail {
  symbol: string;
  name: string;
  asset_type: string;
  latest_price: LatestPrice | null;
  price_history: PriceHistory[];
  forecast_7d: Forecast | null;
  forecast_30d: Forecast | null;
  forecast_90d: Forecast | null;
  explanation_7d: Explanation | null;
  explanation_30d: Explanation | null;
  explanation_90d: Explanation | null;
  factors: Factor[];
  decision_notes?: DecisionNote[];
}

// ── Scenario ─────────────────────────────────────────────────────────────────

export interface ScenarioRequest {
  asset_symbol: string;
  horizon_days: number;
  overrides: Record<string, number>;
  region_key?: string;
}

export interface ScenarioForecast {
  direction: string;
  probability: number;
  confidence: number;
  expected_min_price: number;
  expected_max_price: number;
}

export interface ScenarioDelta {
  probability_change: number;
  confidence_change: number;
  direction_changed: boolean;
}

export interface ScenarioResult {
  asset_symbol: string;
  horizon_days: number;
  baseline: ScenarioForecast;
  scenario: ScenarioForecast;
  delta: ScenarioDelta;
  applied_overrides: Record<string, number>;
  impact_explanation: string[];
}

// ── Alerts ───────────────────────────────────────────────────────────────────

export interface Alert {
  id: string;
  alert_type: string;
  severity: string;
  title: string;
  message: string;
  asset_symbol: string;
  horizon_days: number | null;
  is_read: boolean;
  triggered_at: string;
  read_at: string | null;
}

// ── Portfolio ─────────────────────────────────────────────────────────────────

export interface Portfolio {
  id: string;
  user_id: string;
  name: string;
  created_at: string;
}

export interface Position {
  id: string | null;
  asset_symbol: string;
  quantity: number;
  avg_price: number;
  cost_basis: number;
  current_price: number | null;
  value: number | null;
  weight: number | null;
  pnl: number | null;
  pnl_pct: number | null;
  forecast: { direction: string; probability: number; confidence: number } | null;
  risk_level: string;
}

export interface PortfolioAnalysis {
  portfolio_id: string;
  portfolio_name: string;
  total_value: number | null;
  positions: Position[];
  overall_risk: string;
  risk_drivers: string[];
}

export interface PositionCreate {
  asset_symbol: string;
  quantity: number;
  avg_price: number;
}

// ── Analyst ───────────────────────────────────────────────────────────────────

export interface AnalystRequest {
  question: string;
  asset_symbol?: string;
  portfolio_id?: string;
  region_key?: string;
}

export interface AnalystSources {
  forecast: unknown;
  explanation: unknown;
  market_regime: unknown;
  factor_relations: unknown;
  portfolio_analysis: unknown;
}

export interface AnalystResponse {
  question: string;
  question_type: string;
  answer: string;
  sources: AnalystSources;
  suggested_followups: string[];
}

// ── Forecast Generate ─────────────────────────────────────────────────────────

export interface ForecastRequest {
  asset_symbol: string;
  horizon_days: number;
  region_key?: string;
}

// ── Decision Notes ────────────────────────────────────────────────────────────

export type NoteType = "observation" | "decision" | "hypothesis" | "mistake" | "review";

export interface DecisionNote {
  id: string;
  user_id: string | null;
  asset_symbol: string | null;
  forecast_id: string | null;
  portfolio_id: string | null;
  note_type: NoteType;
  title: string;
  content: string;
  tags: string[];
  review_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface NoteCreate {
  note_type: NoteType;
  title: string;
  content: string;
  asset_symbol?: string;
  tags?: string[];
  review_at?: string | null;
}

export interface NoteUpdate {
  note_type?: NoteType;
  title?: string;
  content?: string;
  tags?: string[];
  review_at?: string | null;
}

// ── Reviews ───────────────────────────────────────────────────────────────────

export interface HorizonAccuracy {
  horizon_days: number;
  count: number;
  accuracy: number;
}

export interface MistakePattern {
  type: string;
  count: number;
  description: string;
}

export interface CalibrationBucket {
  confidence_range: string;
  count: number;
  accuracy: number | null;
}

export interface NoteDue {
  id: string;
  note_type: string;
  title: string;
  asset_symbol: string | null;
  review_at: string | null;
  tags: string[];
}

export interface ReviewSummary {
  asset_symbol: string | null;
  total_forecasts_reviewed: number;
  direction_accuracy: number | null;
  horizon_accuracy: HorizonAccuracy[];
  common_mistakes: MistakePattern[];
  lessons: string[];
  calibration: CalibrationBucket[];
  notes_due_for_review: NoteDue[];
  generated_at: string;
}

export interface Mistake {
  source: "forecast_evaluation" | "decision_note";
  asset_symbol: string | null;
  horizon_days?: number;
  forecast_direction?: string;
  actual_direction?: string;
  confidence?: number;
  probability?: number;
  evaluated_at?: string;
  note_id?: string;
  title?: string;
  content?: string;
  tags?: string[];
  created_at?: string;
  description: string;
}
