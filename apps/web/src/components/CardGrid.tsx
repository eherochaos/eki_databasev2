import type { CardDensity, CardViewModel } from '../types';
import { CardItem } from './CardItem';

interface CardGridProps {
  cards: CardViewModel[];
  density: CardDensity;
  onCardClick?: (card: CardViewModel) => void;
}

export function CardGrid({ cards, density, onCardClick }: CardGridProps) {
  if (cards.length === 0) {
    return (
      <section className="flex h-full min-h-[340px] items-center justify-center rounded-[24px] border border-dashed border-stone-300 bg-white/75 px-6 py-10 text-center">
        <div className="max-w-md space-y-3">
          <p className="text-xs font-semibold uppercase tracking-[0.28em] text-slate-400">
            No Result
          </p>
          <h2 className="text-2xl font-semibold tracking-tight text-slate-900">
            没有找到符合条件的卡牌
          </h2>
          <p className="text-sm leading-7 text-slate-500">
            可以先移除部分筛选条件，或者尝试顶部示例词，比如“蒼 騎兵”或“高知力”。
          </p>
        </div>
      </section>
    );
  }

  const gridClassName =
    density === 'compact'
      ? 'grid-cols-[repeat(auto-fill,minmax(15.5rem,1fr))] gap-3'
      : 'grid-cols-[repeat(auto-fill,minmax(17rem,1fr))] gap-3.5';

  return (
    <section className={`grid ${gridClassName} xl:gap-4`}>
      {cards.map((card) => (
        <CardItem
          key={card.id}
          card={card}
          density={density}
          onClick={card.officialUrl || card.wikiUrl ? onCardClick : undefined}
        />
      ))}
    </section>
  );
}
