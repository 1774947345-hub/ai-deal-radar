import React from 'react';
import { Activity, CheckCircle2, XCircle } from 'lucide-react';
import type { SourceStatus } from '../types';
import { formatLocalDateTime } from '../utils/time';

interface Props {
  sources: SourceStatus[];
}

export const SourcesPanel: React.FC<Props> = ({ sources }) => {
  if (sources.length === 0) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-10 text-center text-sm text-slate-400">
        暂无采集源运行记录。
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/75">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-5 py-3.5">
        <div className="flex items-center gap-2 text-base font-semibold text-slate-100">
          <Activity className="h-5 w-5 text-emerald-400" />
          信息源运行健康状态
        </div>
        <span className="text-sm text-slate-300">单源失败自动降级跳过，不拖垮整轮任务</span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-950/60 text-slate-300">
            <tr>
              <th className="px-5 py-3.5 font-medium">状态</th>
              <th className="px-5 py-3.5 font-medium">信息源</th>
              <th className="px-5 py-3.5 font-medium">类型</th>
              <th className="px-5 py-3.5 font-medium">抓取条数</th>
              <th className="px-5 py-3.5 font-medium">耗时</th>
              <th className="px-5 py-3.5 font-medium">备注 / 错误</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/80">
            {sources.map((s) => (
              <tr key={s.source_id} className="hover:bg-slate-800/30">
                <td className="px-5 py-3.5">
                  {s.ok ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2.5 py-1 text-xs font-medium text-emerald-300">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      正常
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 rounded-full bg-rose-500/15 px-2.5 py-1 text-xs font-medium text-rose-300">
                      <XCircle className="h-3.5 w-3.5" />
                      降级跳过
                    </span>
                  )}
                </td>
                <td className="px-5 py-3.5 font-medium text-slate-100">{s.source_name}</td>
                <td className="px-5 py-3.5 font-mono text-slate-300">{s.source_type}</td>
                <td className="px-5 py-3.5 font-mono text-slate-100">{s.items_count}</td>
                <td className="px-5 py-3.5 font-mono text-slate-300">{s.duration_ms} ms</td>
                <td className="max-w-xs truncate px-5 py-3.5 text-slate-300" title={s.error || ''}>
                  {s.error || `检测于 ${formatLocalDateTime(s.checked_at)}`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
