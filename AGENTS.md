# AGENTS.md — daily-bits 项目约定

> 面向在本仓库工作的 AI/协作者。开始前先读本文件与 README.md。

## 一、项目定位
- 每天 3 条：行业知识（industry）/ 英语知识（english）/ 杂谈（other）各 1 条；手机优先，可打卡、看历史。
- 形态：纯静态前端（Vite + React + TS + Tailwind v4）→ GitHub Pages；GitHub Actions 每日抓取 → 提交 JSON → 构建部署。
- 线上：https://xiaokesu1.github.io/daily-bits/ ；仓库：https://github.com/xiaokesu1/daily-bits
- 个人/小范围使用：无账号、无后端、无数据库；打卡/已学只存浏览器 localStorage。

## 二、硬约束（禁止事项）
- 0 元：不租服务器、不买数据库、不用付费 API/大模型；不提交任何密钥/token/代理地址。
- 不引入数据库/后端服务；数据只存 `public/data/YYYY-MM-DD.json` + `public/data/index.json`。
- 内容只存标题、短摘要（≤200 字纯文本）、原文链接、来源、发布时间和短学习要点；不存全文、不整篇转载。
- 不建账号/登录/云同步；不要用 Cookie/埋点/第三方统计。
- 时区统一 `Asia/Shanghai`；定时 cron `0 22 * * *`（UTC，即北京次日 06:00）。
- 保留策略默认 `KEEP_DAYS=30`（`config/sources.yaml` → `settings.keep_days`）；每次正式抓取后清理超期 JSON 并确定性重建 `index.json`。
- 不提交 `node_modules/`、`dist/`、`.venv/`、`__pycache__/`、本地探针/临时文件；不要手改生成的数据文件（用 `scripts/fetch.py` 或 `--date` 重新生成）。
- 前端运行时零额外依赖（不引入 router/状态库/UI 库）；Python 依赖仅 `requests`、`feedparser`、`PyYAML`（版本见 `scripts/requirements.txt`），测试只用标准库 `unittest`；新增依赖需先征得同意。

## 三、架构与文件职责
- `.github/workflows/daily.yml`：cron + workflow_dispatch → Python 单测 → 抓取 → 有变化才提交 `public/data` → 构建 → 部署 Pages；`concurrency: daily-pages`（不取消进行中）；`permissions: contents:write / pages:write / id-token:write`。
- `config/sources.yaml`：全局设置 + 15 个数据源（插件化入口）；`config/fallback_words.txt`：英语兜底词表。
- `scripts/fetch.py`：CLI 编排（单源测试 / 日常生成 / `--dry-run` / `--date` / `--no-cleanup` / `--output-dir`）、选稿、去重、英语合成、幂等写入、保留清理、index 重建。
- `scripts/adapters/`：`base.py`（模型/清洗/截断/时间/HTTP）、`rss.py`（通用 RSS/Atom + `mw_wotd`）、`json_api.py`（`iciba`/`dictionaryapi`/`zhihu_daily`/`wikimedia_ontoday`）、`__init__.py`（适配器注册表）。
- `tests/test_fetch.py`：14 项零网络单测；任何逻辑改动都要跑。
- `src/`：hash 路由与三页（`pages/TodayPage|HistoryPage|MePage.tsx`）、`components/ItemCard.tsx`、`lib/{data,date,storage,categories,route}.ts`、`types.ts`。
- `public/data/`：唯一数据目录（构建时原样进入 `dist/data/`）。

