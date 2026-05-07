"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { fetchAssets } from "@/lib/api";
import type { Asset } from "@/types";
import { Badge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { CardSkeleton } from "@/components/ui/Skeleton";
import { EmptyState, ErrorBanner } from "@/components/ui/EmptyState";

function assetTypeVariant(type: string) {
  switch (type?.toLowerCase()) {
    case "stock":
    case "equity": return "indigo" as const;
    case "commodity": return "orange" as const;
    case "crypto": return "purple" as const;
    case "forex":
    case "fx": return "blue" as const;
    case "index": return "green" as const;
    default: return "gray" as const;
  }
}

export default function AssetsPage() {
  const [assets, setAssets] = useState<Asset[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");

  useEffect(() => {
    fetchAssets()
      .then(setAssets)
      .catch((e: unknown) =>
        setError(e instanceof Error ? e.message : "Не удалось загрузить активы")
      )
      .finally(() => setLoading(false));
  }, []);

  const filtered = assets.filter(
    (a) =>
      a.symbol.toLowerCase().includes(search.toLowerCase()) ||
      a.name.toLowerCase().includes(search.toLowerCase()) ||
      a.type?.toLowerCase().includes(search.toLowerCase())
  );

  if (loading) return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {Array.from({ length: 6 }).map((_, i) => <CardSkeleton key={i} />)}
    </div>
  );

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white">Все активы</h2>
          <p className="text-sm text-gray-400 mt-0.5">{assets.length} активов доступно</p>
        </div>
        <div className="relative">
          <svg
            className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={2}
          >
            <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 5.196a7.5 7.5 0 0010.607 10.607z" />
          </svg>
          <input
            type="text"
            placeholder="Поиск активов..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="bg-gray-800 border border-gray-700 rounded-lg pl-9 pr-4 py-2 text-sm text-gray-200 placeholder-gray-500 focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 w-64"
          />
        </div>
      </div>

      {error && <ErrorBanner message={error} />}

      {!error && assets.length === 0 && (
        <EmptyState
          title="Активы отсутствуют"
          description="В системе не настроено ни одного актива."
        />
      )}

      {!error && assets.length > 0 && filtered.length === 0 && (
        <EmptyState
          title="Совпадений нет"
          description={`Нет активов, соответствующих "${search}".`}
          action={
            <button
              onClick={() => setSearch("")}
              className="text-sm text-indigo-400 hover:text-indigo-300"
            >
              Очистить поиск
            </button>
          }
        />
      )}

      {filtered.length > 0 && (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-800">
                  <th className="text-left px-5 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider">
                    Символ
                  </th>
                  <th className="text-left px-5 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider">
                    Название
                  </th>
                  <th className="text-left px-5 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider">
                    Тип
                  </th>
                  <th className="text-left px-5 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider hidden md:table-cell">
                    Единица
                  </th>
                  <th className="text-left px-5 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider hidden lg:table-cell">
                    Источник
                  </th>
                  <th className="px-5 py-3"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-800/60">
                {filtered.map((asset) => (
                  <tr
                    key={asset.id}
                    className="hover:bg-gray-800/40 transition-colors group"
                  >
                    <td className="px-5 py-3.5">
                      <span className="font-bold text-white">{asset.symbol}</span>
                    </td>
                    <td className="px-5 py-3.5">
                      <span className="text-gray-300">{asset.name}</span>
                      {asset.description && (
                        <p className="text-xs text-gray-500 mt-0.5 max-w-xs truncate">
                          {asset.description}
                        </p>
                      )}
                    </td>
                    <td className="px-5 py-3.5">
                      <Badge variant={assetTypeVariant(asset.type)} size="sm">
                        {asset.type}
                      </Badge>
                    </td>
                    <td className="px-5 py-3.5 hidden md:table-cell">
                      <span className="text-gray-400 text-xs">{asset.unit || "—"}</span>
                    </td>
                    <td className="px-5 py-3.5 hidden lg:table-cell">
                      <span className="text-gray-400 text-xs">{asset.source || "—"}</span>
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <Link
                        href={`/assets/${encodeURIComponent(asset.symbol)}`}
                        className="text-indigo-400 hover:text-indigo-300 text-xs font-medium opacity-0 group-hover:opacity-100 transition-opacity"
                      >
                        Открыть &rarr;
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
