import { useState, type ReactNode } from 'react';
import type { CostTier, Faction, FilterState, StatRange, UnitType } from '../types';

interface FilterSidebarProps {
  factions: Faction[];
  unitTypes: UnitType[];
  costOptions: { value: CostTier; label: string; helper: string }[];
  costRange: StatRange;
  strengthBounds: StatRange;
  intelligenceBounds: StatRange;
  factionCounts: Record<string, number>;
  unitTypeCounts: Record<string, number>;
  costCounts: Record<CostTier, number>;
  filters: FilterState;
  hasActiveFilters: boolean;
  onToggleFaction: (faction: Faction) => void;
  onToggleUnitType: (unitType: UnitType) => void;
  onCostChange: (cost: CostTier) => void;
  onStrengthRangeChange: (range: StatRange) => void;
  onIntelligenceRangeChange: (range: StatRange) => void;
  onReset: () => void;
}

type SectionKey = 'factions' | 'unitTypes' | 'cost' | 'strength' | 'intelligence';

export function FilterSidebar({
  factions,
  unitTypes,
  costOptions,
  costRange,
  strengthBounds,
  intelligenceBounds,
  factionCounts,
  unitTypeCounts,
  costCounts,
  filters,
  hasActiveFilters,
  onToggleFaction,
  onToggleUnitType,
  onCostChange,
  onStrengthRangeChange,
  onIntelligenceRangeChange,
  onReset,
}: FilterSidebarProps) {
  const [openSections, setOpenSections] = useState<Record<SectionKey, boolean>>({
    factions: true,
    unitTypes: true,
    cost: true,
    strength: true,
    intelligence: true,
  });

  function toggleSection(key: SectionKey) {
    setOpenSections((current) => ({
      ...current,
      [key]: !current[key],
    }));
  }

  return (
    <aside className="flex h-full flex-col overflow-hidden rounded-[24px] border border-stone-200/80 bg-[#fffdfa] shadow-[0_12px_28px_rgba(15,23,42,0.06)]">
      <div className="border-b border-stone-200/80 px-4 py-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.28em] text-sky-700">
              Filters
            </p>
            <h2 className="mt-1 text-lg font-semibold tracking-tight text-slate-900">
              筛选条件
            </h2>
            <p className="mt-1 text-xs leading-5 text-slate-500">
              优先收窄范围，再去主卡区快速扫目标卡。
            </p>
          </div>

          <button
            type="button"
            onClick={onReset}
            disabled={!hasActiveFilters}
            className="rounded-full border border-stone-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-500 transition hover:border-orange-300 hover:text-orange-600 focus:outline-none focus:ring-2 focus:ring-orange-200 disabled:cursor-not-allowed disabled:opacity-45"
          >
            重置筛选
          </button>
        </div>
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto px-4 py-4">
        <FilterSection
          title="势力"
          description="按真实阵营快速收窄目录范围。"
          summary={`${filters.selectedFactions.length || '全部'} 项`}
          open={openSections.factions}
          onToggle={() => toggleSection('factions')}
        >
          <div className="space-y-2">
            {factions.map((faction) => {
              const selected = filters.selectedFactions.includes(faction);
              return (
                <FilterRow
                  key={faction}
                  selected={selected}
                  label={faction}
                  helper="阵营筛选"
                  count={factionCounts[faction] ?? 0}
                  tone="sky"
                  onClick={() => onToggleFaction(faction)}
                />
              );
            })}
          </div>
        </FilterSection>

        <FilterSection
          title="兵种"
          description="整行可点，减少在列表里找同类卡的来回切换。"
          summary={`${filters.selectedUnitTypes.length || '全部'} 项`}
          open={openSections.unitTypes}
          onToggle={() => toggleSection('unitTypes')}
        >
          <div className="space-y-2">
            {unitTypes.map((unitType) => {
              const selected = filters.selectedUnitTypes.includes(unitType);
              return (
                <FilterRow
                  key={unitType}
                  selected={selected}
                  label={unitType}
                  helper={helperForUnitType(unitType)}
                  count={unitTypeCounts[unitType] ?? 0}
                  tone="emerald"
                  onClick={() => onToggleUnitType(unitType)}
                />
              );
            })}
          </div>
        </FilterSection>

        <FilterSection
          title="成本"
          description={`目录成本范围 ${costRange[0].toFixed(1)} - ${costRange[1].toFixed(1)}`}
          summary={findSelectedCostLabel(costOptions, filters.selectedCost)}
          open={openSections.cost}
          onToggle={() => toggleSection('cost')}
        >
          <div className="space-y-2">
            {costOptions.map((option) => (
              <FilterRow
                key={option.value}
                selected={filters.selectedCost === option.value}
                label={option.label}
                helper={option.helper}
                count={costCounts[option.value] ?? 0}
                tone="orange"
                onClick={() => onCostChange(option.value)}
              />
            ))}
          </div>
        </FilterSection>

        <FilterSection
          title="武力"
          description="更清楚地锁定前排压制与正面交换强度。"
          summary={`${filters.strengthRange[0]} - ${filters.strengthRange[1]}`}
          open={openSections.strength}
          onToggle={() => toggleSection('strength')}
        >
          <RangePanel
            bounds={strengthBounds}
            range={filters.strengthRange}
            accentTone="orange"
            onChange={onStrengthRangeChange}
          />
        </FilterSection>

        <FilterSection
          title="知力"
          description="更快定位谋略控制、后排策应与高知力组件。"
          summary={`${filters.intelligenceRange[0]} - ${filters.intelligenceRange[1]}`}
          open={openSections.intelligence}
          onToggle={() => toggleSection('intelligence')}
        >
          <RangePanel
            bounds={intelligenceBounds}
            range={filters.intelligenceRange}
            accentTone="sky"
            onChange={onIntelligenceRangeChange}
          />
        </FilterSection>
      </div>
    </aside>
  );
}

