# 每天学一点（daily-bits）

每天 3 条内容：行业知识（Doris 数仓）1 条、英语知识 1 条、杂谈 1 条；手机优先，可打卡、看历史。

- 线上站点：https://xiaokesu1.github.io/daily-bits/
- 仓库：https://github.com/xiaokesu1/daily-bits
- 状态：基础 5 步 + 定稿数据源改造已完成；抓取、提交、构建、部署由 GitHub Actions 每日自动执行。
- 硬约束：0 元（不租服务器、不买数据库、不用付费 API/大模型、不提交任何密钥）、纯静态、无登录、无数据库。

## 架构

```text
GitHub Actions: .github/workflows/daily.yml
  cron "0 22 * * *" (UTC = 北京次日 06:00) / 手动 workflow_dispatch
    ├─ python -m unittest discover -s tests -v        # 21 项零网络单测
    ├─ python scripts/fetch.py                        # 定稿选稿 + 去重 + 写入 + 清理 + index + seen
    │    ├─ config/sources.yaml                       # 定稿 10 源（插件化）
    │    ├─ state/seen.json                           # 行业已读记录（300 条 / 180 天）
    │    ├─ scripts/adapters/{base,rss,json_api}.py   # 通用 RSS/JSON + 专项适配器
    │    └─ public/data/YYYY-MM-DD.json + index.json  # 默认保留最近 30 天
    ├─ 仅当 public/data 或 state 有变化才 git commit + push（无空提交）
    └─ npm ci && npm run build → upload dist → GitHub Pages

浏览器（Vite + React + TypeScript + Tailwind v4，Hash 路由）
  └─ 读取 ./data/index.json 与 ./data/YYYY-MM-DD.json；打卡/已学写 localStorage
```

## 目录结构

```text
daily-bits/
├─ .github/workflows/daily.yml   # 单测 → 抓取 → 按需提交(data+state) → 构建 → 部署 Pages
├─ AGENTS.md                     # 仓库约定、命令、禁止事项
├─ config/
│  ├─ sources.yaml               # 全局设置 + 定稿 10 源（data/english/other 三组）
│  └─ fallback_words.txt         # 保留：旧 dictionaryapi 适配器词表（默认清单未使用）
├─ state/seen.json               # 行业已选记录（运行时生成并提交）
├─ scripts/
│  ├─ fetch.py                   # CLI：单源测试 / 日常生成 / --dry-run / --date / --no-cleanup / --output-dir / --state-dir
│  ├─ requirements.txt           # requests==2.34.2 / feedparser==6.0.14 / PyYAML==6.0.5
│  └─ adapters/
│     ├─ __init__.py             # 适配器注册表
│     ├─ base.py                 # Candidate/Settings/Source/Context、清洗、截断、日期/URL、HTTP
│     ├─ rss.py                  # 通用 RSS/Atom、mw_wotd、doris_releases(rc 过滤)、newsinlevels(level2+短文清洗)
│     └─ json_api.py             # selectdb_blog、iciba、zhihu_daily；保留 dictionaryapi、wikimedia_ontoday
├─ tests/test_fetch.py           # 21 项单测（标准库 unittest，零网络）
├─ public/data/                  # 日 JSON + index.json（构建时原样进 dist/data/）
├─ src/
│  ├─ main.tsx / App.tsx         # 入口、hash 路由（#/today、#/history、#/me）、底部导航
│  ├─ pages/{TodayPage,HistoryPage,MePage}.tsx
│  ├─ components/ItemCard.tsx    # 含英语卡：句子/单词/分级短文（extra.article）与已学切换
│  ├─ lib/{categories,data,date,route,storage}.ts
│  ├─ types.ts
│  └─ index.css
├─ index.html / package.json / package-lock.json / vite.config.ts / tsconfig.json
└─ README.md
```

## 本地命令

