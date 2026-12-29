import type { DealCard } from './types';

export interface ModelFilterOption {
  key: string;
  label: string;
  group: 'global' | 'cn' | 'infra';
  aliases: string[];
}

export const MODEL_FILTERS: ModelFilterOption[] = [
  // 国外主流模型 / 编程工具
  {
    key: 'gemini',
    label: 'Gemini',
    group: 'global',
    aliases: ['gemini', 'google ai', 'google one', 'vertex ai', 'ai studio', 'jio'],
  },
  {
    key: 'chatgpt',
    label: 'ChatGPT / OpenAI',
    group: 'global',
    aliases: ['chatgpt', 'openai', 'gpt-4', 'gpt-5', 'gpt4', 'gpt5', 'gpt ', 'codex', 'sora'],
  },
  {
    key: 'claude',
    label: 'Claude',
    group: 'global',
    aliases: ['claude', 'anthropic', 'sonnet', 'opus', 'haiku'],
  },
  {
    key: 'grok',
    label: 'Grok',
    group: 'global',
    aliases: ['grok', 'xai', 'x.ai'],
  },
  {
    key: 'cursor',
    label: 'Cursor',
    group: 'global',
    aliases: ['cursor'],
  },
  {
    key: 'kiro',
    label: 'Kiro',
    group: 'global',
    aliases: ['kiro'],
  },
  {
    key: 'copilot',
    label: 'Copilot',
    group: 'global',
    aliases: ['copilot'],
  },

  // 国内主流模型 / 产品 / 云平台
  {
    key: 'deepseek',
    label: 'DeepSeek',
    group: 'cn',
    aliases: ['deepseek', 'deep seek'],
  },
  {
    key: 'qwen',
    label: '千问 / Qwen',
    group: 'cn',
    aliases: ['qwen', '千问', '通义'],
  },
  {
    key: 'doubao',
    label: '豆包 / 火山',
    group: 'cn',
    aliases: ['豆包', 'doubao', '火山', 'volcengine', 'ark '],
  },
  {
    key: 'kimi',
    label: 'Kimi',
    group: 'cn',
    aliases: ['kimi', 'moonshot', '月之暗面'],
  },
  {
    key: 'glm',
    label: 'GLM / 智谱',
    group: 'cn',
    aliases: ['glm', '智谱', 'zhipu', 'chatglm'],
  },
  {
    key: 'minimax',
    label: 'MiniMax',
    group: 'cn',
    aliases: ['minimax'],
  },
  {
    key: 'workbuddy',
    label: 'WorkBuddy',
    group: 'cn',
    aliases: ['workbuddy', 'work buddy'],
  },
  {
    key: 'aliyun',
    label: '阿里云 / 魔搭',
    group: 'cn',
    aliases: ['阿里云', '百炼', 'aliyun', '云工开物', 'modelscope', '魔搭'],
  },
  {
    key: 'tencent',
    label: '腾讯 / 混元',
    group: 'cn',
    aliases: ['腾讯云', '混元', 'hunyuan'],
  },

  // 聚合 API / 算力平台
  {
    key: 'openrouter',
    label: 'OpenRouter',
    group: 'infra',
    aliases: ['openrouter'],
  },
  {
    key: 'siliconflow',
    label: '硅基流动',
    group: 'infra',
    aliases: ['硅基流动', 'siliconflow'],
  },
];

function dealTextBlob(deal: DealCard): string {
  return [
    deal.title,
    deal.summary,
    deal.brand,
    deal.benefit,
    deal.tags.join(' '),
    deal.requirements.join(' '),
  ]
    .join(' ')
    .toLowerCase();
}

export function dealMatchesModel(deal: DealCard, modelKey: string): boolean {
  if (modelKey === 'all') return true;
  const option = MODEL_FILTERS.find((m) => m.key === modelKey);
  if (!option) return true;
  const blob = dealTextBlob(deal);
  return option.aliases.some((alias) => blob.includes(alias));
}

export function countDealsByModel(deals: DealCard[]): Record<string, number> {
  const counts: Record<string, number> = {};
  for (const option of MODEL_FILTERS) {
    counts[option.key] = 0;
  }
  for (const deal of deals) {
    const blob = dealTextBlob(deal);
    for (const option of MODEL_FILTERS) {
      if (option.aliases.some((alias) => blob.includes(alias))) {
        counts[option.key] += 1;
      }
    }
  }
  return counts;
}
