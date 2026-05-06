"use client";

import clsx from "clsx";

type BadgeVariant =
  | "default"
  | "indigo"
  | "green"
  | "red"
  | "yellow"
  | "orange"
  | "blue"
  | "purple"
  | "gray";

interface BadgeProps {
  children: React.ReactNode;
  variant?: BadgeVariant;
  size?: "sm" | "md";
  className?: string;
}

const variantClasses: Record<BadgeVariant, string> = {
  default: "bg-gray-700 text-gray-300",
  indigo: "bg-indigo-500/20 text-indigo-400 border border-indigo-500/30",
  green: "bg-emerald-500/20 text-emerald-400 border border-emerald-500/30",
  red: "bg-red-500/20 text-red-400 border border-red-500/30",
  yellow: "bg-yellow-500/20 text-yellow-400 border border-yellow-500/30",
  orange: "bg-orange-500/20 text-orange-400 border border-orange-500/30",
  blue: "bg-blue-500/20 text-blue-400 border border-blue-500/30",
  purple: "bg-purple-500/20 text-purple-400 border border-purple-500/30",
  gray: "bg-gray-700/50 text-gray-400 border border-gray-600/30",
};

export function Badge({ children, variant = "default", size = "sm", className }: BadgeProps) {
  return (
    <span
      className={clsx(
        "inline-flex items-center font-medium rounded-full",
        size === "sm" ? "px-2 py-0.5 text-xs" : "px-3 py-1 text-sm",
        variantClasses[variant],
        className
      )}
    >
      {children}
    </span>
  );
}

export function severityVariant(severity: string): BadgeVariant {
  switch (severity?.toLowerCase()) {
    case "critical": return "red";
    case "high": return "orange";
    case "medium": return "yellow";
    case "low": return "blue";
    default: return "gray";
  }
}

export function riskVariant(risk: string): BadgeVariant {
  switch (risk?.toLowerCase()) {
    case "high": return "red";
    case "medium": return "yellow";
    case "low": return "green";
    default: return "gray";
  }
}

export function directionVariant(direction: string): BadgeVariant {
  switch (direction?.toLowerCase()) {
    case "bullish":
    case "up":
    case "positive": return "green";
    case "bearish":
    case "down":
    case "negative": return "red";
    default: return "gray";
  }
}
