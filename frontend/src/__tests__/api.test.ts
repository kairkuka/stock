/**
 * Unit tests for the apiFetch wrapper in src/lib/api.ts.
 *
 * Each test overrides global.fetch with a vi.fn() so no real network calls
 * are made.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import {
  fetchDashboard,
  fetchAssets,
  fetchAlerts,
  markAlertRead,
  markAllAlertsRead,
  runScenario,
  generateForecast,
  askAnalyst,
} from "@/lib/api";

const mockFetch = vi.fn();
beforeEach(() => {
  vi.stubGlobal("fetch", mockFetch);
});
afterEach(() => {
  vi.restoreAllMocks();
});

function respondWith(body: unknown, status = 200) {
  mockFetch.mockResolvedValueOnce({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
    text: async () => JSON.stringify(body),
    statusText: String(status),
  });
}

// ── fetchDashboard ──────────────────────────────────────────────────────────

describe("fetchDashboard", () => {
  it("returns parsed dashboard assets on success", async () => {
    const data = [{ symbol: "BTC", name: "Bitcoin" }];
    respondWith(data);
    const result = await fetchDashboard();
    expect(result).toEqual(data);
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining("/dashboard"),
      expect.objectContaining({ cache: "no-store" })
    );
  });

  it("throws on non-ok status", async () => {
    respondWith({ detail: "Server error" }, 500);
    await expect(fetchDashboard()).rejects.toThrow("API 500");
  });
});

// ── fetchAssets ─────────────────────────────────────────────────────────────

describe("fetchAssets", () => {
  it("returns array of assets", async () => {
    respondWith([{ symbol: "ETH", name: "Ethereum", type: "crypto" }]);
    const result = await fetchAssets();
    expect(result[0].symbol).toBe("ETH");
  });
});

// ── fetchAlerts ─────────────────────────────────────────────────────────────

describe("fetchAlerts", () => {
  it("appends query params correctly", async () => {
    respondWith([]);
    await fetchAlerts({ unread: true, severity: "high", limit: 10 });
    const calledUrl = mockFetch.mock.calls[0][0] as string;
    expect(calledUrl).toContain("unread=true");
    expect(calledUrl).toContain("severity=high");
    expect(calledUrl).toContain("limit=10");
  });

  it("works with no params", async () => {
    respondWith([]);
    await fetchAlerts();
    const calledUrl = mockFetch.mock.calls[0][0] as string;
    expect(calledUrl).toContain("/alerts");
    expect(calledUrl).not.toContain("?");
  });
});

// ── markAlertRead ────────────────────────────────────────────────────────────

describe("markAlertRead", () => {
  it("sends PATCH to the correct path", async () => {
    const alert = { id: "abc-123", is_read: true };
    respondWith(alert);
    const result = await markAlertRead("abc-123");
    expect(result).toEqual(alert);
    const [url, opts] = mockFetch.mock.calls[0] as [string, RequestInit];
    expect(url).toContain("/alerts/abc-123/read");
    expect(opts.method).toBe("PATCH");
  });
});

// ── markAllAlertsRead ────────────────────────────────────────────────────────

describe("markAllAlertsRead", () => {
  it("sends PATCH to /alerts/read-all", async () => {
    respondWith({ marked_read: 3 });
    const result = await markAllAlertsRead();
    expect(result.marked_read).toBe(3);
    const [url, opts] = mockFetch.mock.calls[0] as [string, RequestInit];
    expect(url).toContain("/alerts/read-all");
    expect(opts.method).toBe("PATCH");
  });
});

// ── runScenario ──────────────────────────────────────────────────────────────

describe("runScenario", () => {
  it("sends POST with body and returns result", async () => {
    const result = {
      asset_symbol: "BTC",
      horizon_days: 7,
      baseline: { direction: "up", probability: 0.6, confidence: 0.8 },
      scenario: { direction: "up", probability: 0.55, confidence: 0.75 },
      delta: { probability_change: -0.05, confidence_change: -0.05, direction_changed: false },
      applied_overrides: { fed_rate: 0.01 },
      impact_explanation: [],
    };
    respondWith(result);
    const out = await runScenario({
      asset_symbol: "BTC",
      horizon_days: 7,
      overrides: { fed_rate: 0.01 },
    });
    expect(out.asset_symbol).toBe("BTC");
    expect(out.delta.direction_changed).toBe(false);
  });
});

// ── generateForecast ─────────────────────────────────────────────────────────

describe("generateForecast", () => {
  it("sends POST and returns forecast with explanation", async () => {
    const result = {
      forecast: { id: "id-1", asset_symbol: "BTC", horizon_days: 7, direction: "up" },
      explanation: { id: "id-2", summary: "Bullish" },
      market_regime: null,
    };
    respondWith(result, 201);
    const out = await generateForecast({ asset_symbol: "BTC", horizon_days: 7 });
    expect(out.forecast.asset_symbol).toBe("BTC");
  });
});

// ── askAnalyst ───────────────────────────────────────────────────────────────

describe("askAnalyst", () => {
  it("sends POST with question and returns answer", async () => {
    const response = {
      question: "Will BTC go up?",
      answer: "Likely yes.",
      question_type: "forecast",
      sources: {},
      suggested_followups: [],
    };
    respondWith(response);
    const out = await askAnalyst({ question: "Will BTC go up?" });
    expect(out.answer).toBe("Likely yes.");
  });
});

// ── retry logic ──────────────────────────────────────────────────────────────

describe("retry on network error", () => {
  it("retries up to 3 times on TypeError (network failure)", async () => {
    // First two attempts fail with a network error, third succeeds
    mockFetch
      .mockRejectedValueOnce(new TypeError("Network failure"))
      .mockRejectedValueOnce(new TypeError("Network failure"))
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => [],
        text: async () => "[]",
        statusText: "OK",
      });

    const result = await fetchAssets();
    expect(result).toEqual([]);
    expect(mockFetch).toHaveBeenCalledTimes(3);
  });

  it("does NOT retry on HTTP error responses (not a TypeError)", async () => {
    respondWith({ detail: "Not Found" }, 404);
    await expect(fetchAssets()).rejects.toThrow("API 404");
    expect(mockFetch).toHaveBeenCalledTimes(1);
  });
});
