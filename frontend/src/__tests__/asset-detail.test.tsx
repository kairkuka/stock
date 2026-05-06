/**
 * Asset detail page: renders price chart, forecasts, and explanation for BTC.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import React from "react";

// ── Next.js stubs ─────────────────────────────────────────────────────────────
vi.mock("next/navigation", () => ({
  useRouter: vi.fn(() => ({ push: vi.fn(), back: vi.fn() })),
  useParams: vi.fn(() => ({ symbol: "BTC" })),
  usePathname: vi.fn(() => "/assets/BTC"),
}));
vi.mock("next/link", () => ({
  default: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),
}));

// ── Recharts stub (avoids ResizeObserver issues in jsdom) ─────────────────────
vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="chart-container">{children}</div>
  ),
  LineChart: ({ children }: { children: React.ReactNode }) => <svg>{children}</svg>,
  Line: () => null,
  XAxis: () => null,
  YAxis: () => null,
  Tooltip: () => null,
  CartesianGrid: () => null,
  Legend: () => null,
}));

// ── API stubs ─────────────────────────────────────────────────────────────────
vi.mock("@/lib/api", () => ({
  fetchAssetDetail: vi.fn(),
  generateForecast: vi.fn(),
}));

import { fetchAssetDetail } from "@/lib/api";
import AssetDetailPage from "@/app/assets/[symbol]/page";

const MOCK_FORECAST = {
  id: "f1",
  asset_symbol: "BTC",
  horizon_days: 7,
  direction: "up",
  probability: 0.70,
  confidence: 0.80,
  confidence_breakdown: { momentum_signal: 0.7 },
  expected_min_price: 48000,
  expected_max_price: 53000,
  base_price: 50000,
  market_regime_key: "bull_trend",
  region_key: "global",
  generated_at: "2024-05-01T12:00:00Z",
  created_at: "2024-05-01T12:00:00Z",
};

const MOCK_DETAIL = {
  symbol: "BTC",
  name: "Bitcoin",
  type: "crypto",
  latest_price: {
    date: "2024-05-01",
    open: 49000,
    high: 51000,
    low: 48500,
    close: 50000,
    volume: 25000000000,
    change_pct: 2.5,
  },
  price_history: [
    { date: "2024-04-30", open: 48000, high: 50000, low: 47500, close: 49000, volume: null },
    { date: "2024-05-01", open: 49000, high: 51000, low: 48500, close: 50000, volume: null },
  ],
  forecast_7d: MOCK_FORECAST,
  forecast_30d: null,
  forecast_90d: null,
  explanations: [
    {
      id: "e1",
      forecast_id: "f1",
      asset_symbol: "BTC",
      summary: "Strong bullish momentum driven by institutional demand.",
      key_drivers: [{ factor: "momentum", contribution: 0.7 }],
      risks: [],
      confidence_notes: [],
      created_at: "2024-05-01T12:00:00Z",
    },
  ],
  factor_relations: [],
};

describe("Asset detail page", () => {
  beforeEach(() => {
    vi.mocked(fetchAssetDetail).mockResolvedValue(MOCK_DETAIL as any);
  });

  it("renders BTC asset name", async () => {
    render(<AssetDetailPage />);

    await waitFor(() => {
      expect(screen.getByText("Bitcoin")).toBeInTheDocument();
    });
  });

  it("renders the latest close price", async () => {
    render(<AssetDetailPage />);

    await waitFor(() => {
      expect(screen.getByText(/50[,\s]?000/)).toBeInTheDocument();
    });
  });

  it("renders forecast direction badge", async () => {
    render(<AssetDetailPage />);

    await waitFor(() => {
      expect(screen.getByText(/up/i)).toBeInTheDocument();
    });
  });

  it("renders the price chart container", async () => {
    render(<AssetDetailPage />);

    await waitFor(() => {
      expect(screen.getByTestId("chart-container")).toBeInTheDocument();
    });
  });

  it("shows 404 state when asset not found", async () => {
    vi.mocked(fetchAssetDetail).mockRejectedValue(new Error("API 404: Asset not found"));
    render(<AssetDetailPage />);

    await waitFor(() => {
      expect(screen.getByText(/not found|404/i)).toBeInTheDocument();
    });
  });
});
