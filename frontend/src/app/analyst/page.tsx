"use client";

import { useEffect, useRef, useState } from "react";
import { fetchAssets, fetchPortfolios, askAnalyst } from "@/lib/api";
import { useDebounce } from "@/lib/hooks";
import type { Asset, Portfolio, AnalystResponse } from "@/types";
import { Card, CardHeader, CardBody } from "@/components/ui/Card";
import { Spinner } from "@/components/ui/Spinner";
import { ErrorBanner } from "@/components/ui/EmptyState";
import clsx from "clsx";

// ── Markdown-like renderer ────────────────────────────────────────────────────
function renderAnswer(text: string): React.ReactNode[] {
  const lines = text.split("\n");
  const elements: React.ReactNode[] = [];

  lines.forEach((line, i) => {
    const trimmed = line.trim();
    if (!trimmed) {
      elements.push(<br key={i} />);
      return;
    }

    // Bullet points
    if (trimmed.startsWith("• ") || trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
      const content = trimmed.slice(2);
      elements.push(
        <li key={i} className="ml-4 list-none flex gap-2 text-sm text-gray-300 leading-relaxed">
          <span className="text-indigo-400 shrink-0 mt-1">&#8226;</span>
          <span dangerouslySetInnerHTML={{ __html: boldify(content) }} />
        </li>
      );
      return;
    }

    // Numbered list
    if (/^\d+\.\s/.test(trimmed)) {
      const match = trimmed.match(/^(\d+)\.\s(.*)$/);
      if (match) {
        elements.push(
          <li key={i} className="ml-4 list-none flex gap-2 text-sm text-gray-300 leading-relaxed">
            <span className="text-indigo-400 shrink-0 font-medium">{match[1]}.</span>
            <span dangerouslySetInnerHTML={{ __html: boldify(match[2]) }} />
          </li>
        );
        return;
      }
    }

    // Heading-like lines (all caps short lines or starting with #)
    if (trimmed.startsWith("#")) {
      const content = trimmed.replace(/^#+\s*/, "");
      elements.push(
        <h4 key={i} className="text-sm font-semibold text-white mt-2 mb-1">
          {content}
        </h4>
      );
      return;
    }

    // Regular paragraph
    elements.push(
      <p
        key={i}
        className="text-sm text-gray-300 leading-relaxed"
        dangerouslySetInnerHTML={{ __html: boldify(trimmed) }}
      />
    );
  });

  return elements;
}

function boldify(text: string): string {
  return text.replace(/\*\*(.*?)\*\*/g, '<strong class="text-white font-semibold">$1</strong>');
}

// ── Sources accordion ─────────────────────────────────────────────────────────
function SourcesAccordion({ sources }: { sources: AnalystResponse["sources"] }) {
  const [open, setOpen] = useState(false);

  const sourceSummaries = [
    { key: "forecast", label: "Прогноз", value: sources.forecast },
    { key: "explanation", label: "Объяснение", value: sources.explanation },
    { key: "market_regime", label: "Режим рынка", value: sources.market_regime },
    { key: "factor_relations", label: "Факторные связи", value: sources.factor_relations },
    { key: "portfolio_analysis", label: "Анализ портфеля", value: sources.portfolio_analysis },
  ].filter((s) => s.value !== null && s.value !== undefined);

  if (sourceSummaries.length === 0) return null;

  return (
    <div className="border border-gray-800 rounded-lg overflow-hidden">
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-center justify-between px-4 py-2.5 text-xs font-medium text-gray-500 hover:text-gray-300 hover:bg-gray-800/40 transition-colors"
      >
        <span>Источники ({sourceSummaries.length})</span>
        <svg
          className={clsx("w-4 h-4 transition-transform", open && "rotate-180")}
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
          strokeWidth={2}
        >
          <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 8.25l-7.5 7.5-7.5-7.5" />
        </svg>
      </button>
      {open && (
        <div className="px-4 py-3 space-y-2 border-t border-gray-800 bg-gray-800/20">
          {sourceSummaries.map((s) => (
            <div key={s.key} className="flex items-start gap-2">
              <span className="text-xs text-indigo-400 font-medium min-w-[120px] shrink-0">
                {s.label}
              </span>
              <span className="text-xs text-gray-500 truncate">
                {typeof s.value === "string"
                  ? s.value
                  : Array.isArray(s.value)
                  ? `${(s.value as unknown[]).length} элем.`
                  : "Доступно"}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ── Message bubbles ───────────────────────────────────────────────────────────
interface Message {
  id: string;
  role: "user" | "assistant";
  question?: string;
  response?: AnalystResponse;
  error?: string;
}

function UserMessage({ text }: { text: string }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[80%] bg-indigo-600/20 border border-indigo-500/30 rounded-2xl rounded-tr-sm px-4 py-3">
        <p className="text-sm text-gray-200">{text}</p>
      </div>
    </div>
  );
}

function AssistantMessage({ response }: { response: AnalystResponse }) {
  return (
    <div className="flex justify-start">
      <div className="max-w-[90%] space-y-3">
        <div className="bg-gray-900 border border-gray-800 rounded-2xl rounded-tl-sm px-4 py-4">
          {/* Question type badge */}
          <div className="mb-3">
            <span className="inline-flex items-center px-2 py-0.5 rounded-md bg-indigo-500/15 text-indigo-400 text-xs font-medium">
              {response.question_type}
            </span>
          </div>

          {/* Answer */}
          <div className="space-y-1.5">
            {renderAnswer(response.answer)}
          </div>
        </div>

        {/* Sources */}
        <SourcesAccordion sources={response.sources} />

        {/* Suggested followups */}
        {response.suggested_followups && response.suggested_followups.length > 0 && (
          <div>
            <p className="text-xs text-gray-600 mb-2">Связанные вопросы:</p>
            <div className="flex flex-wrap gap-1.5">
              {response.suggested_followups.map((q, i) => (
                <button
                  key={i}
                  data-followup={q}
                  className="text-xs bg-gray-800 hover:bg-gray-700 border border-gray-700 hover:border-indigo-500/50 text-gray-400 hover:text-gray-200 px-2.5 py-1 rounded-full transition-colors"
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────────
export default function AnalystPage() {
  const [assets, setAssets] = useState<Asset[]>([]);
  const [portfolios, setPortfolios] = useState<Portfolio[]>([]);
  const [question, setQuestion] = useState("");
  const [assetSymbol, setAssetSymbol] = useState("");
  const [portfolioId, setPortfolioId] = useState("");
  const [region, setRegion] = useState("us");
  const [messages, setMessages] = useState<Message[]>([]);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const debouncedQuestion = useDebounce(question, 150);
  const chatEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    Promise.allSettled([fetchAssets(), fetchPortfolios()]).then(([assetsRes, portfoliosRes]) => {
      if (assetsRes.status === "fulfilled") setAssets(assetsRes.value);
      if (portfoliosRes.status === "fulfilled") setPortfolios(portfoliosRes.value);
    });
  }, []);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, asking]);

  // Handle followup chip clicks
  useEffect(() => {
    const handleClick = (e: MouseEvent) => {
      const target = (e.target as HTMLElement).closest("[data-followup]");
      if (target) {
        const q = (target as HTMLElement).dataset.followup ?? "";
        setQuestion(q);
        textareaRef.current?.focus();
      }
    };
    document.addEventListener("click", handleClick);
    return () => document.removeEventListener("click", handleClick);
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const q = question.trim();
    if (!q || asking) return;

    const msgId = Date.now().toString();
    setMessages((prev) => [
      ...prev,
      { id: msgId, role: "user", question: q },
    ]);
    setQuestion("");
    setAsking(true);
    setError(null);

    try {
      const res = await askAnalyst({
        question: q,
        ...(assetSymbol ? { asset_symbol: assetSymbol } : {}),
        ...(portfolioId ? { portfolio_id: portfolioId } : {}),
        region_key: region,
      });
      setMessages((prev) => [
        ...prev,
        { id: `${msgId}-res`, role: "assistant", response: res },
      ]);
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : "Не удалось получить ответ";
      setMessages((prev) => [
        ...prev,
        { id: `${msgId}-err`, role: "assistant", error: msg },
      ]);
    } finally {
      setAsking(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit(e as unknown as React.FormEvent);
    }
  };

  return (
    <div className="flex flex-col h-[calc(100vh-3.5rem-3rem)] max-w-3xl mx-auto">
      {/* Header */}
      <div className="mb-4 shrink-0">
        <h2 className="text-xl font-bold text-white">AI-Аналитик</h2>
        <p className="text-sm text-gray-400 mt-0.5">
          Задавайте вопросы о рынках, активах, портфелях и прогнозах.
        </p>
      </div>

      {/* Context selectors */}
      <Card className="mb-4 shrink-0">
        <CardBody className="py-3">
          <div className="flex items-center gap-3 flex-wrap">
            <div className="flex items-center gap-2">
              <span className="text-xs text-gray-500">Актив:</span>
              <select
                value={assetSymbol}
                onChange={(e) => setAssetSymbol(e.target.value)}
                className="bg-gray-800 border border-gray-700 text-gray-300 text-xs rounded-md px-2 py-1 focus:outline-none focus:ring-1 focus:ring-indigo-500"
              >
                <option value="">Нет</option>
                {assets.map((a) => (
                  <option key={a.symbol} value={a.symbol}>
                    {a.symbol}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex items-center gap-2">
              <span className="text-xs text-gray-500">Портфель:</span>
              <select
                value={portfolioId}
                onChange={(e) => setPortfolioId(e.target.value)}
                className="bg-gray-800 border border-gray-700 text-gray-300 text-xs rounded-md px-2 py-1 focus:outline-none focus:ring-1 focus:ring-indigo-500"
              >
                <option value="">Нет</option>
                {portfolios.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex items-center gap-2">
              <span className="text-xs text-gray-500">Регион:</span>
              <select
                value={region}
                onChange={(e) => setRegion(e.target.value)}
                className="bg-gray-800 border border-gray-700 text-gray-300 text-xs rounded-md px-2 py-1 focus:outline-none focus:ring-1 focus:ring-indigo-500"
              >
                <option value="global">Глобальный</option>
                <option value="us">США</option>
                <option value="kz">Казахстан</option>
                <option value="cn">Китай</option>
              </select>
            </div>
          </div>
        </CardBody>
      </Card>

      {/* Chat area */}
      <div className="flex-1 overflow-y-auto space-y-4 pb-4 pr-1">
        {messages.length === 0 && (
          <div className="flex flex-col items-center justify-center h-full text-center py-12">
            <div className="w-16 h-16 rounded-full bg-indigo-600/20 border border-indigo-500/30 flex items-center justify-center mb-4">
              <svg className="w-7 h-7 text-indigo-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M8.625 9.75a.375.375 0 11-.75 0 .375.375 0 01.75 0zm0 0H8.25m4.125 0a.375.375 0 11-.75 0 .375.375 0 01.75 0zm0 0H12m4.125 0a.375.375 0 11-.75 0 .375.375 0 01.75 0zm0 0h-.375m-13.5 3.01c0 1.6 1.123 2.994 2.707 3.227 1.087.16 2.185.283 3.293.369V21l4.184-4.183a1.14 1.14 0 01.778-.332 48.294 48.294 0 005.83-.498c1.585-.233 2.708-1.626 2.708-3.228V6.741c0-1.602-1.123-2.995-2.707-3.228A48.394 48.394 0 0012 3c-2.392 0-4.744.175-7.043.513C3.373 3.746 2.25 5.14 2.25 6.741v6.018z" />
              </svg>
            </div>
            <h3 className="text-base font-semibold text-gray-300 mb-2">Спросите AI-Аналитика</h3>
            <p className="text-sm text-gray-500 max-w-sm mb-6">
              Получайте аналитику по рыночным трендам, прогнозам активов, рискам портфеля и многому другому.
            </p>
            <div className="flex flex-wrap gap-2 justify-center max-w-md">
              {[
                "Какой прогноз по ценам на нефть в этом месяце?",
                "Проанализируй профиль рисков моего портфеля",
                "Какие факторы влияют на цены на золото?",
                "Сравни 30-дневные прогнозы по моим активам",
              ].map((q, i) => (
                <button
                  key={i}
                  onClick={() => {
                    setQuestion(q);
                    textareaRef.current?.focus();
                  }}
                  className="text-xs bg-gray-800 hover:bg-gray-700 border border-gray-700 text-gray-400 hover:text-gray-200 px-3 py-1.5 rounded-full transition-colors"
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg) => {
          if (msg.role === "user") {
            return <UserMessage key={msg.id} text={msg.question ?? ""} />;
          }
          if (msg.error) {
            return (
              <div key={msg.id} className="flex justify-start">
                <div className="max-w-[80%]">
                  <ErrorBanner message={msg.error} />
                </div>
              </div>
            );
          }
          if (msg.response) {
            return <AssistantMessage key={msg.id} response={msg.response} />;
          }
          return null;
        })}

        {asking && (
          <div className="flex justify-start">
            <div className="bg-gray-900 border border-gray-800 rounded-2xl rounded-tl-sm px-4 py-3 flex items-center gap-2">
              <Spinner size="sm" />
              <span className="text-xs text-gray-500">Анализирую...</span>
            </div>
          </div>
        )}

        <div ref={chatEndRef} />
      </div>

      {/* Input area */}
      <div className="shrink-0 pt-4 border-t border-gray-800">
        {error && <ErrorBanner message={error} />}
        <form onSubmit={handleSubmit} className="flex items-end gap-3">
          <div className="flex-1 relative">
            <textarea
              ref={textareaRef}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Введите ваш вопрос... (Enter — отправить, Shift+Enter — новая строка)"
              rows={2}
              className="w-full bg-gray-800 border border-gray-700 focus:border-indigo-500 text-gray-200 text-sm rounded-xl px-4 py-3 resize-none focus:outline-none focus:ring-1 focus:ring-indigo-500 placeholder-gray-600"
            />
          </div>
          <button
            type="submit"
            disabled={asking || !debouncedQuestion.trim()}
            className="shrink-0 flex items-center justify-center w-10 h-10 bg-indigo-600 hover:bg-indigo-500 disabled:bg-indigo-900 disabled:cursor-not-allowed text-white rounded-xl transition-colors"
          >
            {asking ? (
              <Spinner size="sm" />
            ) : (
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M6 12L3.269 3.126A59.768 59.768 0 0121.485 12 59.77 59.77 0 013.27 20.876L5.999 12zm0 0h7.5" />
              </svg>
            )}
          </button>
        </form>
      </div>
    </div>
  );
}
