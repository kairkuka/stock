/**
 * Dashboard page: renders asset cards with live price and forecast pills.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import React from "react";

// ── Next.js stubs ─────────────────────────────────────────────────────────────
vi.mock("next/navigation", () => ({
  useRouter: vi.fn(() => ({ push: vi.fn(), back: vi.fn() })),
  usePathname: vi.fn(() => "/dashboard"),
}));
vi.mock("next/link", () => ({
  default: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),
}));

// ── API stubs ─────────────────────────────────────────────────────────────────
vi.mock("@/lib/api", () => ({
  fetchDashboard: vi.fn(),
}));

import { fetchDashboard } from "@/lib/api";
import DashboardPage from "@/app/dashboard/page";

const MOCK_DASHBOARD = [
  {
    symbol: "BTC",
    name: "Bitcoin",
    type: "crypto",
    latest_price: { date: "2024-05-01", close: 50000, change_pct: 2.5 },
    forecasts: [
      { id: "f1", asset_symbol: "BTC", horizon_days: 7, direction: "up", probability: 0.70, confidence: 0.80 },
      { id: "f2", asset_symbol: "BTC", horizon_days: 30, direction: "up", probability: 0.65, confidence: 0.75 },
    ],
  },
  {
    symbol: "GOLD",
    name: "Gold",
    type: "commodity",
    latest_price: { date: "2024-05-01", close: 2300, change_pct: -0.5 },
    forecasts: [],
  },
];

describe("Dashboard page", () => {
  beforeEach(() => {
    vi.mocked(fetchDashboard).mockResolvedValue(MOCK_DASHBOARD as any);
  });

  it("renders asset symbols after data loads", async () => {
    render(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getByText("BTC")).toBeInTheDocument();
    });
    expect(screen.getByText("GOLD")).toBeInTheDocument();
  });

  it("renders forecast probability pills", async () => {
    render(<DashboardPage />);

    await waitFor(() => {
      // 70% probability pill for BTC 7d forecast
      expect(screen.getByText(/70%/)).toBeInTheDocument();
    });
  });

  it("shows empty state when no assets", async () => {
    vi.mocked(fetchDashboard).mockResolvedValue([]);
    render(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getByText(/no assets/i)).toBeInTheDocument();
    });
  });

  it("shows error state on API failure", async () => {
    vi.mocked(fetchDashboard).mockRejectedValue(new Error("API 500: server error"));
    render(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getByText(/API 500/i)).toBeInTheDocument();
    });
  });
});
