import { useEffect, useState } from 'react';
import type { CardViewModel, Faction } from '../types';

interface CardItemProps {
  card: CardViewModel;
}

export function CardItem({ card }: CardItemProps) {
  const factionStyle = getFactionStyle(card.faction);
  const [imageSrc, setImageSrc] = useState(() => card.localImageUrl || card.remoteImageUrl);

  useEffect(() => {
    setImageSrc(card.localImageUrl || card.remoteImageUrl);
  }, [card.localImageUrl, card.remoteImageUrl]);

  function handleImageError() {
    if (card.remoteImageUrl && imageSrc !== card.remoteImageUrl) {
      setImageSrc(card.remoteImageUrl);
      return;
    }

    setImageSrc('');
  }

  return (
    <article className="group flex h-full flex-col overflow-hidden rounded-[32px] border border-slate-200/80 bg-[#fffdf9] shadow-[0_18px_40px_rgba(15,23,42,0.08)] transition duration-300 hover:-translate-y-1.5 hover:border-sky-300 hover:shadow-[0_26px_56px_rgba(30,64,175,0.16)]">
      <div className="px-5 pt-5">
        <div className="relative overflow-hidden rounded-[28px] border border-slate-200/70 bg-[radial-gradient(circle_at_top,_rgba(59,130,246,0.14),_transparent_42%),linear-gradient(180deg,_#f8fafc_0%,_#eef2ff_100%)] px-4 pb-5 pt-4">
          <div className="pointer-events-none absolute inset-x-8 bottom-4 h-6 rounded-full bg-slate-950/12 blur-2xl" />
          {imageSrc ? (
            <div className="relative mx-auto w-full max-w-[14rem]">
              {/* 小卡图原始尺寸接近 160x256，这里按 5:8 比例完整展示，避免横向裁切。 */}
              <img
                src={imageSrc}
                alt={card.name}
                loading="lazy"
                decoding="async"
                onError={handleImageError}
                className="relative aspect-[5/8] w-full object-contain drop-shadow-[0_20px_30px_rgba(15,23,42,0.24)] transition duration-500 group-hover:-translate-y-1.5 group-hover:scale-[1.02]"
              />
            </div>
          ) : (
            <div className="mx-auto flex aspect-[5/8] w-full max-w-[14rem] items-end rounded-[22px] bg-gradient-to-br from-slate-200 via-slate-100 to-white p-5">
              <div>
                <p className="text-xs font-semibold uppercase tracking-[0.24em] text-slate-500">
                  {card.faction}
                </p>
                <p className="mt-2 font-['Noto_Serif_SC','STZhongsong','KaiTi',serif] text-3xl font-bold text-slate-900">
                  {card.name}
                </p>
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="flex flex-1 flex-col gap-4 px-5 pb-5 pt-4">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className={`rounded-full px-3 py-1 text-xs font-semibold ${factionStyle.badge}`}>
                {card.faction}
              </span>
              <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-700">
                {card.unitType}
              </span>
              <span className="rounded-full bg-slate-950/85 px-3 py-1 text-[11px] font-semibold tracking-[0.18em] text-white">
                {card.cardCode}
              </span>
            </div>

            <h3 className="mt-3 font-['Noto_Serif_SC','STZhongsong','KaiTi',serif] text-[1.95rem] font-bold leading-tight text-slate-900">
              {card.name}
            </h3>
            <p className="mt-1 text-xs font-medium tracking-[0.18em] text-slate-400">
              {buildMetaLine(card)}
            </p>
            <p className="mt-2 text-sm leading-6 text-slate-500 [display:-webkit-box] overflow-hidden [-webkit-box-orient:vertical] [-webkit-line-clamp:4]">
              {card.flavorText}
            </p>
          </div>

          <div className="shrink-0 rounded-2xl border border-orange-200 bg-orange-50 px-3 py-2 text-center text-orange-700">
            <p className="text-[10px] font-semibold uppercase tracking-[0.22em]">Cost</p>
            <p className="text-lg font-bold">{card.costLabel}</p>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <StatBox label="武力" value={card.strength} tone="from-orange-500/15 to-orange-100" />
          <StatBox label="知力" value={card.intelligence} tone="from-sky-500/15 to-sky-100" />
        </div>

        <div className="mt-auto flex flex-wrap gap-2">
          {card.skillTags.length > 0 ? (
            card.skillTags.map((tag) => (
              <span
                key={tag}
                className="rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700"
              >
                {tag}
              </span>
            ))
          ) : (
            <span className="rounded-full border border-dashed border-slate-300 px-3 py-1 text-xs font-semibold text-slate-400">
              暂无特技标签
            </span>
          )}
        </div>
      </div>
    </article>
  );
}

interface StatBoxProps {
  label: string;
  value: number;
  tone: string;
}

function StatBox({ label, value, tone }: StatBoxProps) {
  return (
    <div className={`rounded-2xl bg-gradient-to-br ${tone} px-4 py-3`}>
      <p className="text-xs font-semibold uppercase tracking-[0.24em] text-slate-500">{label}</p>
      <p className="mt-2 text-2xl font-bold text-slate-900">{value}</p>
    </div>
  );
}

function buildMetaLine(card: CardViewModel): string {
  return [card.period, card.cardType, card.rarity].filter(Boolean).join(' · ');
}

function getFactionStyle(faction: Faction): { badge: string } {
  switch (faction) {
    case '蒼':
      return { badge: 'bg-sky-700 text-white' };
    case '玄':
      return { badge: 'bg-slate-700 text-white' };
    case '碧':
      return { badge: 'bg-emerald-600 text-white' };
    case '緋':
      return { badge: 'bg-rose-600 text-white' };
    case '紫':
      return { badge: 'bg-violet-600 text-white' };
    case '琥':
      return { badge: 'bg-amber-600 text-white' };
    case '黄':
      return { badge: 'bg-yellow-300 text-slate-900' };
    default:
      return { badge: 'bg-slate-700 text-white' };
  }
}
