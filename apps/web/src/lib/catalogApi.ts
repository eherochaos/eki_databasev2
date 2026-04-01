import type { CardCatalogResponse } from '../types';

export async function fetchCardCatalog(signal?: AbortSignal): Promise<CardCatalogResponse> {
  const response = await fetch('/api/cards/catalog', { signal });
  if (!response.ok) {
    throw new Error(`目录接口请求失败（${response.status}）`);
  }

  return (await response.json()) as CardCatalogResponse;
}