interface FilterSectionProps {
  title: string;
  description: string;
  summary: string;
  open: boolean;
  onToggle: () => void;
  children: ReactNode;
}

function FilterSection({
  title,
  description,
  summary,
  open,
  onToggle,
  children,
}: FilterSectionProps) {
  return (
    <section className="rounded-[20px] border border-stone-200/80 bg-white/88">
      <button
        type="button"
        onClick={onToggle}
        className="flex w-full items-start justify-between gap-3 rounded-[20px] px-4 py-3 text-left transition hover:bg-stone-50 focus:outline-none focus:ring-2 focus:ring-sky-200"
      >
        <div>
          <p className="text-sm font-semibold text-slate-800">{title}</p>
          <p className="mt-1 text-xs leading-5 text-slate-500">{description}</p>
        </div>
        <div className="flex items-center gap-2">
          <span className="rounded-full bg-stone-100 px-2.5 py-1 text-[11px] font-semibold text-slate-500">
            {summary}
          </span>
          <span
            className={`inline-flex h-6 w-6 items-center justify-center rounded-full border border-stone-200 text-slate-400 transition ${
              open ? 'rotate-180' : ''
            }`}
            aria-hidden="true"
          >
            ˅
          </span>
        </div>
      </button>

      {open ? <div className="border-t border-stone-100 px-3 pb-3 pt-2">{children}</div> : null}
    </section>
  );
}

interface FilterRowProps {
  label: string;
  helper: string;
  count: number;
  selected: boolean;
  tone: 'sky' | 'emerald' | 'orange';
  onClick: () => void;
}

function FilterRow({ label, helper, count, selected, tone, onClick }: FilterRowProps) {
  const toneClass = getToneClass(tone, selected);

  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={selected}
      className={`flex w-full items-center justify-between gap-3 rounded-[16px] border px-3 py-2.5 text-left transition focus:outline-none focus:ring-2 focus:ring-offset-1 ${toneClass}`}
    >
      <div className="flex min-w-0 items-start gap-3">
        <span
          className={`mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full border text-[11px] font-bold ${
            selected
              ? 'border-current bg-white/80 text-current'
              : 'border-stone-200 bg-stone-50 text-slate-400'
          }`}
          aria-hidden="true"
        >
          {selected ? '✓' : '·'}
        </span>
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold">{label}</p>
          <p className={`truncate text-xs ${selected ? 'text-current/70' : 'text-slate-500'}`}>
            {helper}
          </p>
        </div>
      </div>

      <span
        className={`shrink-0 rounded-full px-2.5 py-1 text-[11px] font-semibold ${
          selected ? 'bg-white/85 text-current' : 'bg-stone-100 text-slate-500'
        }`}
      >
        {count}
      </span>
    </button>
  );
}

