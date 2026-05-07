// ── Action Engine ─────────────────────────────────────────────────────────────

export type ActionType = "reduce" | "increase" | "hedge" | "wait" | "review";
export type ActionPriority = "low" | "medium" | "high";

export interface Action {
  id: string;
  asset_symbol: string | null;
  portfolio_id: string | null;
  action_type: ActionType;
  priority: ActionPriority;
  title: string;
  message: string;
  rationale: Record<string, unknown>;
  created_at: string;
}

// ── Price & Forecast ────────────────────────────────────────────────────────

export interface LatestPrice {
  date: string;
  close: number;
  change_pct: number;
}

export interface Forecast {
  id?: string;
  horizon_days: number;
  direction: string;
  probability: number;
  confidence: number;
  expected_min_price: number;
  expected_max_price: number;
  generated_at: string;
}

// ── Forecast Components ───────────────────────────────────────────────────────

export interface ForecastComponent {
  id: string;
  forecast_id: string;
  component_type: string;
  direction: string;
  probability: number;
  confidence: number;
  weight: number;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface ForecastConsensus {
  forecast_id: string;
  components: ForecastComponent[];
  consensus_direction: string;
  consensus_probability: number;
  consensus_confidence: number;
  disagreement_score: number;
  component_count: number;
}

// ── Backtest Metrics ──────────────────────────────────────────────────────────

export interface HorizonMetrics {
  horizon_days: number;
  total_evaluated: number;
  direction_accuracy: number | null;
  range_hit_rate: number | null;
  avg_actual_return_pct: number | null;
}

export interface AssetMetrics {
  asset_symbol: string;
  total_evaluated: number;
  direction_accuracy: number | null;
  range_hit_rate: number | null;
}

export interface BacktestMetrics {
  total_evaluated: number;
  direction_accuracy: number | null;
  range_hit_rate: number | null;
  avg_actual_return_pct: number | null;
  avg_confidence: number | null;
  accuracy_by_horizon: HorizonMetrics[];
  accuracy_by_asset: AssetMetrics[];
}

// ── Data Quality ──────────────────────────────────────────────────────────────

export interface AssetDataQuality {
  freshness_score: number;
  completeness_score: number;
  reliability_score: number;
  issues: unknown[];
  checked_at: string;
}

export interface DataQualityCheck {
  id: string;
  entity_type: string;
  entity_key: string;
  source: string;
  freshness_score: number;
  completeness_score: number;
  reliability_score: number;
  issues: unknown[];
  checked_at: string;
  created_at: string;
}

// ── Insight ───────────────────────────────────────────────────────────────────

export interface Insight {
  id: string;
  asset_symbol: string | null;
  insight_type: string;
  severity: string;
  title: string;
  message: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

// ── Market Event ──────────────────────────────────────────────────────────────

export interface MarketEvent {
  id: string;
  asset_symbol: string | null;
  factor_key: string | null;
  event_type: string;
  title: string;
  summary: string;
  source: string;
  url: string | null;
  sentiment: string;
  impact_score: number;
  occurred_at: string;
  created_at: string;
}

// ── Market Regime ─────────────────────────────────────────────────────────────

export interface MarketRegime {
  id: string;
  regime_key: string;
  label: string;
  description: string;
  detected_at: string;
  confidence: number;
  signals: Record<string, unknown>;
  created_at: string;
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
  data_quality?: AssetDataQuality;
  recent_events?: MarketEvent[];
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

// ── Macro ─────────────────────────────────────────────────────────────────────

export interface MacroOverviewItem {
  factor_key: string;
  name: string;
  category: string;
  unit: string;
  source: string | null;
  latest_value: number | null;
  latest_value_date: string | null;
  previous_value: number | null;
  change: number | null;
  trend: "up" | "down" | "flat";
}

export interface MacroHistoryPoint {
  id: string;
  factor_key: string;
  date: string;
  value: number;
  source: string;
  created_at: string;
}

// ── Crypto / Liquidity / Risk ────────────────────────────────────────────────

export interface ScoredOverview {
  liquidity_score?: number | null;
  risk_score?: number | null;
  regime?: string;
  components?: Record<string, {
    value?: number | null;
    as_of?: string;
    yoy_pct?: number | null;
    trend?: string;
    missing?: boolean;
  }>;
  missing_data: string[];
  explanation: string;
}

export interface CryptoAssetSnapshot {
  symbol: string;
  date: string | null;
  close: number | null;
  change_pct: number | null;
  momentum_7d_pct: number | null;
  momentum_30d_pct: number | null;
  realized_volatility_30d_pct: number | null;
}

export interface CryptoOverview {
  btc: CryptoAssetSnapshot;
  eth: CryptoAssetSnapshot;
  market_structure: {
    eth_btc_ratio: number | null;
    btc_dominance_pct: number | null;
    total_crypto_market_cap_usd_bn: number | null;
    altcoin_market_cap_usd_bn: number | null;
    summary: string;
  };
  missing_data: string[];
}

export interface CryptoComponent {
  value: number | null;
  as_of?: string;
  trend?: string;
  change?: number | null;
  missing: boolean;
  reason?: string;
}

export interface CryptoDerivativesOverview {
  components: Record<string, CryptoComponent>;
  leverage_risk_score: number | null;
  missing_data: string[];
  explanation: string;
}

export interface CryptoFlowsOverview {
  components: Record<string, CryptoComponent>;
  flow_score: number | null;
  missing_data: string[];
  explanation: string;
}

export interface CryptoRegime {
  regime_key: string;
  label: string;
  description: string;
  confidence: number;
  signals: string[];
  alternates: { regime_key: string; label: string; score: number; signals: string[] }[];
  detected_at: string;
}

// ── Conviction / Narrative / Regime Transition ───────────────────────────────

export type ConvictionLevel = "very_low" | "low" | "medium" | "high" | "extreme";

export interface ConvictionResponse {
  asset_symbol: string;
  horizon_days: number;
  conviction_score: number;
  conviction_level: ConvictionLevel;
  conviction_explanation: string;
  components: Record<string, number | null>;
  weights: Record<string, number>;
  missing_components: string[];
  missing_penalty: number;
  regime: { key: string | null; label: string | null; confidence: number | null };
  forecast: { direction: string; probability: number; confidence: number } | null;
}

export interface NarrativeDriver {
  factor_key: string;
  direction: "up" | "down";
  value: number | null;
  change: number | null;
  kind: "tailwind" | "headwind";
  text: string;
}

export interface RegimeTransition {
  transition_key: string | null;
  label: string | null;
  transition_direction: string | null;
  transition_strength: number;
  historical_rarity: string;
  signals: string[];
  best_candidate?: { transition_key: string; fired: string[]; expected: number } | null;
  explanation: string;
}

export interface MarketNarrative {
  asset_symbol: string;
  summary: string;
  drivers: NarrativeDriver[];
  tailwinds: string[];
  headwinds: string[];
  regime: { key: string | null; label: string | null; confidence: number | null };
  regime_transition: RegimeTransition;
  narrative_strength: number;
  missing_data: string[];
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
