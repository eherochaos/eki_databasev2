import { useEffect, useState, type KeyboardEvent } from 'react';
import type { CardDensity, CardViewModel, Faction } from '../types';

interface CardItemProps {
  card: CardViewModel;
  density?: CardDensity;
  onClick?: (card: CardViewModel) => void;
}

export function CardItem({ card, density = 'standard', onClick }: CardItemProps) {
  const factionStyle = getFactionStyle(card.faction);
  const [imageSrc, setImageSrc] = useState(() => card.localImageUrl || card.remoteImageUrl);
  const isInteractive = typeof onClick === 'function';
  const isCompact = density === 'compact';
  const displayTags = buildDisplayTags(card);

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

  function handleActivate() {
    if (onClick) {
      onClick(card);
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (!isInteractive) {
      return;
    }

    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      handleActivate();
    }
  }

  return (
    <article
      title={`${card.cardCode} · ${card.name}`}
      role={isInteractive ? 'button' : undefined}
      tabIndex={isInteractive ? 0 : undefined}
      onClick={isInteractive ? handleActivate : undefined}
      onKeyDown={handleKeyDown}
      className={`group relative flex min-w-0 overflow-hidden border bg-[linear-gradient(180deg,#ffffff_0%,#fdfaf5_100%)] shadow-[0_8px_18px_rgba(15,23,42,0.05)] transition duration-200 ${
        isCompact
          ? 'h-[180px] rounded-[20px] p-2.5'
          : 'h-[194px] rounded-[22px] p-3'
      } ${
        isInteractive
          ? 'cursor-pointer border-stone-200/80 hover:-translate-y-0.5 hover:border-sky-300 hover:shadow-[0_14px_26px_rgba(15,23,42,0.10)] focus:outline-none focus:ring-2 focus:ring-sky-200 focus:ring-offset-2'
          : 'border-stone-200/80 hover:border-stone-300'
      }`}
    >
      <div
        className={`absolute bottom-3 left-0 top-3 w-1 rounded-full ${factionStyle.rail}`}
        aria-hidden="true"
      />

      <div className={`flex h-full min-w-0 flex-1 ${isCompact ? 'gap-2.5' : 'gap-3'}`}>
        <div className={isCompact ? 'w-[100px] shrink-0' : 'w-[108px] shrink-0'}>
          <div className="relative h-full overflow-hidden rounded-[18px] border border-stone-200/80 bg-[radial-gradient(circle_at_top,_rgba(59,130,246,0.10),_transparent_45%),linear-gradient(180deg,_#f8f7f3_0%,_#ece8df_100%)] p-1.5 shadow-[inset_0_1px_0_rgba(255,255,255,0.72)]">
            {imageSrc ? (
              <img
                src={imageSrc}
                alt={card.name}
                loading="lazy"
                decoding="async"
                onError={handleImageError}
                className="h-full w-full rounded-[14px] object-cover object-top transition duration-300 group-hover:scale-[1.03]"
              />
            ) : (
              <div className="flex h-full items-end rounded-[14px] bg-gradient-to-br from-stone-200 via-stone-100 to-white p-3">
                <p className="text-sm font-semibold text-slate-700">{card.name}</p>
              </div>
            )}

            <div className="pointer-events-none absolute inset-x-2 bottom-2 h-8 rounded-full bg-slate-950/12 blur-xl" />
          </div>
        </div>

        <div className="flex min-w-0 flex-1 flex-col">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="flex items-center gap-2 text-[11px] font-medium text-slate-400">
                <span className={`h-2 w-2 rounded-full ${factionStyle.dot}`} />
                <span>{card.faction}</span>
                <span>·</span>
                <span className="truncate font-mono tracking-[0.06em] text-slate-400">
                  {card.cardCode}
                </span>
              </div>
              <h3
                className={`mt-1 font-semibold leading-[1.15] tracking-tight text-slate-900 [display:-webkit-box] overflow-hidden [-webkit-box-orient:vertical] ${
                  isCompact
                    ? 'text-[15px] [-webkit-line-clamp:2]'
                    : 'text-[16px] [-webkit-line-clamp:2]'
                }`}
              >
                {card.name}
              </h3>
            </div>

            <div
              className={`shrink-0 rounded-full border border-orange-200 bg-orange-50 font-semibold text-orange-700 shadow-[inset_0_1px_0_rgba(255,255,255,0.7)] ${
                isCompact ? 'px-2.5 py-1 text-[12px]' : 'px-3 py-1 text-[13px]'
              }`}
            >
              COST {card.costLabel}
            </div>
          </div>

          <p
            title={card.flavorText}
            className={`mt-2.5 text-slate-600 [display:-webkit-box] overflow-hidden [-webkit-box-orient:vertical] ${
              isCompact
                ? 'text-[12px] leading-5 [-webkit-line-clamp:1]'
                : 'text-[12.5px] leading-[1.5] [-webkit-line-clamp:2]'
            }`}
          >
            {card.flavorText}
          </p>

          <div className="mt-auto space-y-2">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <CompactStat label="武" value={card.strength} tone="text-orange-700" />
                <CompactStat label="知" value={card.intelligence} tone="text-sky-700" />
              </div>
              {card.stratName ? (
                <span className="truncate text-[11px] font-medium text-slate-400">
                  {card.stratName}
                </span>
              ) : null}
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              {displayTags.visible.map((tag) => (
                <span
                  key={tag}
                  className="rounded-full border border-stone-200 bg-stone-50 px-2.5 py-1 text-[11px] font-medium text-slate-600"
                >
                  {tag}
                </span>
              ))}
              {displayTags.hiddenCount > 0 ? (
                <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-semibold text-slate-500">
                  +{displayTags.hiddenCount}
                </span>
              ) : null}
            </div>
          </div>
        </div>
      </div>
    </article>
  );
}

interface CompactStatProps {
  label: string;
  value: number;
  tone: string;
}

function CompactStat({ label, value, tone }: CompactStatProps) {
  return (
    <div className={`inline-flex items-center gap-1.5 text-sm font-semibold ${tone}`}>
      <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-current/10 text-[11px]">
        {label}
      </span>
      <span>{value}</span>
    </div>
  );
}

function buildDisplayTags(card: CardViewModel): { visible: string[]; hiddenCount: number } {
  const allTags = Array.from(new Set([card.unitType, ...card.skillTags].filter(Boolean)));
  return {
    visible: allTags.slice(0, 2),
    hiddenCount: Math.max(allTags.length - 2, 0),
  };
}

function getFactionStyle(faction: Faction): { rail: string; dot: string } {
  switch (faction) {
    case '蒼':
      return { rail: 'bg-sky-600', dot: 'bg-sky-600' };
    case '玄':
      return { rail: 'bg-slate-700', dot: 'bg-slate-700' };
    case '碧':
      return { rail: 'bg-emerald-600', dot: 'bg-emerald-600' };
    case '緋':
      return { rail: 'bg-rose-600', dot: 'bg-rose-600' };
    case '紫':
      return { rail: 'bg-violet-600', dot: 'bg-violet-600' };
    case '琥':
      return { rail: 'bg-amber-600', dot: 'bg-amber-600' };
    case '黄':
      return { rail: 'bg-yellow-400', dot: 'bg-yellow-400' };
    default:
      return { rail: 'bg-slate-500', dot: 'bg-slate-500' };
  }
}
