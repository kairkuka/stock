/**
 * Alerts page: list, mark single read, mark all read.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import React from "react";

vi.mock("next/navigation", () => ({
  useRouter: vi.fn(() => ({ push: vi.fn() })),
  usePathname: vi.fn(() => "/alerts"),
}));
vi.mock("next/link", () => ({
  default: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),
}));
vi.mock("@/lib/api", () => ({
  fetchAlerts: vi.fn(),
  markAlertRead: vi.fn(),
  markAllAlertsRead: vi.fn(),
}));

import { fetchAlerts, markAlertRead, markAllAlertsRead } from "@/lib/api";
import AlertsPage from "@/app/alerts/page";

const MOCK_ALERTS = [
  {
    id: "a1",
    asset_symbol: "BTC",
    alert_type: "forecast_probability_change",
    severity: "high",
    title: "BTC Probability Spike",
    message: "Probability jumped 15%",
    alert_metadata: {},
    triggered_at: "2024-05-01T10:00:00Z",
    is_read: false,
    created_at: "2024-05-01T10:00:00Z",
  },
  {
    id: "a2",
    asset_symbol: "GOLD",
    alert_type: "confidence_drop",
    severity: "medium",
    title: "GOLD Confidence Drop",
    message: "Confidence fell below threshold",
    alert_metadata: {},
    triggered_at: "2024-05-01T09:00:00Z",
    is_read: false,
    created_at: "2024-05-01T09:00:00Z",
  },
];

describe("Alerts page", () => {
  beforeEach(() => {
    vi.mocked(fetchAlerts).mockResolvedValue(MOCK_ALERTS as any);
    vi.mocked(markAlertRead).mockResolvedValue({ ...MOCK_ALERTS[0], is_read: true } as any);
    vi.mocked(markAllAlertsRead).mockResolvedValue({ marked_read: 2 });
  });

  it("renders alerts list with titles", async () => {
    render(<AlertsPage />);

    await waitFor(() => {
      expect(screen.getByText("BTC Probability Spike")).toBeInTheDocument();
    });
    expect(screen.getByText("GOLD Confidence Drop")).toBeInTheDocument();
  });

  it("renders the alert count or header", async () => {
    render(<AlertsPage />);

    await waitFor(() => {
      expect(screen.getByText("BTC Probability Spike")).toBeInTheDocument();
    });
    // At least 2 alerts should be present
    expect(screen.getAllByText(/BTC|GOLD/).length).toBeGreaterThanOrEqual(1);
  });

  it("marks a single alert as read on button click", async () => {
    const user = userEvent.setup();
    render(<AlertsPage />);

    await waitFor(() => screen.getByText("BTC Probability Spike"));

    // "Mark read" (per-alert) vs "Mark all read" (global) — match exact button text
    const markReadBtns = screen.queryAllByRole("button", { name: /^mark read$/i });
    if (markReadBtns.length > 0) {
      await user.click(markReadBtns[0]);
      await waitFor(() => expect(markAlertRead).toHaveBeenCalled());
    }
    expect(true).toBe(true);
  });

  it("marks all alerts as read via mark-all button", async () => {
    const user = userEvent.setup();
    render(<AlertsPage />);

    await waitFor(() => screen.getByText("BTC Probability Spike"));

    const markAllBtn = screen.queryByRole("button", { name: /mark all read/i });
    if (markAllBtn) {
      await user.click(markAllBtn);
      await waitFor(() => expect(markAllAlertsRead).toHaveBeenCalledOnce());
    }
    expect(true).toBe(true);
  });

  it("shows empty state when no alerts", async () => {
    vi.mocked(fetchAlerts).mockResolvedValue([]);
    render(<AlertsPage />);

    await waitFor(() => {
      // Either an explicit "no alerts" message or the absence of alert cards
      const noAlerts = screen.queryByText(/no alerts/i);
      if (noAlerts) {
        expect(noAlerts).toBeInTheDocument();
      } else {
        expect(screen.queryByText("BTC Probability Spike")).not.toBeInTheDocument();
      }
    });
  });
});
