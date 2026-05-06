/**
 * Analyst page: question input, sends request, renders answer.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import React from "react";

vi.mock("next/navigation", () => ({
  useRouter: vi.fn(() => ({ push: vi.fn() })),
  usePathname: vi.fn(() => "/analyst"),
}));
vi.mock("next/link", () => ({
  default: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),
}));
vi.mock("@/lib/api", () => ({
  fetchAssets: vi.fn(),
  fetchPortfolios: vi.fn(),
  askAnalyst: vi.fn(),
}));

import { fetchAssets, fetchPortfolios, askAnalyst } from "@/lib/api";
import AnalystPage from "@/app/analyst/page";

const MOCK_RESPONSE = {
  question: "What is the outlook for BTC?",
  answer: "BTC is showing strong bullish momentum driven by institutional demand.",
  question_type: "forecast_analysis",
  sources: {
    forecast: null,
    explanation: null,
    market_regime: null,
    factor_relations: null,
    portfolio_analysis: null,
  },
  suggested_followups: ["What factors support this outlook?", "What are the risks?"],
};

describe("Analyst page", () => {
  beforeEach(() => {
    vi.mocked(fetchAssets).mockResolvedValue([]);
    vi.mocked(fetchPortfolios).mockResolvedValue([]);
    vi.mocked(askAnalyst).mockResolvedValue(MOCK_RESPONSE as any);
  });

  it("renders the question input", () => {
    render(<AnalystPage />);
    expect(
      screen.getByPlaceholderText(/ask a question/i)
    ).toBeInTheDocument();
  });

  it("submits a question and renders the answer", async () => {
    const user = userEvent.setup();
    render(<AnalystPage />);

    const textarea = screen.getByPlaceholderText(/ask a question/i);
    await user.type(textarea, "What is the outlook for BTC?");
    await user.keyboard("{Enter}");

    await waitFor(() => {
      expect(askAnalyst).toHaveBeenCalledOnce();
      expect(askAnalyst).toHaveBeenCalledWith(
        expect.objectContaining({ question: "What is the outlook for BTC?" })
      );
    });

    await waitFor(() => {
      expect(screen.getByText(/strong bullish momentum/i)).toBeInTheDocument();
    });
  });

  it("renders the user message bubble", async () => {
    const user = userEvent.setup();
    render(<AnalystPage />);

    const textarea = screen.getByPlaceholderText(/ask a question/i);
    await user.type(textarea, "Tell me about gold prices");
    await user.keyboard("{Enter}");

    await waitFor(() => {
      expect(screen.getByText("Tell me about gold prices")).toBeInTheDocument();
    });
  });

  it("clears input after submission", async () => {
    const user = userEvent.setup();
    render(<AnalystPage />);

    const textarea = screen.getByPlaceholderText(/ask a question/i) as HTMLTextAreaElement;
    await user.type(textarea, "Test question");
    await user.keyboard("{Enter}");

    await waitFor(() => {
      expect(textarea.value).toBe("");
    });
  });

  it("shows suggested follow-ups after answer", async () => {
    const user = userEvent.setup();
    render(<AnalystPage />);

    await user.type(screen.getByPlaceholderText(/ask a question/i), "BTC outlook?");
    await user.keyboard("{Enter}");

    await waitFor(() => {
      expect(screen.getByText("What factors support this outlook?")).toBeInTheDocument();
    });
  });

  it("shows error message on API failure", async () => {
    vi.mocked(askAnalyst).mockRejectedValue(new Error("API 429: rate limit exceeded"));
    const user = userEvent.setup();
    render(<AnalystPage />);

    await user.type(screen.getByPlaceholderText(/ask a question/i), "Any question");
    await user.keyboard("{Enter}");

    await waitFor(() => {
      expect(screen.getByText(/API 429/i)).toBeInTheDocument();
    });
  });
});
