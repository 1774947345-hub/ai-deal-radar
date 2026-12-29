import React from 'react';
import { ExternalLink, TrendingDown } from 'lucide-react';
import type { PriceItem } from '../types';

interface Props {
  items: PriceItem[];
}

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
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-slate-800 bg-slate-900/60 px-4 py-3 text-xs text-slate-300">
        <div className="flex items-center gap-2">
          <TrendingDown className="h-4 w-4 text-emerald-400" />
          <span>数据来源：PriceAI 官方 App Store 48 国快照（按人民币折算，对比美区基准价）</span>
        </div>
        <span className="text-slate-500">共追踪 {items.length} 个商品/地区</span>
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
              className="rounded-2xl border border-slate-800 bg-slate-900/75 p-4 transition hover:border-slate-700"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="font-mono text-xs uppercase tracking-wider text-sky-400">
                    {item.app_slug} · {item.plan_slug}
                  </div>
                  <div className="mt-1 text-base font-semibold text-slate-100">
                    {item.region_label}（{item.region_code}）
                  </div>
                </div>
                {item.discount_pct != null && item.discount_pct > 0 && (
                  <span className="rounded-full bg-rose-500/15 px-2.5 py-0.5 font-mono text-xs font-semibold text-rose-300">
                    省 {item.discount_pct}%
                  </span>
                )}
              </div>

              <div className="mt-4 flex items-baseline justify-between">
                <div>
                  <span className="font-mono text-2xl font-bold text-emerald-300">
                    ¥{item.latest_cny.toFixed(1)}
                  </span>
                  <span className="ml-2 font-mono text-xs text-slate-400">
                    ({item.latest_local} {item.currency_code})
                  </span>
                </div>
                {item.us_cny_price && (
                  <span className="text-xs text-slate-400">美区 ¥{item.us_cny_price.toFixed(1)}</span>
                )}
              </div>

              <div className="mt-3">
                <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-emerald-400 to-sky-400 transition-all"
                    style={{ width: `${pctVsUs}%` }}
                  />
                </div>
                <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-500">
                  <span>历史区间：¥{item.min_cny.toFixed(1)} – ¥{item.max_cny.toFixed(1)}</span>
                  <span>{item.points.length} 次快照</span>
                </div>
              </div>

              {item.source_url && (
                <a
                  href={item.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-3 inline-flex items-center gap-1 text-xs text-slate-300 hover:text-emerald-300"
                >
                  查看商店原页
                  <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};
