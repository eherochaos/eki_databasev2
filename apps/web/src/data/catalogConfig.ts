import type { CostTier } from '../types';

export const SEARCH_PLACEHOLDER = '试试："蒼 騎兵" 或 "高知力 火計"';

export const EXAMPLE_QUERIES = ['蒼 騎兵', '高知力 火計'];

export const COST_OPTIONS: { value: CostTier; label: string; helper: string }[] = [
  { value: 'all', label: '全部', helper: '不过滤成本' },
  { value: 'low', label: '轻量', helper: '1.0 - 2.0' },
  { value: 'mid', label: '中坚', helper: '2.5 - 3.0' },
  { value: 'high', label: '核心', helper: '3.5 以上' },
];
