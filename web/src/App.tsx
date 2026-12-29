import { useEffect, useMemo, useState } from 'react';
import {
  Activity,
  Bookmark,
  Cpu,
  Flame,
  Radar,
  Search,
  ShieldCheck,
  Sparkles,
  TrendingDown,
} from 'lucide-react';
import { DealCardItem } from './components/DealCardItem';
import { PricePanel } from './components/PricePanel';
import { SourcesPanel } from './components/SourcesPanel';
import { MODEL_FILTERS, countDealsByModel, dealMatchesModel } from './models';
import type { CategoryKey, DealCard, GradeKey, MetaPayload, PriceItem } from './types';

type TabKey = 'deals' | 'prices' | 'sources';

const CATEGORY_TABS: { key: 'all' | CategoryKey; label: string }[] = [
  { key: 'all', label: '全部品类' },
  { key: 'activity_student', label: '活动 / 学生福利' },
  { key: 'signup_daily', label: '注册 / 签到积分' },
  { key: 'paid_deal', label: '低价订阅 / 卡网' },
  { key: 'api_compute', label: 'API / 算力额度' },
  { key: 'software_promo', label: '工具限免促销' },
];

const GRADE_OPTIONS: ('all' | GradeKey)[] = ['all', 'S', 'A', 'B', 'C'];
const BOOKMARK_STORAGE_KEY = 'ai_deal_radar_bookmarks_v1';

