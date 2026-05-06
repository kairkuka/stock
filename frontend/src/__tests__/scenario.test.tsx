/**
 * Scenario simulator: form submission, result display.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import React from "react";

vi.mock("next/navigation", () => ({
  useRouter: vi.fn(() => ({ push: vi.fn() })),
  usePathname: vi.fn(() => "/scenario"),
}));
vi.mock("next/link", () => ({
  default: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),
}));
vi.mock("@/lib/api", () => ({
  fetchAssets: vi.fn(),
  runScenario: vi.fn(),
}));

import { fetchAssets, runScenario } from "@/lib/api";
import ScenarioPage from "@/app/scenario/page";

const MOCK_ASSETS = [
  { id: "a1", symbol: "BTC", name: "Bitcoin", type: "crypto" },
  { id: "a2", symbol: "GOLD", name: "Gold", type: "commodity" },
];

const MOCK_SCENARIO_RESULT = {
  asset_symbol: "BTC",
  horizon_days: 30,
  baseline: { direction: "up", probability: 0.65, confidence: 0.80, expected_min_price: 48000, expected_max_price: 54000 },
  scenario: { direction: "up", probability: 0.60, confidence: 0.74, expected_min_price: 47000, expected_max_price: 53000 },
  delta: { probability_change: -0.05, confidence_change: -0.06, direction_changed: false },
  applied_overrides: { fed_rate: 0.01 },
  impact_explanation: ["Higher Fed rate reduces BTC upside probability slightly."],
};

describe("Scenario page", () => {
  beforeEach(() => {
    vi.mocked(fetchAssets).mockResolvedValue(MOCK_ASSETS as any);
    vi.mocked(runScenario).mockResolvedValue(MOCK_SCENARIO_RESULT as any);
  });

  it("renders the Scenario Simulator heading", async () => {
    render(<ScenarioPage />);
    // The heading is static and always present
    await waitFor(() => {
      expect(screen.getByText(/scenario simulator/i)).toBeInTheDocument();
    });
  });

  it("renders the run simulation button", async () => {
    render(<ScenarioPage />);
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /run simulation/i })).toBeInTheDocument();
    });
  });

  it("shows asset options after API loads", async () => {
    render(<ScenarioPage />);
    await waitFor(() => {
      expect(screen.getByRole("option", { name: /bitcoin/i })).toBeInTheDocument();
    }, { timeout: 2000 });
  });

  it("submits the form and calls runScenario", async () => {
    const user = userEvent.setup();
    render(<ScenarioPage />);

    // Wait for assets to load and button to become enabled
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /run simulation/i })).not.toBeDisabled(),
      { timeout: 2000 }
    );

    await user.click(screen.getByRole("button", { name: /run simulation/i }));

    await waitFor(() => {
      expect(runScenario).toHaveBeenCalledOnce();
    }, { timeout: 2000 });
  });

  it("shows baseline vs scenario after simulation completes", async () => {
    const user = userEvent.setup();
    render(<ScenarioPage />);

    await waitFor(() =>
      expect(screen.getByRole("button", { name: /run simulation/i })).not.toBeDisabled(),
      { timeout: 2000 }
    );

    await user.click(screen.getByRole("button", { name: /run simulation/i }));

    await waitFor(() => {
      expect(screen.getByText(/baseline/i)).toBeInTheDocument();
    }, { timeout: 2000 });
  });

  it("shows error when API call fails", async () => {
    vi.mocked(runScenario).mockRejectedValue(new Error("API 422: invalid overrides"));
    const user = userEvent.setup();
    render(<ScenarioPage />);

    await waitFor(() =>
      expect(screen.getByRole("button", { name: /run simulation/i })).not.toBeDisabled(),
      { timeout: 2000 }
    );

    await user.click(screen.getByRole("button", { name: /run simulation/i }));

    await waitFor(() => {
      expect(screen.getByText(/API 422/i)).toBeInTheDocument();
    }, { timeout: 2000 });
  });
});
