import type { CardDensity, CardSortOption } from '../types';

export interface ActiveFilterChip {
  id: string;
  label: string;
}

interface ResultsToolbarProps {
  totalCount: number;
  resultCount: number;
  feedbackText: string;
  sortOption: CardSortOption;
  density: CardDensity;
  activeFilters: ActiveFilterChip[];
  onSortChange: (value: CardSortOption) => void;
  onDensityChange: (value: CardDensity) => void;
  onRemoveFilter: (id: string) => void;
  onClearAll: () => void;
}

const SORT_OPTIONS: { value: CardSortOption; label: string }[] = [
  { value: 'cardCode', label: '编号' },
  { value: 'cost', label: '成本' },
  { value: 'strength', label: '武力' },
  { value: 'intelligence', label: '知力' },
];

export function ResultsToolbar({
  totalCount,
  resultCount,
  feedbackText,
  sortOption,
  density,
  activeFilters,
  onSortChange,
  onDensityChange,
  onRemoveFilter,
  onClearAll,
}: ResultsToolbarProps) {
  return (
    <section className="rounded-[24px] border border-stone-200/70 bg-white/82 px-4 py-4 shadow-[0_10px_24px_rgba(15,23,42,0.05)] sm:px-5">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-3">
            <span className="inline-flex items-center rounded-full border border-sky-200 bg-sky-50 px-3 py-1 text-xs font-semibold tracking-[0.08em] text-sky-700">
              结果区
            </span>
            <div className="inline-flex items-baseline gap-2">
              <span className="text-2xl font-semibold tracking-tight text-slate-900">
                {resultCount}
              </span>
              <span className="text-sm font-medium text-slate-400">/ {totalCount} 张</span>
            </div>
          </div>
          <p className="mt-2 text-sm leading-6 text-slate-600">{feedbackText}</p>
        </div>

        <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center sm:justify-end">
          <label className="flex items-center gap-2 rounded-full border border-stone-200 bg-stone-50/80 px-3 py-2 text-sm text-slate-600">
            <span className="font-medium text-slate-500">排序</span>
            <select
              value={sortOption}
              onChange={(event) => onSortChange(event.target.value as CardSortOption)}
              className="rounded-full bg-transparent pr-6 text-sm font-semibold text-slate-800 outline-none"
            >
              {SORT_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>

          <div
            className="inline-flex rounded-full border border-stone-200 bg-stone-50/80 p-1"
            role="tablist"
            aria-label="切换结果密度"
          >
            <DensityButton
              active={density === 'standard'}
              label="标准"
              onClick={() => onDensityChange('standard')}
            />
            <DensityButton
              active={density === 'compact'}
              label="紧凑"
              onClick={() => onDensityChange('compact')}
            />
          </div>

          <button
            type="button"
            onClick={onClearAll}
            disabled={activeFilters.length === 0}
            className="rounded-full border border-stone-200 bg-white px-4 py-2 text-sm font-semibold text-slate-600 transition hover:border-orange-300 hover:text-orange-700 focus:outline-none focus:ring-2 focus:ring-orange-200 disabled:cursor-not-allowed disabled:opacity-45"
          >
            清空全部
          </button>
        </div>
      </div>

      <div className="mt-4 border-t border-stone-200/80 pt-4">
        {activeFilters.length > 0 ? (
          <div className="flex flex-wrap gap-2">
            {activeFilters.map((filter) => (
              <button
                key={filter.id}
                type="button"
                onClick={() => onRemoveFilter(filter.id)}
                className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5 text-sm font-medium text-slate-600 transition hover:border-sky-300 hover:bg-sky-50 hover:text-sky-700 focus:outline-none focus:ring-2 focus:ring-sky-200"
              >
                <span>{filter.label}</span>
                <span className="text-base leading-none text-slate-400">×</span>
              </button>
            ))}
          </div>
        ) : (
          <p className="text-sm text-slate-500">
            当前未启用额外筛选，页面按完整目录展示结果。
          </p>
        )}
      </div>
    </section>
  );
}

interface DensityButtonProps {
  active: boolean;
  label: string;
  onClick: () => void;
}

function DensityButton({ active, label, onClick }: DensityButtonProps) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={active}
      onClick={onClick}
      className={`rounded-full px-3 py-1.5 text-sm font-semibold transition focus:outline-none focus:ring-2 focus:ring-sky-200 ${
        active
          ? 'bg-white text-slate-900 shadow-[0_4px_10px_rgba(15,23,42,0.08)]'
          : 'text-slate-500 hover:text-slate-800'
      }`}
    >
      {label}
    </button>
  );
}
