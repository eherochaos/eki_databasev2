import type { CostTier, Faction, FilterState, StatRange, UnitType } from '../types';

interface FilterSidebarProps {
  factions: Faction[];
  unitTypes: UnitType[];
  costOptions: { value: CostTier; label: string; helper: string }[];
  costRange: StatRange;
  strengthBounds: StatRange;
  intelligenceBounds: StatRange;
  filters: FilterState;
  onToggleFaction: (faction: Faction) => void;
  onToggleUnitType: (unitType: UnitType) => void;
  onCostChange: (cost: CostTier) => void;
  onStrengthRangeChange: (range: StatRange) => void;
  onIntelligenceRangeChange: (range: StatRange) => void;
  onReset: () => void;
}

export function FilterSidebar({
  factions,
  unitTypes,
  costOptions,
  costRange,
  strengthBounds,
  intelligenceBounds,
  filters,
  onToggleFaction,
  onToggleUnitType,
  onCostChange,
  onStrengthRangeChange,
  onIntelligenceRangeChange,
  onReset,
}: FilterSidebarProps) {
  return (
    <aside className="flex h-full flex-col overflow-hidden rounded-[28px] border border-slate-200/80 bg-[#fffdfa] shadow-[0_16px_48px_rgba(15,23,42,0.08)]">
      <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.28em] text-sky-700">Filter Panel</p>
          <h2 className="mt-1 font-['Noto_Serif_SC','STZhongsong','KaiTi',serif] text-xl font-bold text-slate-900">
            条件筛选
          </h2>
        </div>

        <button
          type="button"
          onClick={onReset}
          className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-500 transition hover:border-orange-300 hover:text-orange-600"
        >
          重置
        </button>
      </div>

      <div className="flex-1 space-y-6 overflow-y-auto px-5 py-5">
        <section className="space-y-3">
          <header className="space-y-1">
            <h3 className="text-sm font-semibold text-slate-800">阵营</h3>
            <p className="text-xs text-slate-500">按真实势力缩小目录范围。</p>
          </header>
          <div className="grid grid-cols-3 gap-2">
            {factions.map((faction) => {
              const selected = filters.selectedFactions.includes(faction);
              return (
                <button
                  key={faction}
                  type="button"
                  onClick={() => onToggleFaction(faction)}
                  className={`rounded-2xl px-3 py-3 text-sm font-semibold transition ${
                    selected
                      ? 'border border-transparent bg-sky-700 text-white shadow-[0_14px_30px_rgba(3,105,161,0.28)]'
                      : 'border border-slate-200 bg-white text-slate-700 hover:border-sky-200 hover:text-sky-700'
                  }`}
                >
                  {faction}
                </button>
              );
            })}
          </div>
        </section>

        <section className="space-y-3">
          <header className="space-y-1">
            <h3 className="text-sm font-semibold text-slate-800">兵种</h3>
            <p className="text-xs text-slate-500">使用真实兵种标签快速筛选。</p>
          </header>
          <div className="space-y-2">
            {unitTypes.map((unitType) => {
              const selected = filters.selectedUnitTypes.includes(unitType);
              return (
                <label
                  key={unitType}
                  className={`flex cursor-pointer items-center justify-between rounded-2xl border px-3 py-2.5 transition ${
                    selected
                      ? 'border-emerald-300 bg-emerald-50 text-emerald-700'
                      : 'border-slate-200 bg-white text-slate-700 hover:border-emerald-200'
                  }`}
                >
                  <div>
                    <p className="text-sm font-medium">{unitType}</p>
                    <p className="text-xs text-slate-400">{helperForUnitType(unitType)}</p>
                  </div>
                  <input
                    checked={selected}
                    onChange={() => onToggleUnitType(unitType)}
                    type="checkbox"
                    className="h-4 w-4 rounded border-slate-300 text-emerald-500 focus:ring-emerald-200"
                  />
                </label>
              );
            })}
          </div>
        </section>

        <section className="space-y-3">
          <header className="space-y-1">
            <h3 className="text-sm font-semibold text-slate-800">成本</h3>
            <p className="text-xs text-slate-500">
              用轻量 / 中坚 / 核心快速切战术曲线。当前范围 {costRange[0].toFixed(1)} - {costRange[1].toFixed(1)}
            </p>
          </header>
          <div className="grid grid-cols-2 gap-2">
            {costOptions.map((option) => {
              const selected = filters.selectedCost === option.value;
              return (
                <button
                  key={option.value}
                  type="button"
                  onClick={() => onCostChange(option.value)}
                  className={`rounded-2xl border px-3 py-3 text-left transition ${
                    selected
                      ? 'border-orange-300 bg-orange-50 text-orange-700'
                      : 'border-slate-200 bg-white text-slate-700 hover:border-orange-200'
                  }`}
                >
                  <p className="text-sm font-semibold">{option.label}</p>
                  <p className="mt-1 text-xs text-slate-400">{option.helper}</p>
                </button>
              );
            })}
          </div>
        </section>

        <StatRangeBlock
          title="武力"
          hint="优先找正面压制与前排输出。"
          bounds={strengthBounds}
          range={filters.strengthRange}
          onChange={onStrengthRangeChange}
          accentClassName="text-orange-600"
        />

        <StatRangeBlock
          title="知力"
          hint="优先找谋略控制与后排策应。"
          bounds={intelligenceBounds}
          range={filters.intelligenceRange}
          onChange={onIntelligenceRangeChange}
          accentClassName="text-emerald-600"
        />
      </div>
    </aside>
  );
}

interface StatRangeBlockProps {
  title: string;
  hint: string;
  bounds: StatRange;
  range: StatRange;
  accentClassName: string;
  onChange: (range: StatRange) => void;
}

function StatRangeBlock({ title, hint, bounds, range, accentClassName, onChange }: StatRangeBlockProps) {
  return (
    <section className="space-y-3">
      <header className="space-y-1">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-800">{title}</h3>
          <span className={`text-sm font-semibold ${accentClassName}`}>
            {range[0]} - {range[1]}
          </span>
        </div>
        <p className="text-xs text-slate-500">{hint}</p>
      </header>

      <div className="space-y-3 rounded-2xl border border-slate-200 bg-white px-3 py-3">
        <div>
          <div className="mb-1 flex items-center justify-between text-xs text-slate-400">
            <span>最小值</span>
            <span>{range[0]}</span>
          </div>
          <input
            type="range"
            min={bounds[0]}
            max={bounds[1]}
            value={range[0]}
            onChange={(event) => onChange([Number(event.target.value), range[1]])}
            className="w-full accent-sky-600"
          />
        </div>

        <div>
          <div className="mb-1 flex items-center justify-between text-xs text-slate-400">
            <span>最大值</span>
            <span>{range[1]}</span>
          </div>
          <input
            type="range"
            min={bounds[0]}
            max={bounds[1]}
            value={range[1]}
            onChange={(event) => onChange([range[0], Number(event.target.value)])}
            className="w-full accent-orange-500"
          />
        </div>
      </div>
    </section>
  );
}

function helperForUnitType(unitType: UnitType): string {
  switch (unitType) {
    case '騎兵':
      return '机动切入';
    case '槍兵':
      return '正面顶线';
    case '弓兵':
      return '远程压制';
    case '剣豪':
      return '近战爆发';
    case '鉄砲隊':
      return '贯通火力';
    default:
      return '目录原始兵种';
  }
}
