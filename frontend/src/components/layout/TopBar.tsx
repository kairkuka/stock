"use client";

import { usePathname } from "next/navigation";
import { useState } from "react";

const PAGE_TITLES: Record<string, string> = {
  "/dashboard": "Панель",
  "/assets": "Активы",
  "/actions": "Действия",
  "/scenario": "Симулятор сценариев",
  "/alerts": "Уведомления",
  "/portfolio": "Портфель",
  "/analyst": "AI-Аналитик",
  "/quality": "Качество прогнозов",
  "/journal": "Журнал решений",
  "/reviews": "Обзоры",
  "/macro": "Макро панель",
  "/crypto": "Крипто макро-терминал",
};

const REGIONS = [
  { key: "us", label: "США" },
  { key: "eu", label: "Европа" },
  { key: "asia", label: "Азиатско-Тихоокеанский регион" },
  { key: "global", label: "Глобальный" },
];

const IS_DEMO = process.env.NEXT_PUBLIC_DEMO_MODE === "true";

export function TopBar() {
  const pathname = usePathname();
  const [region, setRegion] = useState("us");

  const title =
    Object.entries(PAGE_TITLES).find(([path]) =>
      path === "/dashboard"
        ? pathname === "/" || pathname === "/dashboard"
        : pathname.startsWith(path)
    )?.[1] ?? "Маркет-аналитика";

  return (
    <header className="fixed top-0 left-16 lg:left-56 right-0 h-14 bg-gray-900/90 backdrop-blur-sm border-b border-gray-800 flex items-center justify-between px-6 z-30">
      <div className="flex items-center gap-2.5">
        <h1 className="text-sm font-semibold text-white">{title}</h1>
        {IS_DEMO && (
          <span className="inline-flex items-center text-xs font-semibold text-indigo-300 bg-indigo-500/15 border border-indigo-500/30 px-2 py-0.5 rounded-full tracking-wide">
            DEMO
          </span>
        )}
      </div>

      <div className="flex items-center gap-3">
        {/* Region selector */}
        <div className="flex items-center gap-1.5">
          <svg
            className="w-3.5 h-3.5 text-gray-500"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={2}
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M12 21a9.004 9.004 0 008.716-6.747M12 21a9.004 9.004 0 01-8.716-6.747M12 21c2.485 0 4.5-4.03 4.5-9S14.485 3 12 3m0 18c-2.485 0-4.5-4.03-4.5-9S9.515 3 12 3m0 0a8.997 8.997 0 017.843 4.582M12 3a8.997 8.997 0 00-7.843 4.582m15.686 0A11.953 11.953 0 0112 10.5c-2.998 0-5.74-1.1-7.843-2.918m15.686 0A8.959 8.959 0 0121 12c0 .778-.099 1.533-.284 2.253m0 0A17.919 17.919 0 0112 16.5c-3.162 0-6.133-.815-8.716-2.247m0 0A9.015 9.015 0 013 12c0-1.605.42-3.113 1.157-4.418"
            />
          </svg>
          <select
            value={region}
            onChange={(e) => setRegion(e.target.value)}
            className="bg-gray-800 border border-gray-700 text-gray-300 text-xs rounded-md px-2 py-1.5 focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 cursor-pointer"
          >
            {REGIONS.map((r) => (
              <option key={r.key} value={r.key}>
                {r.label}
              </option>
            ))}
          </select>
        </div>

        {/* Live indicator */}
        <div className="flex items-center gap-1.5 text-xs text-gray-500">
          <div className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
          <span className="hidden sm:block">Онлайн</span>
        </div>
      </div>
    </header>
  );
}
