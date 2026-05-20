import { startTransition, useDeferredValue, useEffect, useState } from 'react';
import { CardGrid } from './components/CardGrid';
import { FilterSidebar } from './components/FilterSidebar';
import { ResultsToolbar, type ActiveFilterChip } from './components/ResultsToolbar';
import { SearchBar } from './components/SearchBar';
import { COST_OPTIONS, EXAMPLE_QUERIES, SEARCH_PLACEHOLDER } from './data/catalogConfig';
import { fetchCardCatalog } from './lib/catalogApi';
import {
  buildCardViewModels,
  clampRange,
  createDefaultFilters,
  createEmptyCatalogFacets,
  filterCards,
  sortCardsForDisplay,
} from './lib/search';
import type {
  CardDensity,
  CardSortOption,
  CardViewModel,
  CatalogFacets,
  CostTier,
  Faction,
  FilterState,
  StatRange,
  UnitType,
} from './types';

const TOP_BAR_HEIGHT = '5.75rem';

function App() {
  const [catalogFacets, setCatalogFacets] = useState<CatalogFacets>(createEmptyCatalogFacets);
  const [cards, setCards] = useState(() => buildCardViewModels([]));
  const [isCatalogLoading, setIsCatalogLoading] = useState(true);
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [filters, setFilters] = useState<FilterState>(() =>
    createDefaultFilters(createEmptyCatalogFacets()),
  );
  const [sortOption, setSortOption] = useState<CardSortOption>('cardCode');
  const [cardDensity, setCardDensity] = useState<CardDensity>('standard');
  const [isMobileFilterOpen, setIsMobileFilterOpen] = useState(false);

  useEffect(() => {
    const abortController = new AbortController();

    setIsCatalogLoading(true);
    setCatalogError(null);

    fetchCardCatalog(abortController.signal)
      .then((catalog) => {
        if (abortController.signal.aborted) {
          return;
        }

        const nextCards = buildCardViewModels(catalog.items);
        startTransition(() => {
          setCards(nextCards);
          setCatalogFacets(catalog.facets);
          setFilters((current) => ({
            ...createDefaultFilters(catalog.facets),
            query: current.query,
          }));
          setIsCatalogLoading(false);
        });
      })
      .catch((error: unknown) => {
        if (abortController.signal.aborted) {
          return;
        }

        const message = error instanceof Error ? error.message : '目录加载失败。';
        startTransition(() => {
          setCatalogError(message);
          setCards(buildCardViewModels([]));
          setCatalogFacets(createEmptyCatalogFacets());
          setIsCatalogLoading(false);
        });
      });

    return () => {
      abortController.abort();
    };
  }, [reloadKey]);

  // 顶部搜索保持即时手感，真正的列表筛选延后到展示层统一派生。
  const deferredQuery = useDeferredValue(filters.query);
  const derivedFilters: FilterState = { ...filters, query: deferredQuery };
  const filteredCards = filterCards(cards, derivedFilters);
  const visibleCards = sortCardsForDisplay(filteredCards, sortOption);
  const isSearching = filters.query !== deferredQuery;

  const factionCounts = buildValueCounts(
    filterCards(cards, { ...derivedFilters, selectedFactions: [] }),
    (card) => card.faction,
  );
  const unitTypeCounts = buildValueCounts(
    filterCards(cards, { ...derivedFilters, selectedUnitTypes: [] }),
    (card) => card.unitType,
  );
  const costCounts = buildCostCounts(filterCards(cards, { ...derivedFilters, selectedCost: 'all' }));
  const sidebarHasActiveFilters = hasSidebarFilters(filters, catalogFacets);
  const activeFilters = buildActiveFilterChips(filters, catalogFacets);
  const nonQueryFilterCount = activeFilters.filter((filter) => filter.id !== 'query').length;

  function updateFilters(updater: (current: FilterState) => FilterState) {
    startTransition(() => {
      setFilters((current) => updater(current));
    });
  }

  function toggleFaction(targetFaction: Faction) {
    updateFilters((current) => ({
      ...current,
      selectedFactions: current.selectedFactions.includes(targetFaction)
        ? current.selectedFactions.filter((faction) => faction !== targetFaction)
        : [...current.selectedFactions, targetFaction],
    }));
  }

  function toggleUnitType(targetUnitType: UnitType) {
    updateFilters((current) => ({
      ...current,
      selectedUnitTypes: current.selectedUnitTypes.includes(targetUnitType)
        ? current.selectedUnitTypes.filter((unitType) => unitType !== targetUnitType)
        : [...current.selectedUnitTypes, targetUnitType],
    }));
  }

  function setCost(value: CostTier) {
    updateFilters((current) => ({
      ...current,
      selectedCost: value,
    }));
  }

  function setStrengthRange(range: StatRange) {
    updateFilters((current) => ({
      ...current,
      strengthRange: [
        clampRange(range[0], current.strengthRange, 'min')[0],
        clampRange(range[1], [range[0], current.strengthRange[1]], 'max')[1],
      ],
    }));
  }

  function setIntelligenceRange(range: StatRange) {
    updateFilters((current) => ({
      ...current,
      intelligenceRange: [
        clampRange(range[0], current.intelligenceRange, 'min')[0],
        clampRange(range[1], [range[0], current.intelligenceRange[1]], 'max')[1],
      ],
    }));
  }

  function setQuery(value: string) {
    updateFilters((current) => ({
      ...current,
      query: value,
    }));
  }

  function resetSidebarFilters() {
    updateFilters((current) => ({
      ...createDefaultFilters(catalogFacets),
      query: current.query,
    }));
  }

  function clearAllFilters() {
    updateFilters(() => createDefaultFilters(catalogFacets));
  }

  function removeActiveFilter(filterId: string) {
    if (filterId === 'query') {
      setQuery('');
      return;
    }

    if (filterId === 'cost') {
      setCost('all');
      return;
    }

    if (filterId === 'strength') {
      setStrengthRange(catalogFacets.strengthRange);
      return;
    }

    if (filterId === 'intelligence') {
      setIntelligenceRange(catalogFacets.intelligenceRange);
      return;
    }

    if (filterId.startsWith('faction:')) {
      toggleFaction(filterId.replace('faction:', ''));
      return;
    }

    if (filterId.startsWith('unitType:')) {
      toggleUnitType(filterId.replace('unitType:', ''));
    }
  }

  function retryCatalogLoad() {
    setReloadKey((current) => current + 1);
  }

  function handleCardClick(card: CardViewModel) {
    const targetUrl = card.officialUrl ?? card.wikiUrl;
    if (!targetUrl) {
      return;
    }

    window.open(targetUrl, '_blank', 'noopener,noreferrer');
  }

  return (
    <div className="min-h-screen bg-[radial-gradient(circle_at_top,_rgba(59,130,246,0.05),_transparent_28%),linear-gradient(180deg,_#f6f2ea_0%,_#f0ece3_100%)] text-slate-900">
      <SearchBar
        query={filters.query}
        examples={EXAMPLE_QUERIES}
        placeholder={SEARCH_PLACEHOLDER}
        statusText={buildSearchBarStatusText({
          total: catalogFacets.total,
          isCatalogLoading,
          isSearching,
          catalogError,
        })}
        onQueryChange={setQuery}
        onExampleClick={setQuery}
        onClear={() => setQuery('')}
        onOpenFilters={() => setIsMobileFilterOpen(true)}
      />

      <div className="mx-auto max-w-[1920px] px-3 pb-8 sm:px-4 lg:px-5 xl:px-6">
        <div
          className="lg:grid lg:grid-cols-[18.75rem_minmax(0,1fr)] lg:items-start lg:gap-4 xl:grid-cols-[19.25rem_minmax(0,1fr)] xl:gap-5"
          style={{ paddingTop: `calc(${TOP_BAR_HEIGHT} + 12px)` }}
        >
          <aside className="hidden lg:block">
            <div className="sticky top-[calc(5.75rem+1rem)] max-h-[calc(100vh-6.75rem)]">
              <FilterSidebar
                factions={catalogFacets.factions}
                unitTypes={catalogFacets.unitTypes}
                costOptions={COST_OPTIONS}
                costRange={catalogFacets.costRange}
                strengthBounds={catalogFacets.strengthRange}
                intelligenceBounds={catalogFacets.intelligenceRange}
                factionCounts={factionCounts}
                unitTypeCounts={unitTypeCounts}
                costCounts={costCounts}
                filters={filters}
                hasActiveFilters={sidebarHasActiveFilters}
                onToggleFaction={toggleFaction}
                onToggleUnitType={toggleUnitType}
                onCostChange={setCost}
                onStrengthRangeChange={setStrengthRange}
                onIntelligenceRangeChange={setIntelligenceRange}
                onReset={resetSidebarFilters}
              />
            </div>
          </aside>

          <main className="min-w-0 space-y-4">
            <ResultsToolbar
              totalCount={catalogFacets.total}
              resultCount={visibleCards.length}
              feedbackText={buildResultsFeedback({
                total: catalogFacets.total,
                resultCount: visibleCards.length,
                query: filters.query,
                activeFilterCount: nonQueryFilterCount,
                isSearching,
              })}
              sortOption={sortOption}
              density={cardDensity}
              activeFilters={activeFilters}
              onSortChange={setSortOption}
              onDensityChange={setCardDensity}
              onRemoveFilter={removeActiveFilter}
              onClearAll={clearAllFilters}
            />

            {isCatalogLoading ? <LoadingState /> : null}
            {catalogError ? <ErrorState message={catalogError} onRetry={retryCatalogLoad} /> : null}
            {!isCatalogLoading && !catalogError ? (
              <CardGrid cards={visibleCards} density={cardDensity} onCardClick={handleCardClick} />
            ) : null}
          </main>
        </div>
      </div>

      {isMobileFilterOpen ? (
        <div className="fixed inset-0 z-50 bg-slate-950/30 px-4 py-4 backdrop-blur-sm lg:hidden">
          <div className="mx-auto flex h-full max-w-md flex-col gap-3">
            <div className="flex justify-end">
              <button
                type="button"
                onClick={() => setIsMobileFilterOpen(false)}
                className="rounded-full bg-white/95 px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm transition hover:bg-white"
              >
                关闭筛选
              </button>
            </div>
            <div className="min-h-0 flex-1">
              <FilterSidebar
                factions={catalogFacets.factions}
                unitTypes={catalogFacets.unitTypes}
                costOptions={COST_OPTIONS}
                costRange={catalogFacets.costRange}
                strengthBounds={catalogFacets.strengthRange}
                intelligenceBounds={catalogFacets.intelligenceRange}
                factionCounts={factionCounts}
                unitTypeCounts={unitTypeCounts}
                costCounts={costCounts}
                filters={filters}
                hasActiveFilters={sidebarHasActiveFilters}
                onToggleFaction={toggleFaction}
                onToggleUnitType={toggleUnitType}
                onCostChange={setCost}
                onStrengthRangeChange={setStrengthRange}
                onIntelligenceRangeChange={setIntelligenceRange}
                onReset={resetSidebarFilters}
              />
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

export default App;

function buildSearchBarStatusText(params: {
  total: number;
  isCatalogLoading: boolean;
  isSearching: boolean;
  catalogError: string | null;
}): string {
  if (params.isCatalogLoading) {
    return '目录加载中';
  }
  if (params.catalogError) {
    return '目录异常';
  }
  if (params.isSearching) {
    return '结果更新中';
  }
  return `目录已连接 · ${params.total} 张`;
}

function buildResultsFeedback(params: {
  total: number;
  resultCount: number;
  query: string;
  activeFilterCount: number;
  isSearching: boolean;
}): string {
  if (params.isSearching) {
    return '正在根据最新输入刷新结果。';
  }

  if (!params.query && params.activeFilterCount === 0) {
    return `当前显示完整目录，共 ${params.total} 张卡牌，可直接按排序或侧栏条件继续收窄。`;
  }

  const scopes: string[] = [];

  if (params.query) {
    scopes.push(`关键词“${params.query}”`);
  }
  if (params.activeFilterCount > 0) {
    scopes.push(`${params.activeFilterCount} 个筛选条件`);
  }

  return `已定位 ${params.resultCount} 张结果，当前基于${scopes.join(' + ')}进行检索。`;
}

function hasSidebarFilters(filters: FilterState, facets: CatalogFacets): boolean {
  return (
    filters.selectedFactions.length > 0 ||
    filters.selectedUnitTypes.length > 0 ||
    filters.selectedCost !== 'all' ||
    !isSameRange(filters.strengthRange, facets.strengthRange) ||
    !isSameRange(filters.intelligenceRange, facets.intelligenceRange)
  );
}

function buildActiveFilterChips(
  filters: FilterState,
  facets: CatalogFacets,
): ActiveFilterChip[] {
  const chips: ActiveFilterChip[] = [];

  if (filters.query.trim()) {
    chips.push({ id: 'query', label: `关键词：${filters.query.trim()}` });
  }

  filters.selectedFactions.forEach((faction) => {
    chips.push({ id: `faction:${faction}`, label: `势力：${faction}` });
  });

  filters.selectedUnitTypes.forEach((unitType) => {
    chips.push({ id: `unitType:${unitType}`, label: `兵种：${unitType}` });
  });

  if (filters.selectedCost !== 'all') {
    chips.push({
      id: 'cost',
      label: `成本：${findCostLabel(filters.selectedCost)}`,
    });
  }

  if (!isSameRange(filters.strengthRange, facets.strengthRange)) {
    chips.push({
      id: 'strength',
      label: `武力：${filters.strengthRange[0]} - ${filters.strengthRange[1]}`,
    });
  }

  if (!isSameRange(filters.intelligenceRange, facets.intelligenceRange)) {
    chips.push({
      id: 'intelligence',
      label: `知力：${filters.intelligenceRange[0]} - ${filters.intelligenceRange[1]}`,
    });
  }

  return chips;
}

function buildValueCounts(
  cards: CardViewModel[],
  pickValue: (card: CardViewModel) => string,
): Record<string, number> {
  const counts: Record<string, number> = {};

  cards.forEach((card) => {
    const key = pickValue(card);
    counts[key] = (counts[key] ?? 0) + 1;
  });

  return counts;
}

function buildCostCounts(cards: CardViewModel[]): Record<CostTier, number> {
  return {
    all: cards.length,
    low: cards.filter((card) => card.cost <= 2).length,
    mid: cards.filter((card) => card.cost > 2 && card.cost <= 3).length,
    high: cards.filter((card) => card.cost > 3).length,
  };
}

function isSameRange(left: StatRange, right: StatRange): boolean {
  return left[0] === right[0] && left[1] === right[1];
}

function findCostLabel(value: CostTier): string {
  return COST_OPTIONS.find((option) => option.value === value)?.label ?? '全部';
}

function LoadingState() {
  return (
    <section className="flex min-h-[340px] items-center justify-center rounded-[24px] border border-stone-200 bg-white/75 px-6 py-10 text-center">
      <div className="space-y-3">
        <p className="text-xs font-semibold uppercase tracking-[0.28em] text-sky-700">Loading</p>
        <h3 className="text-2xl font-semibold tracking-tight text-slate-900">
          正在加载真实卡牌目录
        </h3>
        <p className="max-w-xl text-sm leading-7 text-slate-500">
          首次请求会读取本地数据库并返回完整目录，加载完成后结果区会同步切换成真实筛选范围。
        </p>
      </div>
    </section>
  );
}

function ErrorState(props: { message: string; onRetry: () => void }) {
  return (
    <section className="flex min-h-[340px] items-center justify-center rounded-[24px] border border-rose-200 bg-rose-50/80 px-6 py-10 text-center">
      <div className="space-y-3">
        <p className="text-xs font-semibold uppercase tracking-[0.28em] text-rose-600">
          Catalog Error
        </p>
        <h3 className="text-2xl font-semibold tracking-tight text-slate-900">
          目录暂时不可用
        </h3>
        <p className="max-w-xl text-sm leading-7 text-slate-500">{props.message}</p>
        <button
          type="button"
          onClick={props.onRetry}
          className="rounded-full bg-rose-600 px-5 py-3 text-sm font-semibold text-white transition hover:bg-rose-700 focus:outline-none focus:ring-2 focus:ring-rose-200"
        >
          重新加载
        </button>
      </div>
    </section>
  );
}
