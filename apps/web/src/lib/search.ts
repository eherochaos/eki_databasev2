import type {
  CardCatalogItem,
  CardSortOption,
  CatalogFacets,
  CardViewModel,
  CostTier,
  FilterState,
  StatRange,
} from '../types';

const COST_TIER_RULES: Record<Exclude<CostTier, 'all'>, (cost: number) => boolean> = {
  low: (cost) => cost <= 2,
  mid: (cost) => cost > 2 && cost <= 3,
  high: (cost) => cost > 3,
};

const LOCAL_CARD_IMAGE_BASE = '/assets/cards/card_small';

export function createEmptyCatalogFacets(): CatalogFacets {
  return {
    factions: [],
    unitTypes: [],
    costRange: [1, 4],
    strengthRange: [1, 12],
    intelligenceRange: [1, 12],
    total: 0,
  };
}

export function createDefaultFilters(
  facets: CatalogFacets = createEmptyCatalogFacets(),
): FilterState {
  return {
    query: '',
    selectedFactions: [],
    selectedUnitTypes: [],
    selectedCost: 'all',
    strengthRange: [facets.strengthRange[0], facets.strengthRange[1]],
    intelligenceRange: [facets.intelligenceRange[0], facets.intelligenceRange[1]],
  };
}

export function buildCardViewModels(items: CardCatalogItem[]): CardViewModel[] {
  return items.map((item) => {
    const name = item.name ?? item.cardCode;
    const faction = item.faction ?? '未分类';
    const unitType = item.unitType ?? '未分类';
    const period = item.period ?? '未收录';
    const cardType = item.cardType ?? '未收录';
    const rarity = item.rarity ?? '未收录';
    const cost = item.costValue ?? 0;
    const strength = item.strength ?? 0;
    const intelligence = item.intelligence ?? 0;
    const skillTags = item.skillTags.filter(Boolean);
    const flavorText = item.flavorText || item.stratCaption || '当前缺少补充描述。';

    return {
      id: item.cardCode,
      cardCode: item.cardCode,
      name,
      faction,
      period,
      cardType,
      rarity,
      unitType,
      cost,
      costLabel: item.costLabel ?? (item.costValue?.toFixed(1) ?? '-'),
      strength,
      intelligence,
      skillTags,
      // 本地小图优先，缺图时再回退远程地址，避免重复下载已经落地的资源。
      localImageUrl: buildLocalImageUrl(item.cardCode),
      remoteImageUrl: item.imageUrl ?? '',
      flavorText,
      stratName: item.stratName ?? '',
      stratCaption: item.stratCaption ?? '',
      wikiUrl: item.wikiUrl,
      officialUrl: item.officialUrl,
      updatedAt: item.updatedAt,
      searchTokens: buildSearchTokens({
        cardCode: item.cardCode,
        name,
        faction,
        period,
        cardType,
        rarity,
        unitType,
        cost,
        strength,
        intelligence,
        skillTags,
        stratName: item.stratName ?? '',
        stratCaption: item.stratCaption ?? '',
        flavorText,
      }),
    };
  });
}

export function clampRange(nextValue: number, range: StatRange, edge: 'min' | 'max'): StatRange {
  if (edge === 'min') {
    return [Math.min(nextValue, range[1]), range[1]];
  }

  return [range[0], Math.max(nextValue, range[0])];
}

export function filterCards(cards: CardViewModel[], filters: FilterState): CardViewModel[] {
  return cards.filter((card) => {
    if (!matchesQuery(card, filters.query)) {
      return false;
    }

    if (filters.selectedFactions.length > 0 && !filters.selectedFactions.includes(card.faction)) {
      return false;
    }

    if (filters.selectedUnitTypes.length > 0 && !filters.selectedUnitTypes.includes(card.unitType)) {
      return false;
    }

    if (filters.selectedCost !== 'all' && !COST_TIER_RULES[filters.selectedCost](card.cost)) {
      return false;
    }

    if (!inRange(card.strength, filters.strengthRange)) {
      return false;
    }

    if (!inRange(card.intelligence, filters.intelligenceRange)) {
      return false;
    }

    return true;
  });
}

