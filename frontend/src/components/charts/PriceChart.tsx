"use client";

import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
} from "recharts";
import type { PriceHistory } from "@/types";
import { format, parseISO } from "date-fns";

interface PriceChartProps {
  data: PriceHistory[];
  height?: number;
}

interface CustomTooltipProps {
  active?: boolean;
  payload?: Array<{ value: number }>;
  label?: string;
}

function CustomTooltip({ active, payload, label }: CustomTooltipProps) {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 shadow-xl text-xs">
      <p className="text-gray-400 mb-1">{label}</p>
      <p className="text-white font-semibold">${payload[0].value.toFixed(2)}</p>
    </div>
  );
}

export function PriceChart({ data, height = 280 }: PriceChartProps) {
  if (!data || data.length === 0) {
    return (
      <div
        className="flex items-center justify-center text-gray-500 text-sm"
        style={{ height }}
      >
        No price data available
      </div>
    );
  }

  // Use last 90 days
  const sliced = data.slice(-90).map((d) => ({
    ...d,
    dateLabel: (() => {
      try {
        return format(parseISO(d.date), "MMM d");
      } catch {
        return d.date;
      }
    })(),
  }));

  const prices = sliced.map((d) => d.close);
  const minPrice = Math.min(...prices);
  const maxPrice = Math.max(...prices);
  const padding = (maxPrice - minPrice) * 0.05 || 1;

  // Determine overall trend color
  const isPositive =
    sliced.length > 1
      ? sliced[sliced.length - 1].close >= sliced[0].close
      : true;

  const strokeColor = isPositive ? "#34d399" : "#f87171";

  // Show only a subset of x-axis ticks
  const tickCount = 6;
  const step = Math.max(1, Math.floor(sliced.length / tickCount));
  const xTicks = sliced
    .filter((_, i) => i % step === 0 || i === sliced.length - 1)
    .map((d) => d.dateLabel);

  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={sliced} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id="priceGradient" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={strokeColor} stopOpacity={0.15} />
            <stop offset="100%" stopColor={strokeColor} stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" vertical={false} />
        <XAxis
          dataKey="dateLabel"
          ticks={xTicks}
          tick={{ fontSize: 11, fill: "#6b7280" }}
          axisLine={false}
          tickLine={false}
          dy={6}
        />
        <YAxis
          domain={[minPrice - padding, maxPrice + padding]}
          tick={{ fontSize: 11, fill: "#6b7280" }}
          axisLine={false}
          tickLine={false}
          width={60}
          tickFormatter={(v: number) => `$${v.toFixed(0)}`}
        />
        <Tooltip content={<CustomTooltip />} cursor={{ stroke: "#4b5563", strokeWidth: 1 }} />
        <Line
          type="monotone"
          dataKey="close"
          stroke={strokeColor}
          strokeWidth={2}
          dot={false}
          activeDot={{ r: 4, fill: strokeColor, strokeWidth: 0 }}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}
