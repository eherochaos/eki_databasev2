interface SearchBarProps {
  query: string;
  examples: string[];
  placeholder: string;
  statusText: string;
  onQueryChange: (value: string) => void;
  onExampleClick: (value: string) => void;
  onClear: () => void;
  onOpenFilters: () => void;
}

export function SearchBar({
  query,
  examples,
  placeholder,
  statusText,
  onQueryChange,
  onExampleClick,
  onClear,
  onOpenFilters,
}: SearchBarProps) {
  return (
    <header className="fixed inset-x-0 top-0 z-40 border-b border-stone-200/80 bg-[#f6f2ea]/95 backdrop-blur">
      <div className="mx-auto flex h-[92px] max-w-[1920px] items-center gap-3 px-3 sm:px-4 lg:px-5 xl:px-6">
        <div className="hidden min-w-[14rem] lg:block">
          <p className="text-[11px] font-semibold uppercase tracking-[0.28em] text-sky-700">
            Card Database
          </p>
          <div className="mt-1 flex items-center gap-2">
            <h1 className="truncate text-[1.35rem] font-semibold tracking-tight text-slate-900">
              英杰卡牌数据库
            </h1>
            <span className="rounded-full border border-orange-200 bg-orange-50 px-2.5 py-1 text-[11px] font-semibold text-orange-700">
              工具检索
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-500">面向高频筛选与快速扫卡的数据库浏览器</p>
        </div>

        <label className="group flex min-w-0 flex-1 items-center gap-3 rounded-[20px] border border-stone-200 bg-white px-4 py-3 shadow-[0_10px_22px_rgba(15,23,42,0.05)] transition focus-within:border-sky-400 focus-within:shadow-[0_12px_28px_rgba(59,130,246,0.10)]">
          <svg
            className="h-5 w-5 flex-none text-sky-700"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <circle cx="11" cy="11" r="7" />
            <path d="m20 20-3.5-3.5" />
          </svg>

          <input
            value={query}
            onChange={(event) => onQueryChange(event.target.value)}
            className="min-w-0 flex-1 bg-transparent text-[15px] text-slate-800 outline-none placeholder:text-slate-400 sm:text-base"
            placeholder={placeholder}
          />

          {query ? (
            <button
              type="button"
              onClick={onClear}
              className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-500 transition hover:bg-slate-200 hover:text-slate-700"
            >
              清空
            </button>
          ) : null}
        </label>

        <div className="hidden items-center gap-2 2xl:flex">
          {examples.map((example) => (
            <button
              key={example}
              type="button"
              onClick={() => onExampleClick(example)}
              className="rounded-full border border-sky-200 bg-sky-50 px-3 py-2 text-sm font-medium text-sky-700 transition hover:border-sky-300 hover:bg-sky-100"
            >
              {example}
            </button>
          ))}
        </div>

        <div className="hidden min-w-[10rem] text-right xl:block">
          <p className="text-xs font-medium text-slate-500">目录状态</p>
          <p className="mt-1 text-sm font-semibold text-slate-700">{statusText}</p>
        </div>

        <button
          type="button"
          onClick={onOpenFilters}
          className="inline-flex items-center gap-2 rounded-full border border-stone-200 bg-white/90 px-4 py-2 text-sm font-medium text-slate-700 shadow-sm transition hover:border-sky-300 hover:text-sky-700 lg:hidden"
        >
          <svg
            className="h-4 w-4"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <path d="M4 7h16" />
            <path d="M7 12h10" />
            <path d="M10 17h4" />
          </svg>
          筛选
        </button>
      </div>
    </header>
  );
}