export function sortCardsForDisplay(
  cards: CardViewModel[],
  sortOption: CardSortOption = 'cardCode',
): CardViewModel[] {
  return [...cards].sort((left, right) => compareCardOrder(left, right, sortOption));
}

function compareCardOrder(
  left: CardViewModel,
  right: CardViewModel,
  sortOption: CardSortOption,
): number {
  if (sortOption !== 'cardCode') {
    const metricDiff = compareBySortOption(left, right, sortOption);
    if (metricDiff !== 0) {
      return metricDiff;
    }
  }

  const exRankDiff = getExRank(left.cardCode) - getExRank(right.cardCode);
  if (exRankDiff !== 0) {
    return exRankDiff;
  }

  return left.cardCode.localeCompare(right.cardCode, undefined, {
    numeric: true,
    sensitivity: 'base',
  });
}

function getExRank(cardCode: string): number {
  return cardCode.startsWith('EX') ? 1 : 0;
}

function compareBySortOption(
  left: CardViewModel,
  right: CardViewModel,
  sortOption: CardSortOption,
): number {
  switch (sortOption) {
    case 'cost':
      return right.cost - left.cost;
    case 'strength':
      return right.strength - left.strength;
    case 'intelligence':
      return right.intelligence - left.intelligence;
    case 'cardCode':
    default:
      return 0;
  }
}

function buildLocalImageUrl(cardCode: string): string {
  return `${LOCAL_CARD_IMAGE_BASE}/${encodeURIComponent(cardCode)}.jpg`;
}

function matchesQuery(card: CardViewModel, query: string): boolean {
  const normalizedQuery = normalizeText(query);
  if (!normalizedQuery) {
    return true;
  }

  const haystack = buildHaystack(card);
  if (haystack.includes(normalizedQuery)) {
    return true;
  }

  const fragments = extractFragments(query);
  if (fragments.length === 0) {
    return false;
  }

  return fragments.every((fragment) => haystack.includes(normalizeText(fragment)));
}

function extractFragments(query: string): string[] {
  return query
    .split(/[\s\u3000,，、/]+/)
    .map((fragment) => fragment.trim())
    .filter(Boolean);
}

function buildHaystack(card: CardViewModel): string {
  return normalizeText(
    [
      card.cardCode,
      card.name,
      card.faction,
      card.period,
      card.cardType,
      card.rarity,
      card.unitType,
      card.flavorText,
      card.stratName,
      card.stratCaption,
      ...card.skillTags,
      ...card.searchTokens,
    ].join(' '),
  );
}

function normalizeText(value: string): string {
  return value
    .toLowerCase()
    .replace(/[\s\u3000]+/g, '')
    .replace(/[，。、"'“”‘’！!？?:：]/g, '');
}

function inRange(value: number, range: StatRange): boolean {
  return value >= range[0] && value <= range[1];
}

function buildSearchTokens(params: {
  cardCode: string;
  name: string;
  faction: string;
  period: string;
  cardType: string;
  rarity: string;
  unitType: string;
  cost: number;
  strength: number;
  intelligence: number;
  skillTags: string[];
  stratName: string;
  stratCaption: string;
  flavorText: string;
}): string[] {
  const tokens = [
    params.cardCode,
    params.name,
    params.faction,
    params.period,
    params.cardType,
    params.rarity,
    params.unitType,
    ...unitTypeAliases(params.unitType),
    ...params.skillTags,
    params.stratName,
    params.stratCaption,
    params.flavorText,
  ];

  if (params.strength >= 9) {
    tokens.push('高武力');
  }
  if (params.intelligence >= 9) {
    tokens.push('高知力');
  }
  if (params.cost >= 3.5) {
    tokens.push('高成本');
  }
  if (params.cost <= 2) {
    tokens.push('低成本');
  }

  return Array.from(new Set(tokens.filter(Boolean)));
}

function unitTypeAliases(unitType: string): string[] {
  switch (unitType) {
    case '騎兵':
      return ['骑兵', '高机动'];
    case '槍兵':
      return ['枪兵'];
    case '弓兵':
      return ['弓兵', '远程'];
    case '剣豪':
      return ['剑豪', '近战'];
    case '鉄砲隊':
      return ['铁炮队', '铁炮', '火力'];
    default:
      return [];
  }
}