```powershell
# 前端（Node >= 20，实测 Node 24）
npm install
npm run dev
npm run build
npm run preview

# Python 抓取脚本（Python 3.11+）
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r scripts\requirements.txt

# 单源测试（含 enabled 源，不写文件）
.\.venv\Scripts\python.exe scripts\fetch.py --source selectdb_blog --dry-run
# 预览今日选稿（不写文件/不写 seen；stdout 输出日 JSON，日志在 stderr）
.\.venv\Scripts\python.exe scripts\fetch.py --dry-run
# 正式生成：写入 public/data/YYYY-MM-DD.json + 重建 index.json + 清理超期 + 更新 state/seen.json
.\.venv\Scripts\python.exe scripts\fetch.py
# 补数/测试（保留清理与 seen 过期按真实上海今天；旧日期补数建议 --no-cleanup）
.\.venv\Scripts\python.exe scripts\fetch.py --date 2026-12-20 --no-cleanup
# 单元测试（21 项，零网络依赖）
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

本机可选代理：`$env:HTTPS_PROXY="http://127.0.0.1:7897"`（`HTTP_PROXY` 同步）。当前定稿 10 源在本机直连均可达，一般无需代理。不要把代理地址、账号、token 或任何密钥写入仓库。

## 数据源（定稿，插件化）

- 所有源定义在 `config/sources.yaml`；通用字段：`id / name / category / role / type / adapter / group / url / enabled / priority / timeout(15s) / language / notes`。
- 新增/更换源通常只改 YAML；特殊字段映射才写适配器并在 `scripts/adapters/__init__.py` 注册；前端不感知。
- 旧默认源（tmtpost/qbitai/199it/mittr/infoq/VOA/BBC/The Conversation/dictionaryapi/wikimedia）已从清单移除；对应通用与适配器代码保留，需要时可加回 YAML。

| 分类 | id | 源 | 角色 | adapter/group | 优先级 | 超时 | 说明 |
|---|---|---|---|---|---|---|---|
| 行业 | selectdb_blog | SelectDB 博客 JSON：`/site/blogs/list?page=1&pageSize=20` | item | `selectdb_blog` | 10 | 15s | D1；链接 `https://www.selectdb.com/blog/<url_path>`；日期 `YYYY/MM/DD`；categories 含 技术分享/用户案例 优先，产品动态/新闻动态 最后兜底 |
| 行业 | doris_blog | Apache Doris Blog RSS | item | `rss` | 20 | 15s | D2；英文博客 |
| 行业 | doris_releases | Apache Doris GitHub Releases Atom | item | `doris_releases` | 30 | 15s | D3；跳过标题含 `rc` 编号的预发布（如 `4.1.6-rc02`） |
| 英语 | newsinlevels | News in Levels RSS | article | `newsinlevels` | 10 | 15s | E1；同故事 level 1/2/3 去重只取 level 2；去掉日期行、Difficult words、Level 3 提示、WordPress 推广尾；正文存 `extra.article.text`（上限 1200 字，保留段落） |
| 英语 | iciba | 金山词霸每日一句 JSON | sentence | `iciba` | 10 | 15s | E2；content/note/tts/picture |
| 英语 | mw_wotd | Merriam-Webster Word of the Day RSS | word | `mw_wotd` | 10 | 15s | E3；单词/音标/词性/释义/例句/音频 |
| 杂谈 | sspai | 少数派 RSS | item | `rss` / group=`rotate` | 10 | 15s | M1；与 M2 隔天轮换 |
| 杂谈 | smithsonian | Smithsonian Magazine RSS | item | `rss` / group=`rotate` | 20 | 15s | M2；与 M1 隔天轮换 |
| 杂谈 | ifanr | 爱范儿 RSS | item | `rss` / group=`fallback` | 30 | 15s | M3；轮换源失败时兜底 |
| 杂谈 | zhihu_daily | 知乎日报 JSON | item | `zhihu_daily` / group=`fallback` | 40 | 15s | M4；M3 失败时兜底（非官方接口可能限流） |

本机逐源实测（2026-12-21，直连）：10/10 通过——D1 返回 20 条；D2/D3 正常（D3 rc 过滤后 2 条正式版）；E1 归并后 3 个 level 2 故事（短文 755 字，Difficult words/推广尾已去）；E2/E3/M1–M4 字段完整；摘要均 ≤200 字、已去 HTML。