interface RangePanelProps {
  bounds: StatRange;
  range: StatRange;
  accentTone: 'sky' | 'orange';
  onChange: (range: StatRange) => void;
}

function RangePanel({ bounds, range, accentTone, onChange }: RangePanelProps) {
  const accentClass = accentTone === 'orange' ? 'text-orange-700' : 'text-sky-700';
  const rangeAccent = accentTone === 'orange' ? 'accent-orange-500' : 'accent-sky-600';

  return (
    <div className="space-y-3 rounded-[18px] border border-stone-200/80 bg-stone-50/60 px-3 py-3">
      <div className="flex items-center justify-between rounded-[14px] bg-white px-3 py-2">
        <div>
          <p className="text-xs font-medium text-slate-500">当前范围</p>
          <p className={`mt-1 text-sm font-semibold ${accentClass}`}>
            {range[0]} - {range[1]}
          </p>
        </div>
        <div className="text-right text-xs text-slate-400">
          <p>最小 {bounds[0]}</p>
          <p>最大 {bounds[1]}</p>
        </div>
      </div>

      <RangeSlider
        label="最小值"
        bounds={bounds}
        value={range[0]}
        accentClassName={rangeAccent}
        onChange={(value) => onChange([value, range[1]])}
      />

      <RangeSlider
        label="最大值"
        bounds={bounds}
        value={range[1]}
        accentClassName={rangeAccent}
        onChange={(value) => onChange([range[0], value])}
      />
    </div>
  );
}

interface RangeSliderProps {
  label: string;
  bounds: StatRange;
  value: number;
  accentClassName: string;
  onChange: (value: number) => void;
}

function RangeSlider({ label, bounds, value, accentClassName, onChange }: RangeSliderProps) {
  return (
    <div className="rounded-[14px] bg-white px-3 py-2.5">
      <div className="mb-2 flex items-center justify-between text-xs">
        <span className="font-medium text-slate-500">{label}</span>
        <span className="font-semibold text-slate-700">{value}</span>
      </div>
      <input
        type="range"
        min={bounds[0]}
        max={bounds[1]}
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
        className={`w-full ${accentClassName}`}
      />
      <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-400">
        <span>{bounds[0]}</span>
        <span>{bounds[1]}</span>
      </div>
    </div>
  );
}

function findSelectedCostLabel(
  costOptions: { value: CostTier; label: string; helper: string }[],
  selectedCost: CostTier,
): string {
  return costOptions.find((option) => option.value === selectedCost)?.label ?? '全部';
}

function getToneClass(tone: FilterRowProps['tone'], selected: boolean): string {
  if (selected) {
    switch (tone) {
      case 'sky':
        return 'border-sky-300 bg-sky-50 text-sky-800 hover:border-sky-400 focus:ring-sky-200';
      case 'emerald':
        return 'border-emerald-300 bg-emerald-50 text-emerald-800 hover:border-emerald-400 focus:ring-emerald-200';
      case 'orange':
        return 'border-orange-300 bg-orange-50 text-orange-800 hover:border-orange-400 focus:ring-orange-200';
      default:
        return 'border-slate-300 bg-slate-50 text-slate-800 focus:ring-slate-200';
    }
  }

  switch (tone) {
    case 'sky':
      return 'border-stone-200 bg-white text-slate-700 hover:border-sky-200 hover:bg-sky-50/60 focus:ring-sky-200';
    case 'emerald':
      return 'border-stone-200 bg-white text-slate-700 hover:border-emerald-200 hover:bg-emerald-50/60 focus:ring-emerald-200';
    case 'orange':
      return 'border-stone-200 bg-white text-slate-700 hover:border-orange-200 hover:bg-orange-50/60 focus:ring-orange-200';
    default:
      return 'border-stone-200 bg-white text-slate-700 focus:ring-slate-200';
  }
}

function helperForUnitType(unitType: UnitType): string {
  switch (unitType) {
    case '騎兵':
      return '高机动切入';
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
