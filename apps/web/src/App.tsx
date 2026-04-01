import { startTransition, useDeferredValue, useEffect, useState } from 'react';
import { CardGrid } from './components/CardGrid';
import { FilterSidebar } from './components/FilterSidebar';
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
  CatalogFacets,
  CostTier,
  Faction,
  FilterState,
  StatRange,
  UnitType,
} from './types';

const TOP_BAR_HEIGHT = '9rem';
const SIDEBAR_WIDTH = '19rem';

function App() {
  const [catalogFacets, setCatalogFacets] = useState<CatalogFacets>(createEmptyCatalogFacets);
  const [cards, setCards] = useState(() => buildCardViewModels([]));
  const [isCatalogLoading, setIsCatalogLoading] = useState(true);
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [filters, setFilters] = useState<FilterState>(() =>
    createDefaultFilters(createEmptyCatalogFacets()),
  );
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

  // 顶部输入框保持轻快，筛选和排序延后到展示层统一派生。
  const deferredQuery = useDeferredValue(filters.query);
  const derivedFilters: FilterState = { ...filters, query: deferredQuery };
  const filteredCards = filterCards(cards, derivedFilters);
  const visibleCards = sortCardsForDisplay(filteredCards);
  const isSearching = filters.query !== deferredQuery;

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

  function resetFilters() {
    updateFilters((current) => ({
      ...createDefaultFilters(catalogFacets),
      query: current.query,
    }));
  }

  function retryCatalogLoad() {
    setReloadKey((current) => current + 1);
  }

  return (
    <div className="min-h-screen bg-[radial-gradient(circle_at_top,_rgba(59,130,246,0.08),_transparent_35%),linear-gradient(180deg,_#fbf7f0_0%,_#f4efe5_100%)] text-slate-900">
      <SearchBar
        query={filters.query}
        examples={EXAMPLE_QUERIES}
        placeholder={SEARCH_PLACEHOLDER}
        statusText={buildSearchBarStatusText({
          total: catalogFacets.total,
          resultCount: visibleCards.length,
          isCatalogLoading,
          isSearching,
          catalogError,
        })}
        onQueryChange={setQuery}
        onExampleClick={setQuery}
        onClear={() => setQuery('')}
        onOpenFilters={() => setIsMobileFilterOpen(true)}
      />

      <div className="mx-auto max-w-[1800px]">
        <aside
          className="fixed bottom-4 left-0 top-36 z-30 hidden px-4 lg:block xl:px-6"
          style={{ width: SIDEBAR_WIDTH }}
        >
          <FilterSidebar
            factions={catalogFacets.factions}
            unitTypes={catalogFacets.unitTypes}
            costOptions={COST_OPTIONS}
            costRange={catalogFacets.costRange}
            strengthBounds={catalogFacets.strengthRange}
            intelligenceBounds={catalogFacets.intelligenceRange}
            filters={filters}
            onToggleFaction={toggleFaction}
            onToggleUnitType={toggleUnitType}
            onCostChange={setCost}
            onStrengthRangeChange={setStrengthRange}
            onIntelligenceRangeChange={setIntelligenceRange}
            onReset={resetFilters}
          />
        </aside>

        <main
          className="px-4 pb-16 sm:px-6 lg:pl-[21rem] xl:px-8"
          style={{ paddingTop: TOP_BAR_HEIGHT }}
        >
          <div className="space-y-5 pt-4">
            <div className="flex flex-col gap-2 lg:flex-row lg:items-end lg:justify-between">
              <div>
                <p className="text-xs font-semibold uppercase tracking-[0.28em] text-slate-400">
                  Database Browser
                </p>
                <h2 className="mt-1 font-['Noto_Serif_SC','STZhongsong','KaiTi',serif] text-3xl font-bold text-slate-900">
                  卡牌主览区
                </h2>
              </div>
              <p className="max-w-2xl text-sm leading-7 text-slate-500">
                当前已接入真实卡牌目录，主卡区按本地筛选联动，卡图优先读取本地小图资源。
              </p>
            </div>

            {isCatalogLoading ? <LoadingState /> : null}
            {catalogError ? <ErrorState message={catalogError} onRetry={retryCatalogLoad} /> : null}
            {!isCatalogLoading && !catalogError ? <CardGrid cards={visibleCards} /> : null}
          </div>
        </main>
      </div>

      {isMobileFilterOpen ? (
        <div className="fixed inset-0 z-50 bg-slate-950/30 px-4 py-4 backdrop-blur-sm lg:hidden">
          <div className="mx-auto h-full max-w-md">
            <div className="mb-3 flex justify-end">
              <button
                type="button"
                onClick={() => setIsMobileFilterOpen(false)}
                className="rounded-full bg-white/95 px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm"
              >
                关闭
              </button>
            </div>
            <div className="h-[calc(100%-3rem)]">
              <FilterSidebar
                factions={catalogFacets.factions}
                unitTypes={catalogFacets.unitTypes}
                costOptions={COST_OPTIONS}
                costRange={catalogFacets.costRange}
                strengthBounds={catalogFacets.strengthRange}
                intelligenceBounds={catalogFacets.intelligenceRange}
                filters={filters}
                onToggleFaction={toggleFaction}
                onToggleUnitType={toggleUnitType}
                onCostChange={setCost}
                onStrengthRangeChange={setStrengthRange}
                onIntelligenceRangeChange={setIntelligenceRange}
                onReset={resetFilters}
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
  resultCount: number;
  isCatalogLoading: boolean;
  isSearching: boolean;
  catalogError: string | null;
}): string {
  if (params.isCatalogLoading) {
    return '目录加载中…';
  }
  if (params.catalogError) {
    return '目录加载失败';
  }
  if (params.isSearching) {
    return '检索中…';
  }
  return `目录 ${params.total} 张 / 当前命中 ${params.resultCount} 张`;
}

function LoadingState() {
  return (
    <section className="flex min-h-[420px] items-center justify-center rounded-[32px] border border-slate-200 bg-white/70 px-6 py-10 text-center">
      <div className="space-y-3">
        <p className="text-xs font-semibold uppercase tracking-[0.28em] text-sky-700">Loading</p>
        <h3 className="font-['Noto_Serif_SC','STZhongsong','KaiTi',serif] text-3xl font-bold text-slate-900">
          正在加载真实卡牌目录
        </h3>
        <p className="max-w-xl text-sm leading-7 text-slate-500">
          首次请求会读取本地数据库并返回完整目录，加载完成后筛选项会自动切换为真实势力与兵种。
        </p>
      </div>
    </section>
  );
}

function ErrorState(props: { message: string; onRetry: () => void }) {
  return (
    <section className="flex min-h-[420px] items-center justify-center rounded-[32px] border border-rose-200 bg-rose-50/80 px-6 py-10 text-center">
      <div className="space-y-3">
        <p className="text-xs font-semibold uppercase tracking-[0.28em] text-rose-600">
          Catalog Error
        </p>
        <h3 className="font-['Noto_Serif_SC','STZhongsong','KaiTi',serif] text-3xl font-bold text-slate-900">
          目录暂时不可用
        </h3>
        <p className="max-w-xl text-sm leading-7 text-slate-500">{props.message}</p>
        <button
          type="button"
          onClick={props.onRetry}
          className="rounded-full bg-rose-600 px-5 py-3 text-sm font-semibold text-white transition hover:bg-rose-700"
        >
          重新加载
        </button>
      </div>
    </section>
  );
}
