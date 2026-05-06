/**
 * Portfolio page: loads portfolios, shows positions and risk analysis.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import React from "react";

vi.mock("next/navigation", () => ({
  useRouter: vi.fn(() => ({ push: vi.fn() })),
  usePathname: vi.fn(() => "/portfolio"),
}));
vi.mock("next/link", () => ({
  default: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),
}));
vi.mock("@/lib/api", () => ({
  fetchPortfolios: vi.fn(),
  createPortfolio: vi.fn(),
  fetchPortfolioAnalysis: vi.fn(),
  addPosition: vi.fn(),
  deletePosition: vi.fn(),
  fetchAssets: vi.fn(),
}));

import {
  fetchPortfolios,
  fetchPortfolioAnalysis,
  fetchAssets,
} from "@/lib/api";
import PortfolioPage from "@/app/portfolio/page";

const MOCK_PORTFOLIO = {
  id: "p1",
  name: "My Portfolio",
  user_id: "u1",
  created_at: "2024-05-01T00:00:00Z",
};

const MOCK_ANALYSIS = {
  portfolio_id: "p1",
  portfolio_name: "My Portfolio",
  overall_risk: "high",
  total_value: 50000,
  risk_drivers: [],
  positions: [
    {
      id: "pos1",
      asset_symbol: "BTC",
      quantity: 1.0,
      avg_price: 48000,
      current_price: 50000,
      current_value: 50000,
      unrealized_pnl: 2000,
      unrealized_pnl_pct: 4.17,
      weight: 1.0,
      risk_level: "high",
      direction: "up",
      probability: 0.70,
    },
  ],
  forecast_summary: { bullish: 1, bearish: 0, neutral: 0 },
  generated_at: "2024-05-01T12:00:00Z",
};

const MOCK_ASSETS = [
  { id: "a1", symbol: "BTC", name: "Bitcoin", type: "crypto" },
];

describe("Portfolio page", () => {
  beforeEach(() => {
    vi.mocked(fetchPortfolios).mockResolvedValue([MOCK_PORTFOLIO] as any);
    vi.mocked(fetchPortfolioAnalysis).mockResolvedValue(MOCK_ANALYSIS as any);
    vi.mocked(fetchAssets).mockResolvedValue(MOCK_ASSETS as any);
  });

  it("renders the Portfolio header", async () => {
    render(<PortfolioPage />);
    // The h2 title "Portfolio" is always shown after loading
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /portfolio/i })).toBeInTheDocument();
    });
  });

  it("renders BTC position symbol", async () => {
    render(<PortfolioPage />);
    await waitFor(() => {
      expect(screen.getByText("BTC")).toBeInTheDocument();
    }, { timeout: 2000 });
  });

  it("renders overall risk level from analysis", async () => {
    render(<PortfolioPage />);
    await waitFor(() => {
      // "high" appears in the overall risk badge
      const riskBadges = screen.getAllByText(/high/i);
      expect(riskBadges.length).toBeGreaterThan(0);
    }, { timeout: 2000 });
  });

  it("renders total portfolio value", async () => {
    render(<PortfolioPage />);
    await waitFor(() => {
      // $50,000.00 appears in the Total Value stat card (may also appear in table)
      const matches = screen.getAllByText(/\$50[,\s.]?000/);
      expect(matches.length).toBeGreaterThan(0);
    }, { timeout: 2000 });
  });

  it("shows empty state when no portfolios exist", async () => {
    vi.mocked(fetchPortfolios).mockResolvedValue([]);
    render(<PortfolioPage />);
    await waitFor(() => {
      expect(screen.getByText(/no portfolios/i)).toBeInTheDocument();
    }, { timeout: 2000 });
  });
});