GitHub Actions 实跑（2026-12-21，run `50777338197`）：Actions 海外直连选中 `selectdb_blog / smithsonian / iciba / mw_wotd / newsinlevels` 全部成功；D2/D3、ifanr、zhihu_daily 按优先级/轮换未触发，作为备用保留。

## 选稿与写入规则

- **行业（D1 → D2 → D3，seen 优先未读）**：
  1. 按优先级遍历：D1 中 tags 不含「产品动态/新闻动态」的最新未读候选 → D2 最新未读 → D3 最新未读（`doris_releases` 已过滤 rc）→ 若都无，才用 D1 中「产品动态/新闻动态」的最新未读；
  2. `state/seen.json` 记录已选行业条目（key 为规范化 URL，含 source_id/date/title）；选稿跳过 `date != 目标日期` 的 seen 项，因此不要求当天发布；同一天已选项仍可再次命中（同日重跑幂等，不换稿）；
  3. 全部候选都已读时复用最新一条并记日志 `REUSE`；seen 保留上限 300 条 / 180 天；每次正式运行更新并随数据提交。
- **英语（E2 每日一句 + E3 每日单词 + E1 分级短文）**：
  - 三块分别取最新 1 条，合成一个英语 item：`extra.sentence` + `extra.word` + `extra.article`；`content` 为「每日一句 + 每日单词 + 分级短文」；
  - 任一块失败只缺该块并记日志（E1 失败仅跳过短文；E2 失败标题/摘要退回单词或短文），三块全失败才无英语 item；
  - E1 只取 level 2，同一故事标题去重；短文正文清理后上限 `settings.article_max_chars=1200`（保留段落换行），卡片展示短文标题/正文/原文链接。
- **杂谈（M1/M2 隔天轮换，M3/M4 兜底）**：
  - `group=rotate` 的源按优先级排序，用目标日期序数 `date.toordinal() % 2` 选定当日源（0→少数派、1→Smithsonian；如 2026-12-21 轮到 Smithsonian，12-22 轮到少数派）；
  - 当日源失败/无可用候选 → M3 爱范儿 → M4 知乎日报；未选中的轮换源不会被请求。
- **通用**：每源 timeout=15s、失败记日志并降级到下一个源；单源失败不影响其他类别；摘要去 HTML 截断 200 字；当天内按 URL（忽略 `utm_*`、fragment、末尾 `/`、域名大小写）与标题去重；只存标题+摘要+链接+来源+发布时间+短要点/短文，不存全文、不调用付费 API。
- **全失败**：退出码 1，不写日文件/seen、不动 index、不执行清理（Actions 失败、不部署，线上保留上一版）；前端展示最近一天并提示。
- **幂等**：日文件 `items` 相同不重写（保留原 `generated_at`）；`index.json` 无时间戳字段、内容不变不重写；`seen.json` 内容不变不重写（保留原 `updated_at`）→ 同日重跑零 diff。

## 数据格式

- `public/data/YYYY-MM-DD.json`：`schema_version`、`date`、`generated_at`、`items[]`；item 含 `id/category/title/summary/content/url/source/published_at/language/tags/extra`。
- 英语 `extra` 结构（示例节选）：

```json
{
  "sentence": { "en": "The longest night of the year is already turning.", "zh": "一年中最长的夜，已经开始转向白天。", "tts_url": "https://...mp3", "picture": "https://...png" },
  "word": { "word": "propitiate", "phonetic": "\\proh-PISH-ee-ayt\\", "part_of_speech": "verb", "definition_en": "...", "example_en": "...", "audio_url": "https://...mp3", "source_url": "https://www.merriam-webster.com/word-of-the-day/propitiate-2026-12-21" },
  "article": { "level": 2, "title": "Diana’s black dress sells for millions of dollars", "text": "第一段…\n\n第二段…\n\n第三段…", "url": "https://www.newsinlevels.com/products/dianas-black-dress-sells-for-millions-of-dollars-level-2/" }
}
```

