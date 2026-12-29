import React, { useState } from 'react';
import {
  AlertTriangle,
  Bookmark,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  ExternalLink,
  Layers,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import type { DealCard, GradeKey, VerifyStatus } from '../types';

const GRADE_STYLE: Record<GradeKey, string> = {
  S: 'bg-rose-500/15 text-rose-300 border-rose-500/40 ring-1 ring-rose-500/20',
  A: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
  B: 'bg-sky-500/15 text-sky-300 border-sky-500/40',
  C: 'bg-slate-700/40 text-slate-300 border-slate-600/50',
};

const VERIFY_META: Record<
  VerifyStatus,
  { label: string; className: string; icon: React.ReactNode }
> = {
  official_verified: {
    label: '已核验官网',
    className: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    icon: <CheckCircle2 className="h-3.5 w-3.5" />,
  },
  community_verified: {
    label: '多源交叉确认',
    className: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30',
    icon: <Layers className="h-3.5 w-3.5" />,
  },
  unverified: {
    label: '待核实',
    className: 'bg-slate-800 text-slate-400 border-slate-700',
    icon: <Clock className="h-3.5 w-3.5" />,
  },
  suspect: {
    label: '疑似失效/风险',
    className: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
    icon: <ShieldAlert className="h-3.5 w-3.5" />,
  },
};

function formatDateShort(iso: string): string {
  if (!iso) return '';
  return iso.slice(0, 10);
}

interface Props {
  deal: DealCard;
  saved: boolean;
  onToggleSave: (id: string) => void;
}

export const DealCardItem: React.FC<Props> = ({ deal, saved, onToggleSave }) => {
  const [expanded, setExpanded] = useState(false);
  const verify = VERIFY_META[deal.verify_status] ?? VERIFY_META.unverified;
  const targetUrl = deal.official_url || deal.primary_url;

  return (
    <article className="group rounded-2xl border border-slate-800/90 bg-slate-900/75 p-5 shadow-sm transition hover:border-slate-700 hover:bg-slate-900">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${GRADE_STYLE[deal.grade]}`}
          >
            {deal.grade} 级 · {deal.score}
          </span>
          <span
            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs ${verify.className}`}
          >
            {verify.icon}
            {verify.label}
          </span>
          <span className="rounded-full border border-slate-700/80 bg-slate-800/70 px-2.5 py-0.5 text-xs text-slate-300">
            {deal.category_label}
          </span>
          {deal.llm_processed && (
            <span className="inline-flex items-center gap-1 rounded-full bg-violet-500/10 px-2 py-0.5 text-[11px] text-violet-300">
              <Sparkles className="h-3 w-3" />
              AI核查
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          <span
            className={`rounded-lg px-2.5 py-1 font-mono text-xs font-semibold ${
              deal.is_free
                ? 'bg-emerald-500/15 text-emerald-300'
                : 'bg-amber-500/15 text-amber-300'
            }`}
          >
            {deal.cost_label}
          </span>
          <button
            type="button"
            onClick={() => onToggleSave(deal.id)}
            title={saved ? '取消收藏' : '收藏'}
            className={`rounded-lg border p-1.5 transition ${
              saved
                ? 'border-amber-400/50 bg-amber-500/15 text-amber-300'
                : 'border-slate-700/80 bg-slate-800/60 text-slate-400 hover:text-slate-200'
            }`}
          >
            <Bookmark className="h-4 w-4" fill={saved ? 'currentColor' : 'none'} />
          </button>
        </div>
      </div>

      <h3 className="mt-3 text-base font-semibold leading-snug text-slate-100 sm:text-lg">
        <a
          href={targetUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="transition hover:text-emerald-300"
        >
          {deal.title}
        </a>
      </h3>

      <p className="mt-1.5 text-sm leading-relaxed text-slate-300">{deal.summary}</p>

      {(deal.requirements.length > 0 || deal.deadline) && (
        <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
          {deal.requirements.map((req) => (
            <span
              key={req}
              className="rounded-md bg-slate-800 px-2 py-0.5 text-slate-300 ring-1 ring-slate-700/70"
            >
              {req}
            </span>
          ))}
          {deal.deadline && (
            <span className="inline-flex items-center gap-1 rounded-md bg-orange-500/10 px-2 py-0.5 text-orange-300 ring-1 ring-orange-500/20">
              <Clock className="h-3 w-3" />
              截止：{deal.deadline}
            </span>
          )}
          {deal.discount_pct != null && deal.discount_pct > 0 && (
            <span className="rounded-md bg-rose-500/15 px-2 py-0.5 font-mono text-rose-300">
              较美区省 {deal.discount_pct}%
            </span>
          )}
        </div>
      )}

      {deal.risks.length > 0 && (
        <div className="mt-3 flex items-start gap-2 rounded-xl border border-amber-500/20 bg-amber-500/5 px-3 py-2 text-xs text-amber-200/90">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
          <span>{deal.risks[0]}</span>
        </div>
      )}

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-800/80 pt-3">
        <div className="flex flex-wrap items-center gap-3 text-xs text-slate-400">
          <span className="inline-flex items-center gap-1">
            <Layers className="h-3.5 w-3.5" />
            {deal.source_count} 个来源
          </span>
          {deal.brand && <span>品牌：{deal.brand}</span>}
          <span>更新：{formatDateShort(deal.last_seen_at)}</span>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800"
          >
            {expanded ? '收起详情' : '步骤 / 证据'}
            {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          </button>
          <a
            href={targetUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400"
          >
            直达链接
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
        </div>
      </div>

      {expanded && (
        <div className="mt-4 space-y-3 rounded-xl border border-slate-800 bg-slate-950/70 p-4 text-xs text-slate-300">
          {deal.benefit && (
            <div>
              <div className="mb-1 font-semibold text-slate-200">核心权益</div>
              <p className="text-slate-300">{deal.benefit}</p>
            </div>
          )}

          {deal.claim_steps.length > 0 && (
            <div>
              <div className="mb-1 font-semibold text-slate-200">领取要点</div>
              <ol className="list-inside list-decimal space-y-1 text-slate-300">
                {deal.claim_steps.map((step, i) => (
                  <li key={i}>{step}</li>
                ))}
              </ol>
            </div>
          )}

          {deal.risks.length > 1 && (
            <div>
              <div className="mb-1 font-semibold text-amber-300">全部避坑提示</div>
              <ul className="list-inside list-disc space-y-1 text-amber-200/90">
                {deal.risks.map((risk, i) => (
                  <li key={i}>{risk}</li>
                ))}
              </ul>
            </div>
          )}

          {deal.verify_notes && (
            <div>
              <div className="mb-1 font-semibold text-slate-200">核验记录</div>
              <p className="text-slate-400">{deal.verify_notes}</p>
            </div>
          )}

          <div>
            <div className="mb-1 font-semibold text-slate-200">来源证据（{deal.sources.length}）</div>
            <ul className="space-y-1">
              {deal.sources.map((src, i) => (
                <li key={`${src.url}-${i}`} className="flex items-center justify-between gap-2">
                  <a
                    href={src.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="truncate text-sky-300 hover:underline"
                  >
                    [{src.source_name}] {src.title || src.url}
                  </a>
                  {src.published_at && (
                    <span className="shrink-0 font-mono text-[11px] text-slate-500">
                      {src.published_at.slice(0, 10)}
                    </span>
                  )}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </article>
  );
};
