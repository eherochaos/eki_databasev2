import type { CardViewModel } from '../types';
import { CardItem } from './CardItem';

interface CardGridProps {
  cards: CardViewModel[];
}

export function CardGrid({ cards }: CardGridProps) {
  if (cards.length === 0) {
    return (
      <section className="flex h-full min-h-[420px] items-center justify-center rounded-[32px] border border-dashed border-slate-300 bg-white/70 px-6 py-10 text-center">
        <div className="max-w-md space-y-3">
          <p className="text-xs font-semibold uppercase tracking-[0.28em] text-slate-400">
            No Result
          </p>
          <h2 className="font-['Noto_Serif_SC','STZhongsong','KaiTi',serif] text-3xl font-bold text-slate-900">
            没有找到符合条件的卡牌
          </h2>
          <p className="text-sm leading-7 text-slate-500">
            可以先清空部分筛选，或者尝试顶部示例词，比如“蒼 騎兵”或“高知力 火计”。
          </p>
        </div>
      </section>
    );
  }

  return (
    <section className="grid grid-cols-[repeat(auto-fit,minmax(16.5rem,19rem))] justify-center gap-6 xl:gap-7">
      {cards.map((card) => (
        <CardItem key={card.id} card={card} />
      ))}
    </section>
  );
}
