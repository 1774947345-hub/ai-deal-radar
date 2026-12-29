import React, { useId } from 'react';
import { AlertTriangle, ExternalLink, Globe2, Store, TrendingDown } from 'lucide-react';
import type { PriceItem } from '../types';

interface Props {
  officialRegions: PriceItem[];
  cardShops: PriceItem[];
}

function formatCny(val: number): string {
  if (val < 1) return `¥${val.toFixed(2)}`;
  if (Math.abs(val * 10 - Math.round(val * 10)) > 1e-6) return `¥${val.toFixed(2)}`;
  return `¥${val.toFixed(1)}`;
}

const Sparkline: React.FC<{ points: { date: string; cny: number }[] }> = ({ points }) => {
  const gradId = useId().replace(/:/g, '');
  if (points.length < 2) return null;
  const vals = points.map((p) => p.cny);
  const min = Math.min(...vals);
  const max = Math.max(...vals);
  const span = max - min || 1;
  const w = 220;
  const h = 36;
  const coords = points
    .map((p, i) => {
      const x = (i / (points.length - 1)) * w;
      const y = h - 4 - ((p.cny - min) / span) * (h - 8);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(' ');
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="mt-2.5 h-9 w-full overflow-visible">
      <defs>
        <linearGradient id={gradId} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="#34d399" />
          <stop offset="100%" stopColor="#38bdf8" />
        </linearGradient>
      </defs>
      <polyline
        fill="none"
        stroke={`url(#${gradId})`}
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={coords}
      />
    </svg>
  );
};

const PriceCard: React.FC<{ item: PriceItem; isCardShop: boolean }> = ({ item, isCardShop }) => {
  const refPrice = item.us_cny_price;
  const pctVsRef =
    refPrice && refPrice > 0
      ? Math.min(100, Math.round((item.latest_cny / refPrice) * 100))
      : 100;
  const refLabel = isCardShop ? '中位价' : '美区';

  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/75 p-5 transition hover:border-slate-700">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="truncate font-mono text-xs uppercase tracking-wider text-sky-400">
            {item.app_slug} · {item.plan_slug}
          </div>
          <div className="mt-1 truncate text-lg font-semibold text-slate-100">
            {isCardShop ? item.region_label : `${item.region_label}（${item.region_code}）`}
          </div>
        </div>
        {item.discount_pct != null && item.discount_pct > 0 && (
          <span className="shrink-0 rounded-full bg-rose-500/15 px-3 py-1 font-mono text-xs font-semibold text-rose-200">
            省 {item.discount_pct}%
          </span>
        )}
      </div>

      <div className="mt-3.5 flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <span className="font-mono text-2xl font-bold text-emerald-300">
            {formatCny(item.latest_cny)}
          </span>
          {!isCardShop && (
            <span className="ml-2 font-mono text-xs text-slate-300">
              ({item.latest_local} {item.currency_code})
            </span>
          )}
        </div>
        {refPrice != null && refPrice > 0 && (
          <span className="text-sm text-slate-300">
            {refLabel} {formatCny(refPrice)}
          </span>
        )}
      </div>

      <div className="mt-3">
        <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
          <div
            className="h-full rounded-full bg-gradient-to-r from-emerald-400 to-sky-400 transition-all"
            style={{ width: `${pctVsRef}%` }}
          />
        </div>
        <div className="mt-2 flex items-center justify-between text-xs text-slate-300">
          <span>
            历史区间：{formatCny(item.min_cny)} – {formatCny(item.max_cny)}
          </span>
          <span>{item.points.length} 次快照</span>
        </div>
        <Sparkline points={item.points} />
      </div>

      {item.source_url && (
        <a
          href={item.source_url}
          target="_blank"
          rel="noopener noreferrer"
          className="mt-3 inline-flex items-center gap-1.5 text-sm text-slate-200 hover:text-emerald-300"
        >
          {isCardShop ? '查看卡网比价详情' : '查看商店原页'}
          <ExternalLink className="h-4 w-4" />
        </a>
      )}
    </div>
  );
};

export const PricePanel: React.FC<Props> = ({ officialRegions, cardShops }) => {
  if (officialRegions.length === 0 && cardShops.length === 0) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-10 text-center text-sm text-slate-300">
        暂无跨区价格快照。运行一次采集引擎后这里会展示官方 48 国低价区与卡网行情参考。
      </div>
    );
  }

  return (
    <div className="space-y-8">
      {/* Section 1: Official App Store Regions */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-emerald-500/25 bg-emerald-500/5 px-5 py-3 text-sm text-slate-200">
          <div className="flex items-center gap-2 font-semibold text-emerald-300">
            <Globe2 className="h-4 w-4" />
            官方 App Store 48 国跨区低价（PriceAI 快照，对比美区基准价）
          </div>
          <span className="text-slate-300">共 {officialRegions.length} 项</span>
        </div>

        {officialRegions.length === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 text-center text-sm text-slate-400">
            暂无官方跨区快照记录。
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {officialRegions.map((item) => (
              <PriceCard key={item.product_key} item={item} isCardShop={false} />
            ))}
          </div>
        )}
      </section>

      {/* Section 2: Third-party card shops */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-amber-500/25 bg-amber-500/5 px-5 py-3 text-sm text-slate-200">
          <div className="flex items-center gap-2 font-semibold text-amber-300">
            <Store className="h-4 w-4" />
            第三方卡网行情参考（lowb.cc，已过滤 &lt;¥1 与占位引流 SKU，对比中位价）
          </div>
          <span className="inline-flex items-center gap-1 text-amber-200">
            <TrendingDown className="h-4 w-4" />
            共 {cardShops.length} 项
          </span>
        </div>

        <div className="flex items-start gap-2 rounded-xl border border-amber-500/25 bg-amber-500/10 px-4 py-2.5 text-sm text-amber-100">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
          <span>第三方卡网存在掉车 / 封号 / 跑路风险，仅供比价参考；如需购买请核对质保天数并小额试单。</span>
        </div>

        {cardShops.length === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 text-center text-sm text-slate-400">
            暂无符合过滤条件的第三方卡网行情。
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {cardShops.map((item) => (
              <PriceCard key={item.product_key} item={item} isCardShop={true} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
};
