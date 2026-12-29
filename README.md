# AI Deal Radar · AI 羊毛与低价情报获取器

聚合国内外 **AI 免费福利 / 学生认证 / 每日签到积分 / 跨区低价订阅 / 免费 API 与算力** 的轻量级情报引擎，支持：
- 多源采集（结构化 GitHub 羊毛源 + `PriceAI` 48 国比价 + 社区 RSS + YouTube RSS/字幕）
- 规则预过滤 + 跨源语义去重（保留多源证据链）
- 统一 OpenAI 兼容大模型精加工（软文过滤、避坑风险提取、S–C 分级评分）
- 高价值（S/A）条目直抓官网校验存活状态（可选 Tavily / Brave 搜索 API 核查）
- 飞书机器人交互卡片分级推送（S 级立即推、A/B 级每日日报汇总）
- 零成本静态看板（Vite + React + TypeScript + Tailwind，直接部署 GitHub Pages / Vercel）

## 目录结构

```text
├── config/
│   ├── sources.yaml      # 信息源清单（比价站 / GitHub 雷达 / 社区 RSS / YouTube）
│   ├── rules.yaml        # 关键词、黑名单、品类规则、评分阈值与价格异动阈值
│   └── .env.example      # 环境变量模板（全部可选）
├── engine/
│   ├── collectors/       # 插件化采集器（github_feeds / price_sites / rss / youtube）
│   ├── pipeline/         # prefilter -> dedupe -> llm_extract -> verify -> runner
│   ├── notifiers/        # 插件化通知器（feishu，预留 tg/bark/webhook）
│   ├── storage/          # SQLite 状态与价格历史 + 静态 JSON 导出
│   └── cli.py            # run / collect / digest / export
├── web/                  # Vite + React + Tailwind 静态看板
├── data/                 # 导出的 deals.json / meta.json / price_history.json
├── tests/                # pytest 单元测试
└── .github/workflows/    # 定时采集推送 + 自动部署 GitHub Pages
```

## 快速开始

### 1. 配置环境变量（全部可选）
复制 `config/.env.example` 为 `.env`：
- 不填任何 Key 也可以完整跑通 **规则采集 + 去重 + 导出 JSON + 看板展示**（dry-run）。
- 填入 `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` 开启 AI 精加工与软文过滤（兼容 Gemini / DeepSeek / 硅基流动 / OpenRouter 等）。
- 填入 `FEISHU_WEBHOOK_URL`（及可选 `FEISHU_WEBHOOK_SECRET`）开启飞书交互卡片推送。
- 填入 `SEARCH_PROVIDER=tavily` 或 `brave` 及对应 Key，强化高价值条目的联网核实。

### 2. 本地运行采集引擎

**方式 A：Python 3.11+**
```bash
pip install -r requirements.txt
python -m engine.cli collect --dry-run   # 仅采集并导出 JSON
python -m engine.cli run                 # 采集 + AI 核查 + S级飞书即时推送
python -m engine.cli digest              # 发送 A/B 级飞书日报
```

**方式 B：Docker Compose**
```bash
docker compose up --build
```

### 3. 本地预览看板
```bash
cd web
npm install
npm run dev
```

### 4. GitHub Actions 零成本托管
1. 将本仓库推到你的 GitHub（公开或私有均可）。
2. 在 `Settings -> Secrets and variables -> Actions` 添加对应 Secrets（`LLM_BASE_URL` / `LLM_API_KEY` / `FEISHU_WEBHOOK_URL` 等）。
3. 在 `Settings -> Pages` 将 Build source 设为 `GitHub Actions`。
4. 工作流会每 2 小时自动巡查并更新看板与 S 级告警，北京时间 09:00 与 21:00 推送 A/B 级飞书日报。

## 常见注意事项
- `Linux.do` 等站点存在 Cloudflare 防护，在 GitHub Actions 机房 IP 下可能触发 403，已做单源失败降级，不影响其他源；如需稳定采集可在 `config/sources.yaml` 中替换为自建 RSSHub / 代理地址，或本地运行。
- YouTube 字幕在数据中心 IP 可能受限流，引擎会自动回退为「视频标题 + 简介」。
- 添加 YouTube 频道只需在 `config/sources.yaml` 的 `youtube_channels` 中填入真实 `channel_id`（`UC...`）并将 `enabled` 改为 `true`。
