import React from 'react';
import { ExternalLink, TrendingDown } from 'lucide-react';
import type { PriceItem } from '../types';

interface Props {
  items: PriceItem[];
}

const Sparkline: React.FC<{ points: { date: string; cny: number }[] }> = ({ points }) => {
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
      <polyline
        fill="none"
        stroke="url(#sparkGrad)"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={coords}
      />
      <defs>
        <linearGradient id="sparkGrad" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="#34d399" />
          <stop offset="100%" stopColor="#38bdf8" />
        </linearGradient>
      </defs>
    </svg>
  );
};

export const PricePanel: React.FC<Props> = ({ items }) => {
  if (items.length === 0) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-10 text-center text-sm text-slate-400">
        暂无跨区价格快照。运行一次采集引擎（`python -m engine.cli collect`）后这里会展示 PriceAI 48 国比价与历史趋势。
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-slate-800 bg-slate-900/60 px-5 py-3.5 text-sm text-slate-200">
        <div className="flex items-center gap-2">
          <TrendingDown className="h-4 w-4 text-emerald-400" />
          <span>数据来源：PriceAI 官方 App Store 48 国快照（按人民币折算，对比美区基准价）</span>
        </div>
        <span className="text-slate-300">共追踪 {items.length} 个商品/地区</span>
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {items.map((item) => {
          const pctVsUs =
            item.us_cny_price && item.us_cny_price > 0
              ? Math.min(100, Math.round((item.latest_cny / item.us_cny_price) * 100))
              : 100;

          return (
            <div
              key={item.product_key}
              className="rounded-2xl border border-slate-800 bg-slate-900/75 p-5 transition hover:border-slate-700"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="font-mono text-sm uppercase tracking-wider text-sky-400">
                    {item.app_slug} · {item.plan_slug}
                  </div>
                  <div className="mt-1 text-lg font-semibold text-slate-100">
                    {item.region_label}（{item.region_code}）
                  </div>
                </div>
                {item.discount_pct != null && item.discount_pct > 0 && (
                  <span className="rounded-full bg-rose-500/15 px-3 py-1 font-mono text-sm font-semibold text-rose-200">
                    省 {item.discount_pct}%
                  </span>
                )}
              </div>

              <div className="mt-4 flex items-baseline justify-between">
                <div>
                  <span className="font-mono text-3xl font-bold text-emerald-300">
                    ¥{item.latest_cny.toFixed(1)}
                  </span>
                  <span className="ml-2 font-mono text-sm text-slate-300">
                    ({item.latest_local} {item.currency_code})
                  </span>
                </div>
                {item.us_cny_price && (
                  <span className="text-sm text-slate-300">美区 ¥{item.us_cny_price.toFixed(1)}</span>
                )}
              </div>

              <div className="mt-3">
                <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-800">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-emerald-400 to-sky-400 transition-all"
                    style={{ width: `${pctVsUs}%` }}
                  />
                </div>
                <div className="mt-2 flex items-center justify-between text-xs text-slate-300">
                  <span>历史区间：¥{item.min_cny.toFixed(1)} – ¥{item.max_cny.toFixed(1)}</span>
                  <span>{item.points.length} 次快照</span>
                </div>
                <Sparkline points={item.points} />
              </div>

              {item.source_url && (
                <a
                  href={item.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-3.5 inline-flex items-center gap-1.5 text-sm text-slate-200 hover:text-emerald-300"
                >
                  查看商店原页
                  <ExternalLink className="h-4 w-4" />
                </a>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};