export default function App() {
  const [tab, setTab] = useState<TabKey>('deals');
  const [deals, setDeals] = useState<DealCard[]>([]);
  const [meta, setMeta] = useState<MetaPayload | null>(null);
  const [prices, setPrices] = useState<PriceItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [query, setQuery] = useState('');
  const [grade, setGrade] = useState<'all' | GradeKey>('all');
  const [category, setCategory] = useState<'all' | CategoryKey>('all');
  const [modelFilter, setModelFilter] = useState<string>('all');
  const [onlyFree, setOnlyFree] = useState(false);
  const [onlyNoCard, setOnlyNoCard] = useState(false);
  const [onlyVerified, setOnlyVerified] = useState(false);
  const [onlyBookmarked, setOnlyBookmarked] = useState(false);
  const [showExpired, setShowExpired] = useState(false);

  const [bookmarks, setBookmarks] = useState<string[]>(() => {
    try {
      const raw = localStorage.getItem(BOOKMARK_STORAGE_KEY);
      return raw ? (JSON.parse(raw) as string[]) : [];
    } catch {
      return [];
    }
  });

  useEffect(() => {
    try {
      localStorage.setItem(BOOKMARK_STORAGE_KEY, JSON.stringify(bookmarks));
    } catch {
      // ignore storage quota errors
    }
  }, [bookmarks]);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const [dealsRes, metaRes, pricesRes] = await Promise.all([
          fetch('./data/deals.json'),
          fetch('./data/meta.json'),
          fetch('./data/price_history.json'),
        ]);
        if (!dealsRes.ok) throw new Error('无法加载 data/deals.json');
        const dealsJson = (await dealsRes.json()) as { deals: DealCard[] };
        const metaJson = metaRes.ok ? ((await metaRes.json()) as MetaPayload) : null;
        const pricesJson = pricesRes.ok ? ((await pricesRes.json()) as { items: PriceItem[] }) : { items: [] };
        if (!active) return;
        setDeals(dealsJson.deals || []);
        setMeta(metaJson);
        setPrices(pricesJson.items || []);
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : '加载数据失败');
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, []);

  const bookmarkSet = useMemo(() => new Set(bookmarks), [bookmarks]);
  const expiredDealsCount = useMemo(() => deals.filter((d) => Boolean(d.is_expired)).length, [deals]);
  const activeDeals = useMemo(() => deals.filter((d) => !d.is_expired), [deals]);
  const modelCounts = useMemo(
    () => countDealsByModel(showExpired ? deals.filter((d) => Boolean(d.is_expired)) : activeDeals),
    [deals, activeDeals, showExpired],
  );

  const toggleBookmark = (id: string) => {
    setBookmarks((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const filteredDeals = useMemo(() => {
    const q = query.trim().toLowerCase();
    return deals.filter((d) => {
      if (showExpired) {
        if (!d.is_expired) return false;
      } else if (d.is_expired) {
        return false;
      }
      if (grade !== 'all' && d.grade !== grade) return false;
      if (category !== 'all' && d.category !== category) return false;
      if (!dealMatchesModel(d, modelFilter)) return false;
      if (onlyFree && !d.is_free) return false;
      if (onlyNoCard && d.needs_card !== false) return false;
      if (onlyVerified && d.verify_status !== 'official_verified') return false;
      if (onlyBookmarked && !bookmarkSet.has(d.id)) return false;
      if (q) {
        const blob = `${d.title} ${d.summary} ${d.brand} ${d.tags.join(' ')} ${d.requirements.join(' ')}`.toLowerCase();
        if (!blob.includes(q)) return false;
      }
      return true;
    });
  }, [deals, showExpired, grade, category, modelFilter, onlyFree, onlyNoCard, onlyVerified, onlyBookmarked, bookmarkSet, query]);

  return (
    <div className="min-h-screen pb-16">
      {/* Header */}
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-slate-950/85 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-400 to-sky-500 text-slate-950 shadow-lg shadow-emerald-500/20">
              <Radar className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight text-slate-100">
                AI Deal Radar <span className="ml-1 text-sm font-medium text-emerald-400">v0.1</span>
              </h1>
              <p className="text-sm text-slate-300">
                国内外 AI 羊毛 · 学生福利 · 每日积分 · 跨区低价 · 核验情报看板
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-900/90 p-1">
            <button
              type="button"
              onClick={() => setTab('deals')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-sm font-semibold transition ${
                tab === 'deals'
                  ? 'bg-emerald-500 text-slate-950'
                  : 'text-slate-200 hover:bg-slate-800'
              }`}
            >
              <Flame className="h-4 w-4" />
              精选情报
            </button>
            <button
              type="button"
              onClick={() => setTab('prices')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-sm font-semibold transition ${
                tab === 'prices'
                  ? 'bg-emerald-500 text-slate-950'
                  : 'text-slate-200 hover:bg-slate-800'
              }`}
            >
              <TrendingDown className="h-4 w-4" />
              低价区比价
            </button>
            <button
              type="button"
              onClick={() => setTab('sources')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-sm font-semibold transition ${
                tab === 'sources'
                  ? 'bg-emerald-500 text-slate-950'
                  : 'text-slate-200 hover:bg-slate-800'
              }`}
            >
              <Activity className="h-4 w-4" />
              信息源健康
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 pt-6 sm:px-6">
        {/* Stats Row */}
        {meta && (
          <section className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            <div className="rounded-2xl border border-slate-800/90 bg-slate-900/70 p-4">
              <div className="text-sm text-slate-300">当前收录</div>
              <div className="mt-1 font-mono text-3xl font-bold text-slate-100">{meta.total_deals}</div>
            </div>
            <div className="rounded-2xl border border-rose-500/25 bg-rose-500/5 p-4">
              <div className="flex items-center gap-1 text-sm text-rose-200">
                <Flame className="h-4 w-4" />
                S 级神价/大羊毛
              </div>
              <div className="mt-1 font-mono text-3xl font-bold text-rose-300">
                {meta.grade_counts?.S ?? 0}
              </div>
            </div>
            <div className="rounded-2xl border border-emerald-500/25 bg-emerald-500/5 p-4">
              <div className="flex items-center gap-1 text-sm text-emerald-200">
                <ShieldCheck className="h-4 w-4" />
                已核验官网
              </div>
              <div className="mt-1 font-mono text-3xl font-bold text-emerald-300">
                {meta.verified_count}
              </div>
            </div>
            <div className="rounded-2xl border border-sky-500/25 bg-sky-500/5 p-4">
              <div className="flex items-center gap-1 text-sm text-sky-200">
                <Sparkles className="h-4 w-4" />
                纯免费白嫖
              </div>
              <div className="mt-1 font-mono text-3xl font-bold text-sky-300">{meta.free_count}</div>
            </div>
            <div className="col-span-2 rounded-2xl border border-slate-800/90 bg-slate-900/70 p-4 sm:col-span-1">
              <div className="text-sm text-slate-300">采集源健康</div>
              <div className="mt-1 font-mono text-3xl font-bold text-slate-100">
                {meta.sources_ok}/{meta.sources_total}
              </div>
              <div className="mt-1 text-xs text-slate-400">
                更新于 {meta.generated_at.slice(0, 16).replace('T', ' ')}
              </div>
            </div>
          </section>
        )}

        {loading && (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-12 text-center text-sm text-slate-400">
            正在加载最新情报...
          </div>
        )}

        {error && (
          <div className="rounded-2xl border border-rose-500/40 bg-rose-500/10 p-6 text-sm text-rose-200">
            {error}
          </div>
        )}

        {!loading && !error && tab === 'deals' && (
          <>
            {/* Filter Controls */}
            <section className="mb-5 space-y-3.5 rounded-2xl border border-slate-800/90 bg-slate-900/70 p-5">
              <div className="flex flex-wrap items-center gap-3">
                <div className="relative min-w-[220px] flex-1">
                  <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <input
                    type="text"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="搜索品牌、活动或关键词（如 Gemini、阿里云、WorkBuddy、免绑卡）"
                    className="w-full rounded-xl border border-slate-700/80 bg-slate-950/70 py-2.5 pl-10 pr-3.5 text-[15px] text-slate-100 placeholder-slate-400 outline-none transition focus:border-emerald-500/60"
                  />
                </div>

                <div className="flex items-center gap-1 rounded-xl border border-slate-700/80 bg-slate-950/70 p-1">
                  {GRADE_OPTIONS.map((g) => (
                    <button
                      key={g}
                      type="button"
                      onClick={() => setGrade(g)}
                      className={`rounded-lg px-3 py-1.5 text-sm font-semibold transition ${
                        grade === g
                          ? 'bg-slate-200 text-slate-950'
                          : 'text-slate-300 hover:text-slate-100'
                      }`}
                    >
                      {g === 'all' ? '全部等级' : `${g}级`}
                    </button>
                  ))}
                </div>
              </div>

              {/* AI Model / Platform Quick Filter */}
              <div className="flex flex-wrap items-center gap-2 border-t border-slate-800/80 pt-3.5">
                <span className="mr-1 inline-flex items-center gap-1 text-sm font-medium text-slate-300">
                  <Cpu className="h-4 w-4 text-sky-400" />
                  按模型：
                </span>
                <button
                  type="button"
                  onClick={() => setModelFilter('all')}
                  className={`rounded-full border px-3 py-1 text-sm transition ${
                    modelFilter === 'all'
                      ? 'border-sky-400/60 bg-sky-500/20 font-semibold text-sky-200'
                      : 'border-slate-700/80 bg-slate-800/40 text-slate-200 hover:bg-slate-800'
                  }`}
                >
                  全部模型
                </button>
                {MODEL_FILTERS.map((m) => {
                  const count = modelCounts[m.key] ?? 0;
                  const active = modelFilter === m.key;
                  return (
                    <button
                      key={m.key}
                      type="button"
                      onClick={() => setModelFilter(active ? 'all' : m.key)}
                      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm transition ${
                        active
                          ? 'border-sky-400/60 bg-sky-500/20 font-semibold text-sky-200'
                          : count > 0
                            ? 'border-slate-700/80 bg-slate-800/50 text-slate-100 hover:border-sky-500/40 hover:bg-slate-800'
                            : 'border-slate-800 bg-slate-900/50 text-slate-400 hover:text-slate-200'
                      }`}
                    >
                      <span>{m.label}</span>
                      <span
                        className={`font-mono text-xs ${
                          active ? 'text-sky-200' : count > 0 ? 'text-slate-300' : 'text-slate-500'
                        }`}
                      >
                        {count}
                      </span>
                    </button>
                  );
                })}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800/80 pt-3.5">
                <div className="flex flex-wrap items-center gap-2">
                  {CATEGORY_TABS.map((ct) => (
                    <button
                      key={ct.key}
                      type="button"
                      onClick={() => setCategory(ct.key)}
                      className={`rounded-full border px-3.5 py-1 text-sm transition ${
                        category === ct.key
                          ? 'border-emerald-500/50 bg-emerald-500/15 font-medium text-emerald-200'
                          : 'border-slate-700/80 bg-slate-800/50 text-slate-200 hover:bg-slate-800'
                      }`}
                    >
                      {ct.label}
                    </button>
                  ))}
                </div>

                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <button
                    type="button"
                    onClick={() => setOnlyFree((v) => !v)}
                    className={`rounded-lg border px-3 py-1 transition ${
                      onlyFree
                        ? 'border-sky-400/50 bg-sky-500/15 text-sky-200'
                        : 'border-slate-700/80 text-slate-300 hover:text-slate-100'
                    }`}
                  >
                    仅免费
                  </button>
                  <button
                    type="button"
                    onClick={() => setOnlyNoCard((v) => !v)}
                    className={`rounded-lg border px-3 py-1 transition ${
                      onlyNoCard
                        ? 'border-emerald-400/50 bg-emerald-500/15 text-emerald-200'
                        : 'border-slate-700/80 text-slate-300 hover:text-slate-100'
                    }`}
                  >
                    免绑卡
                  </button>
                  <button
                    type="button"
                    onClick={() => setOnlyVerified((v) => !v)}
                    className={`rounded-lg border px-3 py-1 transition ${
                      onlyVerified
                        ? 'border-emerald-400/50 bg-emerald-500/15 text-emerald-200'
                        : 'border-slate-700/80 text-slate-300 hover:text-slate-100'
                    }`}
                  >
                    已核验
                  </button>
                  <button
                    type="button"
                    onClick={() => setOnlyBookmarked((v) => !v)}
                    className={`inline-flex items-center gap-1 rounded-lg border px-3 py-1 transition ${
                      onlyBookmarked
                        ? 'border-amber-400/50 bg-amber-500/15 text-amber-200'
                        : 'border-slate-700/80 text-slate-300 hover:text-slate-100'
                    }`}
                  >
                    <Bookmark className="h-3.5 w-3.5" />
                    收藏 ({bookmarks.length})
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowExpired((v) => !v)}
                    className={`rounded-lg border px-3 py-1 transition ${
                      showExpired
                        ? 'border-rose-400/50 bg-rose-500/15 text-rose-200'
                        : 'border-slate-700/80 text-slate-300 hover:text-slate-100'
                    }`}
                  >
                    {showExpired ? '返回活跃' : `已过期归档 (${expiredDealsCount})`}
                  </button>
                </div>
              </div>
            </section>

            {/* Deals List */}
            {(query.trim() || grade !== 'all' || category !== 'all' || modelFilter !== 'all' || onlyFree || onlyNoCard || onlyVerified || onlyBookmarked) && (
              <div className="mb-3.5 flex flex-wrap items-center justify-between gap-2 px-1 text-sm text-slate-300">
                <span>
                  当前筛选命中 <strong className="font-mono text-slate-200">{filteredDeals.length}</strong> 条
                  {modelFilter !== 'all' && (
                    <>
                      {' '}· 模型：<strong className="text-sky-300">{MODEL_FILTERS.find((m) => m.key === modelFilter)?.label}</strong>
                    </>
                  )}
                </span>
                <button
                  type="button"
                  onClick={() => {
                    setQuery('');
                    setGrade('all');
                    setCategory('all');
                    setModelFilter('all');
                    setOnlyFree(false);
                    setOnlyNoCard(false);
                    setOnlyVerified(false);
                    setOnlyBookmarked(false);
                  }}
                  className="text-sky-400 hover:underline"
                >
                  重置全部筛选
                </button>
              </div>
            )}

            {filteredDeals.length === 0 ? (
              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-12 text-center text-sm text-slate-400">
                没有匹配当前筛选条件的羊毛情报，试试放宽关键词或筛选开关。
              </div>
            ) : (
              <div className="grid gap-4 lg:grid-cols-2">
                {filteredDeals.map((deal) => (
                  <DealCardItem
                    key={deal.id}
                    deal={deal}
                    saved={bookmarkSet.has(deal.id)}
                    onToggleSave={toggleBookmark}
                  />
                ))}
              </div>
            )}
          </>
        )}

        {!loading && !error && tab === 'prices' && <PricePanel items={prices} />}
        {!loading && !error && tab === 'sources' && <SourcesPanel sources={meta?.sources ?? []} />}
      </main>

      <footer className="mx-auto mt-12 max-w-7xl px-4 text-center text-sm text-slate-400 sm:px-6">
        AI Deal Radar · 所有第三方活动与跨区订阅价格请以官方活动页实时条款为准，切勿上传敏感密钥或使用来路不明的黑卡。
      </footer>
    </div>
  );
}
