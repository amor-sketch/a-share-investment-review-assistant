import { ListMagnifyingGlass, SpinnerGap } from "@phosphor-icons/react";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useId, useState } from "react";
import { useNavigate } from "react-router";

import { apiRequest } from "../../services/api";
import type { Instrument } from "../../types/market";

const exchangeLabel = { SSE: "上交所", SZSE: "深交所" } as const;

export function StockSearch({
  onSelect,
  autoFocus = false,
  placeholder = "搜索代码、名称或拼音",
}: {
  onSelect?: (instrument: Instrument) => void;
  autoFocus?: boolean;
  placeholder?: string;
}) {
  const navigate = useNavigate();
  const listboxId = useId();
  const [input, setInput] = useState("");
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(input.trim()), 180);
    return () => window.clearTimeout(timer);
  }, [input]);

  const results = useQuery({
    queryKey: ["stock-search", query],
    queryFn: () =>
      apiRequest<Instrument[]>(`/stocks/search?q=${encodeURIComponent(query)}&limit=10`),
    enabled: query.length > 0,
  });

  function choose(instrument: Instrument) {
    setInput("");
    setOpen(false);
    if (onSelect) {
      onSelect(instrument);
    } else {
      navigate(`/tools/stocks/${instrument.id}`);
    }
  }

  return (
    <div className="relative w-full">
      <label className="flex w-full items-center gap-2 rounded-lg border border-line bg-white px-3 focus-within:border-jade-600 focus-within:ring-3 focus-within:ring-jade-100">
        {results.isFetching ? (
          <SpinnerGap className="animate-spin text-ink-600" size={18} aria-hidden />
        ) : (
          <ListMagnifyingGlass size={18} className="text-ink-600" aria-hidden />
        )}
        <input
          autoFocus={autoFocus}
          className="h-10 min-w-0 flex-1 border-0 bg-transparent text-sm outline-none"
          placeholder={placeholder}
          aria-label="搜索A股股票"
          role="combobox"
          aria-expanded={open && query.length > 0}
          aria-controls={listboxId}
          aria-autocomplete="list"
          value={input}
          onChange={(event) => {
            setInput(event.target.value);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => window.setTimeout(() => setOpen(false), 120)}
          onKeyDown={(event) => {
            if (event.key === "Escape") setOpen(false);
            if (event.key === "Enter" && results.data?.length === 1) {
              event.preventDefault();
              choose(results.data[0]);
            }
          }}
        />
      </label>
      {open && query.length > 0 && (
        <div
          id={listboxId}
          role="listbox"
          className="absolute inset-x-0 top-[calc(100%+0.45rem)] z-50 overflow-hidden rounded-xl border border-line bg-white shadow-soft"
        >
          {results.isError && (
            <p className="m-0 px-4 py-4 text-sm text-red-700">搜索暂时不可用，请稍后重试。</p>
          )}
          {!results.isFetching && results.data?.length === 0 && (
            <p className="m-0 px-4 py-4 text-sm text-ink-600">没有找到匹配的沪深股票或ETF。</p>
          )}
          {results.data?.map((instrument) => (
            <button
              key={instrument.id}
              type="button"
              role="option"
              aria-selected="false"
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => choose(instrument)}
              className="flex min-h-14 w-full items-center justify-between border-b border-line px-4 text-left last:border-0 hover:bg-jade-100/50"
            >
              <span>
                <span className="block text-sm font-semibold">{instrument.name}</span>
                <span className="mt-0.5 block text-xs text-ink-600">
                  {instrument.canonical_code} · {exchangeLabel[instrument.exchange]}
                </span>
              </span>
              <span className="rounded-md bg-canvas px-2 py-1 text-xs text-ink-600">
                {instrument.security_type === "ETF" ? "ETF" : "股票"}
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
