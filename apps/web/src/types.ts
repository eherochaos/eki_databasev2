export type Faction = string;

export type UnitType = string;

export type CostTier = 'all' | 'low' | 'mid' | 'high';

export type CardSortOption = 'cardCode' | 'cost' | 'strength' | 'intelligence';

export type CardDensity = 'standard' | 'compact';

export type StatRange = [number, number];

export interface CardCatalogItem {
  cardCode: string;
  name: string | null;
  faction: string | null;
  period: string | null;
  cardType: string | null;
  rarity: string | null;
  unitType: string | null;
  costValue: number | null;
  costLabel: string | null;
  strength: number | null;
  intelligence: number | null;
  skillTags: string[];
  stratName: string | null;
  stratCaption: string | null;
  flavorText: string;
  imageUrl: string | null;
  wikiUrl: string | null;
  officialUrl: string | null;
  updatedAt: string;
}

export interface CatalogFacets {
  factions: string[];
  unitTypes: string[];
  costRange: StatRange;
  strengthRange: StatRange;
  intelligenceRange: StatRange;
  total: number;
}

export interface CardCatalogResponse {
  items: CardCatalogItem[];
  facets: CatalogFacets;
}

export interface CardViewModel {
  id: string;
  cardCode: string;
  name: string;
  faction: Faction;
  period: string;
  cardType: string;
  rarity: string;
  unitType: UnitType;
  cost: number;
  costLabel: string;
  strength: number;
  intelligence: number;
  skillTags: string[];
  localImageUrl: string;
  remoteImageUrl: string;
  flavorText: string;
  stratName: string;
  stratCaption: string;
  wikiUrl: string | null;
  officialUrl: string | null;
  updatedAt: string;
  searchTokens: string[];
}

export interface FilterState {
  query: string;
  selectedFactions: Faction[];
  selectedUnitTypes: UnitType[];
  selectedCost: CostTier;
  strengthRange: StatRange;
  intelligenceRange: StatRange;
}