- `public/data/index.json`：`schema_version`、`latest_date`、`days[{date, categories, titles}]`，按日期倒序，无时间戳。
- `state/seen.json`：`schema_version`、`updated_at`（仅内容变化时更新）、`items{ "<规范化URL>": {source_id, category, date, title} }`，按 key 排序、上限 300 条 / 180 天。
- 约束：`summary` 纯文本 ≤200 字；`extra.article.text` ≤1200 字（分级短文，保留段落）；`url` 仅 http/https；不存文章全文。

## 前端功能与状态

- 今日（`#/today`）：3 张卡片；英语卡依次展示 每日一句（听句子发音）、每日单词（音标/词性/释义/例句/听发音/单词详情）、分级短文（`分级短文 · Level 2`、标题、分段正文、查看原文）；每卡「标记已学」，底部「完成今日打卡」（可撤销），显示已学进度与连续天数；外链均 `target="_blank" rel="noopener noreferrer"`。
- 历史（`#/history`）：读 `index.json` 列出有数据的日期（最多 30 天，含日期/三栏标题/今天/已打卡标记），点开加载当天 3 张卡片（只读，显示已学标记）。
- 我的（`#/me`）：连续打卡、累计打卡、近 30 天日历（周一对齐，今天描边、已打卡填充）。
- 状态：loading 骨架、空数据、加载失败（含重试）均不白屏；今日文件缺失或加载失败时回退最近一天并显示黄色提示。
- localStorage：`dailybits:v1:checkins`、`dailybits:v1:read`；按日期记录，不跨设备。
- 时区：前端 `Intl` 的 `Asia/Shanghai`；后端 Python 固定 UTC+8（无夏令时）。

## 自动化与部署

- 触发：`schedule: cron "0 22 * * *"`（UTC 22:00 = 北京次日 06:00）+ `workflow_dispatch`；无 `push` 触发。
- 权限：`contents: write`、`pages: write`、`id-token: write`；`concurrency: daily-pages` 不取消进行中。
- 步骤：Checkout → Setup Python 3.12（pip 缓存）→ 安装依赖 → 21 项单测 → `python scripts/fetch.py` → 仅 `public/data` 或 `state` 有变化才 commit（`chore(data): update daily data YYYY-MM-DD`）并 push → Setup Node 24 → `npm ci` → `npm run build` → Configure Pages → Upload artifact → Deploy Pages。
- 无空提交/死循环：GITHUB_TOKEN 的提交不触发新运行；数据/seen 不变时跳过提交；全失败则任务失败不部署。
- 无需任何 Secrets。

一次性网页设置（已完成；换账号/重建仓库时照做）：

1. 新建 **public** 仓库（如 `daily-bits`），推送本仓库代码到 `main`；
2. Settings → Pages → Build and deployment → Source 选 **GitHub Actions**（不要选 Deploy from a branch）；
3. Settings → Actions → General → Workflow permissions 确认允许 **Read and write**；
4. Actions 页点 `daily` → **Run workflow** 手动触发一次；若出现 `github-pages` 环境审批则 Approve；
5. 打开 `https://<用户名>.github.io/<仓库名>/` 验证（首次约 1–2 分钟）；
6. 无需 Secrets；schedule 只在默认分支生效；仓库 60 天无提交会暂停 schedule（每日数据提交通常保持活跃）。

手动触发命令（本机 `gh` 已登录时）：

```powershell
gh workflow run daily.yml --repo xiaokesu1/daily-bits
gh run list --repo xiaokesu1/daily-bits --workflow daily.yml --limit 3
gh run view <run-id> --repo xiaokesu1/daily-bits --log
```

### 验收记录（2026-12-21）