## 四、数据源插件化规则
- 新增/更换源：优先只改 `config/sources.yaml`（`id/name/category/role/type/url/enabled/priority/timeout/language/adapter/notes`）；特殊字段映射才改适配器并在 `scripts/adapters/__init__.py` 注册。
- 适配器统一返回 `Candidate`（字段见 `scripts/adapters/base.py`）；摘要必须去 HTML、≤`summary_max_chars`（200），`content` 只放短要点；`url` 仅允许 http/https。
- 选稿：`industry`/`other` 取同分类 `enabled` 且 `role=item` 源按 `priority` 升序首个成功源的最新 1 条（源内按发布时间倒序）；`english` 由 `role=sentence` 与 `role=word` 各选 1 条合成 1 个 item（`extra.sentence` + `extra.word`）。
- 去重：当天内 URL（忽略 `utm_*`、fragment、末尾 `/`、域名大小写）与标题（去空白、小写）去重。
- 每类至少保留一个可用备用源；`enabled: false` 的可选源仍可用 `--source <id>` 测试；新增/禁用源需同步 README 源状态表并注明原因。
- 全部源失败：`fetch.py` 退出码 1 且不改任何文件（Actions 失败，线上保留旧数据；前端回退展示最近一天并提示）；部分成功：写入可用类别并退出 0。

## 五、幂等与提交规则
- 日文件：`items` 与已有文件深度相等则不重写（保留原 `generated_at`）；变化才原子写入。
- `index.json`：无时间戳字段，按日期倒序，内容不变不重写。
- Actions 只有 `git diff --cached --quiet` 非空才提交 `public/data`；无变化不产生空提交。工作流只有 schedule/workflow_dispatch 触发，GITHUB_TOKEN 的数据提交不会触发新运行。
- 提交信息：`chore(data): update daily data YYYY-MM-DD`（日期取 `index.json.latest_date`）。

## 六、常用命令（Windows PowerShell）
```powershell
# 前端
npm install; npm run dev; npm run build

# Python 环境
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r scripts\requirements.txt

# 抓取 / 测试
.\.venv\Scripts\python.exe scripts\fetch.py --dry-run
.\.venv\Scripts\python.exe scripts\fetch.py
.\.venv\Scripts\python.exe scripts\fetch.py --source tmtpost --dry-run
.\.venv\Scripts\python.exe scripts\fetch.py --date 2026-12-20 --dry-run
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

# 手动触发线上工作流（gh 已登录时）
gh workflow run daily.yml --repo xiaokesu1/daily-bits
gh run list --repo xiaokesu1/daily-bits --workflow daily.yml --limit 3
```

本机代理（可选，仅本地调试）：`$env:HTTPS_PROXY="http://127.0.0.1:7897"`。注意：`theconversation` 本机直连超时，需代理；`dictionaryapi` 经代理可能被 Cloudflare 403，需直连或 `NO_PROXY=api.dictionaryapi.dev`；Actions 无代理，不受此影响。不要把代理地址写进仓库。

## 七、修改与验收清单
- 修改前先读相关文件；最小改动，不顺手重写无关代码。
- 改清洗/截断/去重/选稿/保留/index/幂等：更新 `tests/test_fetch.py` 并跑 `python -m unittest discover -s tests -v` 全绿。
- 改前端：`npm run build` 通过；验证今日/历史/我的、回退/空/错误态，及 375px 无横向溢出；外链保持 `target="_blank" rel="noopener noreferrer"`。
- 改数据字段：同步 `src/types.ts`、`README.md`、`tests/` 与示例文件。
- 每次交付说明：改了哪些文件、如何验证、哪些未验证。
- 禁止把任何密钥、token、个人代理配置提交进仓库；Pages 的 Source 必须保持 **GitHub Actions**（不要改成 Deploy from a branch）。

## 八、已知边界
- 打卡/已学只在本机浏览器 localStorage（`dailybits:v1:checkins`、`dailybits:v1:read`），不跨设备。
- 只保留最近 `KEEP_DAYS=30` 天日文件（含今天共 30 天），更早自动删除。
- InfoQ RSS 无有效摘要（清洗后为空，仅标题+链接）；VOA 条目重复、BBC RSS 较大、知乎日报非官方/可能限流、维基可能 429 —— 这些可选源默认 disabled。
- 英文单词 `definition_zh` 仅当来源提供时才有（MW / Free Dictionary API 为英文释义）。
- GitHub Actions 定时任务可能有数分钟延迟；仓库 60 天无提交会暂停 schedule（每日数据提交通常保持活跃，被暂停时到 Actions 页 Enable）。
- 真实线上依赖公开仓库与 GitHub Pages 免费额度；不使用任何密钥。
