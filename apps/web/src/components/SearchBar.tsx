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
    <header className="fixed inset-x-0 top-0 z-40 border-b border-slate-200/80 bg-[#fbf7f0]/95 backdrop-blur">
      <div className="mx-auto flex h-36 max-w-[1800px] flex-col justify-center gap-4 px-4 sm:px-6 lg:px-8">
        <div className="flex items-start justify-between gap-3">
          <div className="space-y-1">
            <p className="text-xs font-semibold uppercase tracking-[0.28em] text-sky-700">Card Search Tool</p>
            <div className="flex items-end gap-3">
              <h1 className="font-['Noto_Serif_SC','STZhongsong','KaiTi',serif] text-2xl font-bold text-slate-900 sm:text-3xl">
                英杰卡查
              </h1>
              <span className="rounded-full border border-orange-200 bg-orange-50 px-3 py-1 text-xs font-semibold text-orange-600">
                真实卡牌目录
              </span>
            </div>
          </div>

          <button
            type="button"
            onClick={onOpenFilters}
            className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white/85 px-4 py-2 text-sm font-medium text-slate-700 shadow-sm transition hover:border-sky-300 hover:text-sky-700 lg:hidden"
          >
            <span className="text-base leading-none">≡</span>
            筛选
          </button>
        </div>

        <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
          <label className="group flex flex-1 items-center gap-3 rounded-[26px] border border-slate-200 bg-white px-4 py-3 shadow-[0_14px_40px_rgba(15,23,42,0.08)] transition focus-within:border-sky-400 focus-within:shadow-[0_18px_48px_rgba(59,130,246,0.14)]">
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
              className="min-w-0 flex-1 bg-transparent text-base text-slate-800 outline-none placeholder:text-slate-400 sm:text-lg"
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

          <div className="flex flex-wrap items-center gap-2">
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
        </div>

        <div className="flex items-center justify-between text-sm text-slate-500">
          <p>支持按卡号、武将名、势力、兵种、特技、计略与所感文案做普通检索。</p>
          <p className="font-medium text-slate-700">{statusText}</p>
        </div>
      </div>
    </header>
  );
}