- 本地：`unittest` 21/21；10 源 `--source` 逐源 PASS；本地正式运行选中 `selectdb_blog(用户案例) / smithsonian(轮换) / iciba + mw_wotd + newsinlevels`，同日重跑日文件/index/seen 三文件哈希均不变；前端构建通过；E2E 16/16（短文区块、去 Difficult words、已学/打卡持久化、历史、我的、外链、375px 无溢出、回退场景、无 JS 错误）。
- Actions 新代码首跑 `50777338197`（head `088e522`）：成功。21 项单测通过；选源 `selectdb_blog [preferred] / smithsonian (rotate 1/2) / iciba + mw_wotd + newsinlevels` 全部成功；日数据与 `state/seen.json` 有变化 → 自动提交 `240d893 chore(data): update daily data 2026-12-21` 并推送；构建部署成功。
- Actions 同日重跑 `50777631059`（head `240d893`）：成功。同日 seen 不视为已读，仍选同一 SelectDB 文章；日志 `unchanged (skipped)` / `[seen] unchanged` / `No data changes to commit`；远端 `main` 仍为 `240d893`（无空提交、无死循环）；构建部署成功。
- 线上校验（无头 Chrome，375px）：`https://xiaokesu1.github.io/daily-bits/` 返回 200；线上日 JSON 与远端 `240d893` 完全一致；3 卡正常（SelectDB 用户案例 / 英语句+词+分级短文 / Smithsonian），短文区显示 `分级短文 · Level 2` 且无 Difficult words；历史展开、我的统计与日历正常；无 JS 报错、无横向溢出。

## 数据保留策略（默认 KEEP_DAYS=30）

- 配置：`config/sources.yaml` → `settings.keep_days: 30`。
- 每次正式运行后：按真实 `Asia/Shanghai` 今天计算 `cutoff = 今天 - (KEEP_DAYS - 1)`，删除 `public/data/` 下文件名日期早于 `cutoff` 的 `YYYY-MM-DD.json`（含 cutoff 当天，共保留 30 天）。
- 只针对 `YYYY-MM-DD.json`；`index.json`、其他文件不动；随后用剩余日文件重建 `index.json`（`latest_date` + `days` 倒序）。
- `--dry-run` 不写不删；`--no-cleanup` 跳过清理（补数旧日期时建议加）。
- `state/seen.json` 独立保留 180 天 / 300 条，超出自动裁剪。

## 测试与验证

- Python：`.\.venv\Scripts\python.exe -m unittest discover -s tests -v`（21 项：清洗/截断/URL/日期含 `YYYY/MM/DD`/去重/SelectDB 映射/rc 过滤/News in Levels 标题与短文清洗/D1 兜底顺序/seen 跳过与复用/英语三块合成与降级/杂谈轮换与兜底/幂等/保留边界/index/失败不动文件/配置）。
- 前端：`npm run build`（TS 严格检查 + Vite 构建）。
- 修改后：本地 `fetch.py --dry-run` 看选源；`npm run build` 后可按需做无头浏览器检查；推送后在 Actions 手动触发一次并核对日志与线上。

## 禁止事项（硬约束）

- 不租服务器、不买数据库、不用付费 API/大模型；不提交任何密钥、token、账号或代理配置。
- 不引入数据库/后端服务/账号登录/第三方统计；数据只放 `public/data/`（状态放 `state/`），打卡只放 localStorage。
- 不存文章全文、不整篇转载；只保留标题、短摘要、原文链接、来源、发布时间与短要点（News in Levels Level 2 分级短文经定稿允许，去 Difficult words，≤1200 字）。
- 不把 Pages Source 改为 Deploy from a branch；不手改生成的日 JSON（用 `scripts/fetch.py` 重新生成）。
- 不在工作流里引入 `push` 触发 + 自动提交的组合（避免空提交/死循环）。

## 已知限制

- 打卡/已学只存在当前浏览器 localStorage，不跨设备；清理浏览器数据会丢失。
- 只保留最近 30 天数据；历史列表最多展示 30 天。
- 英文单词 `definition_zh` 在 MW/Free Dictionary API 下为 `null`（只有英文释义）；释义站提供中文时才会有。
- 英文数据源 E2/E3 无同类备用源（定稿即 E1+E2+E3）；单块失败按降级策略保留其余块。
- 知乎日报为非官方接口可能限流（仅杂谈末位兜底）；News in Levels 只取 level 2，若 feed 只给出某故事 level 1 会跳过该故事。
- D1 只取 API 第 1 页（20 条，约覆盖数月）；seen 用尽后会复用最新一条并记日志。
- GitHub Actions 定时触发可能有数分钟延迟；实际 cron 自动触发需等北京时间次日 06:00 左右观察验证。
- 仅面向个人/小范围使用，公网可访问且数据公开；不要写入任何私密内容。
