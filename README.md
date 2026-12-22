# 每天学一点（daily-bits）

每天 3 类内容：行业知识（Doris 数仓）、英语知识、杂谈；**每类每天最多 3 条推荐，可「换一条」切换**；支持**收藏**、打卡、历史；手机优先。

- 线上站点：https://xiaokesu1.github.io/daily-bits/
- 仓库：https://github.com/xiaokesu1/daily-bits
- 状态：定稿数据源 + 多推荐切换 + 收藏与收藏页已完成；抓取、提交、构建、部署由 GitHub Actions 每日自动执行。
- 硬约束：0 元（不租服务器、不买数据库、不用付费 API/大模型、不提交任何密钥）、纯静态、无登录、无数据库。

## 架构

```text
GitHub Actions: .github/workflows/daily.yml
  cron "17 22 * * *" 主 + "43 23 * * *" / "11 1 * * *" 备用 (UTC = 北京次日 06:17 / 07:43 / 09:11) / 手动 workflow_dispatch
    ├─ python -m unittest discover -s tests -v        # 21 项零网络单测
    ├─ python scripts/fetch.py                        # 每类最多 3 条推荐 + 去重 + 写入 + 清理 + index + seen
    │    ├─ config/sources.yaml                       # 定稿 10 源（插件化）+ recommendations_per_category: 3
    │    ├─ state/seen.json                           # 行业已读记录（300 条 / 180 天，每次记录当天所选 3 条）
    │    ├─ scripts/adapters/{base,rss,json_api}.py   # 通用 RSS/JSON + 专项适配器
    │    └─ public/data/YYYY-MM-DD.json + index.json  # 每天最多 9 条（3 类 × 3 条），保留最近 30 天
    ├─ 仅当 public/data 或 state 有变化才 git commit + push（无空提交）
    └─ npm ci && npm run build → upload dist → GitHub Pages

浏览器（Vite + React + TypeScript + Tailwind v4，Hash 路由，4 个标签页：今日/历史/收藏/我的）
  └─ 读取 ./data/index.json 与 ./data/YYYY-MM-DD.json；
     localStorage：checkins（打卡）、learned（按条目已学）、favorites（收藏快照）、view（推荐切换位置）
```

## 目录结构

```text
daily-bits/
├─ .github/workflows/daily.yml   # 单测 → 抓取 → 按需提交(data+state) → 构建 → 部署 Pages
├─ AGENTS.md                     # 仓库约定、命令、禁止事项
├─ config/
│  ├─ sources.yaml               # 全局设置 + 定稿 10 源（industry/english/other）
│  └─ fallback_words.txt         # 保留：旧 dictionaryapi 适配器词表（默认清单未使用）
├─ state/seen.json               # 行业已选记录（运行时生成并提交）
├─ scripts/
│  ├─ fetch.py                   # CLI：多推荐选稿 / --source / --dry-run / --date / --no-cleanup / --output-dir / --state-dir
│  ├─ requirements.txt           # requests==2.34.2 / feedparser==6.0.14 / PyYAML==6.0.5
│  └─ adapters/
│     ├─ __init__.py             # 适配器注册表
│     ├─ base.py                 # Candidate/Settings/Source/Context、清洗、截断、日期/URL、HTTP
│     ├─ rss.py                  # 通用 RSS/Atom、mw_wotd、doris_releases(rc 过滤)、newsinlevels(level2+短文清洗)
│     └─ json_api.py             # selectdb_blog、iciba、zhihu_daily；保留 dictionaryapi、wikimedia_ontoday
├─ tests/test_fetch.py           # 21 项单测（标准库 unittest，零网络；覆盖多推荐）
├─ public/data/                  # 日 JSON（最多 9 条）+ index.json（构建时原样进 dist/data/）
├─ src/
│  ├─ main.tsx / App.tsx         # 入口、hash 路由（#/today、#/history、#/favorites、#/me）、底部 4 标签
│  ├─ pages/
│  │  ├─ TodayPage.tsx           # 3 类卡片、推荐切换（推荐 n/3 + 换一条）、按条目已学、收藏、打卡
│  │  ├─ HistoryPage.tsx         # 历史列表 → 展开当天全部推荐条目（只读已学、可收藏）
│  │  ├─ FavoritesPage.tsx       # 收藏页（倒序、取消收藏、空态）
│  │  └─ MePage.tsx              # 连续/累计打卡、近 30 天日历
│  ├─ components/ItemCard.tsx    # 卡片（句子/单词/分级短文、标记已学、收藏、原文链接）
│  ├─ lib/{categories,data,date,route,storage}.ts
│  ├─ types.ts                   # 含 EnglishArticle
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

# 单源测试（不写文件）
.\.venv\Scripts\python.exe scripts\fetch.py --source selectdb_blog --dry-run
# 预览今日选稿（不写文件/不写 seen；stdout 输出日 JSON，日志在 stderr）
.\.venv\Scripts\python.exe scripts\fetch.py --dry-run
# 正式生成：public/data/YYYY-MM-DD.json + index.json + 清理超期 + 更新 state/seen.json
.\.venv\Scripts\python.exe scripts\fetch.py
# 补数/测试（保留清理与 seen 过期按真实上海今天；旧日期补数建议 --no-cleanup）
.\.venv\Scripts\python.exe scripts\fetch.py --date 2026-12-20 --no-cleanup
# 单元测试（21 项，零网络依赖）
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

本机可选代理：`$env:HTTPS_PROXY="http://127.0.0.1:7897"`（`HTTP_PROXY` 同步）。当前定稿 10 源本机直连均可达，一般无需代理。不要把代理地址、账号、token 或任何密钥写入仓库。

## 数据源（定稿，插件化）

- 所有源定义在 `config/sources.yaml`；字段：`id / name / category / role / type / adapter / group / url / enabled / priority / timeout(15s) / language / notes`。
- 新增/更换源通常只改 YAML；特殊字段映射才写适配器并在 `scripts/adapters/__init__.py` 注册；前端不感知。
- 旧默认源（tmtpost/qbitai/199it/mittr/infoq/VOA/BBC/The Conversation/dictionaryapi/wikimedia）已从清单移除；对应适配器保留，需要时可加回。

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
| 杂谈 | ifanr | 爱范儿 RSS | item | `rss` / group=`fallback` | 30 | 15s | M3；轮换源不足/失败时兜底 |
| 杂谈 | zhihu_daily | 知乎日报 JSON | item | `zhihu_daily` / group=`fallback` | 40 | 15s | M4；M3 之后兜底（非官方接口可能限流） |

本机逐源实测（2026-12-21，直连）：10/10 通过——D1 返回 20 条；D2/D3 正常（D3 rc 过滤后 2 条正式版）；E1 归并后 3 个 level 2 故事；E2/E3/M1–M4 字段完整；摘要均 ≤200 字、已去 HTML。

GitHub Actions 实跑（2026-12-21，run `50777338197`）：Actions 海外直连选中 `selectdb_blog / smithsonian / iciba / mw_wotd / newsinlevels` 全部成功；D2/D3、ifanr、zhihu_daily 按优先级/轮换未触发，作为备用保留。

## 选稿与写入规则

- **推荐条数**：`settings.recommendations_per_category: 3`；每类最多 3 条，候选不足有多少给多少；日 JSON `items[]` 最多 9 条，顺序=推荐顺序，`id` 为 `<category>-<date>-<序号 1..3>`。
- **行业（D1 → D2 → D3，seen 优先未读，取最多 3 条）**：
  1. 逐条按 `D1(技术分享/用户案例) → D2 → D3 → D1(产品动态/新闻动态)` 顺序挑选未读候选，直到 3 条或候选耗尽；
  2. `state/seen.json` 记录已选行业条目（key=规范化 URL，含 source_id/date/title）；选稿跳过 `date != 目标日期` 的 seen 项（不要求当天发布）；同一天已选项可再次命中 → **同日重跑不换稿、幂等**；次日换下一批未读；
  3. 全部候选都已读时复用最新一批（仍优先 preferred，且同日不重复），记日志 `REUSE`；seen 保留 300 条 / 180 天，每次正式运行一起写入并随数据提交。
- **英语（E2 每日一句 + E3 每日单词 + E1 分级短文，最多 3 条卡）**：
  - 第 1 条：E2 每日一句 + 词 1 + 短文 1；第 2/3 条：词 2/3 + 短文 2/3（无每日一句）；
  - 任一块失败只缺该块并记日志（E1 失败跳过短文；E2 失败则各条从单词+短文开始；词/短文不足时对应卡缺该块）；全失败才无英语条目；
  - E1 只取 level 2，同故事标题去重；正文清理后上限 1200 字；`content` 仅列组成（如「每日一句 + 每日单词 + 分级短文」「每日单词 + 分级短文」）。
- **杂谈（M1/M2 隔天轮换，取最多 3 条）**：
  - `group=rotate` 按优先级排序，用 `date.toordinal() % 2` 选定当日源（0→少数派、1→Smithsonian；2026-12-21 轮到 Smithsonian，12-22 轮到少数派）；
  - 从当日源按顺序取未重复候选至 3 条；不足或失败时用 M3 爱范儿 → M4 知乎日报补齐/兜底；未选中的轮换源不请求。
- **通用**：每源 timeout=15s；单源失败记日志并降级；摘要去 HTML 截断 200 字；当天内按 URL（忽略 `utm_*`、fragment、末尾 `/`、域名大小写）与标题去重；只存标题+摘要+链接+来源+发布时间+短要点/短文；不调用付费 API。
- **全失败**：退出码 1，不写日文件/seen、不动 index、不执行清理（Actions 失败不部署，前端展示最近一天并提示）。
- **幂等**：日文件 `items` 相同不重写（保留原 `generated_at`）；`index.json` 取每类第 1 条标题、无时间戳、内容不变不重写；`seen.json` 内容不变不重写。

## 数据格式

- `public/data/YYYY-MM-DD.json`：`schema_version`、`date`、`generated_at`、`items[]`（每类最多 3 条，顺序=推荐顺序，首条为首选）；item 含 `id/category/title/summary/content/url/source/published_at/language/tags/extra`。
- 英语 `extra`：`sentence`（仅第 1 条可能有）、`word`、`article`。示例（节选）：

```json
{
  "sentence": { "en": "The longest night of the year is already turning.", "zh": "一年中最长的夜，已经开始转向白天。", "tts_url": "https://...mp3", "picture": "https://...png" },
  "word": { "word": "propitiate", "phonetic": "\\proh-PISH-ee-ayt\\", "part_of_speech": "verb", "definition_en": "...", "example_en": "...", "audio_url": "https://...mp3", "source_url": "https://www.merriam-webster.com/word-of-the-day/propitiate-2026-12-21" },
  "article": { "level": 2, "title": "Diana’s black dress sells for millions of dollars", "text": "第一段…\n\n第二段…\n\n第三段…", "url": "https://www.newsinlevels.com/products/dianas-black-dress-sells-for-millions-of-dollars-level-2/" }
}
```

- `public/data/index.json`：`schema_version`、`latest_date`、`days[{date, categories, titles}]`，按日期倒序；`titles` 取每类推荐第 1 条，无时间戳字段。
- `state/seen.json`：`schema_version`、`updated_at`（仅内容变化时更新）、`items{ "<规范化URL>": {source_id, category, date, title} }`，按 key 排序、上限 300 条 / 180 天。
- 约束：`summary` 纯文本 ≤200 字；`extra.article.text` ≤1200 字（分级短文，保留段落）；`url` 仅 http/https；不存文章全文。

## 前端功能与状态

- **今日（`#/today`）**：3 类推荐卡（各显示当前选中的 1 条）。有多个候选时卡片上方显示 `推荐 n/3` + 「换一条」按钮，循环切换；切换位置记 `dailybits:v1:view`（按日期+分类），刷新保持。英语卡依次展示每日一句（听句子发音）、每日单词（音标/词性/释义/例句/听发音/单词详情）、分级短文（`分级短文 · Level 2`、标题、分段正文、查看原文）；第 2/3 条英语卡无每日一句。每卡「标记已学」按**条目**记录（`dailybits:v1:learned`），顶部显示 `已学 N 条`；每卡「收藏/已收藏」；底部「完成今日打卡」（可撤销）；外链均 `target="_blank" rel="noopener noreferrer"`。
- **历史（`#/history`）**：读 `index.json` 列出最近 30 天（含日期/三栏首选标题/今天/已打卡标记）；点开显示**当天全部推荐条目**（只读已学徽标、可收藏/取消收藏）；加载/错误/空/重试状态齐全。
- **收藏（`#/favorites`）**：按收藏时间倒序展示完整条目快照（含英语短文/单词），可点「已收藏」取消；空态提示去今日页收藏；仅存本机 localStorage，不跨设备。
- **我的（`#/me`）**：连续打卡、累计打卡、近 30 天日历（周一对齐，今天描边、已打卡填充）。
- **兜底**：loading 骨架、空数据、加载失败（含重试）均不白屏；今日文件缺失或加载失败时回退最近一天并显示黄色提示；旧版单条日 JSON 仍可显示（无切换按钮）。
- localStorage key：`dailybits:v1:checkins`（日期数组）、`dailybits:v1:learned`（`{日期: [条目 key(url)]}`）、`dailybits:v1:favorites`（`{条目 key: {saved_at, item 快照}}`）、`dailybits:v1:view`（`{日期: {分类: 索引}}`）。旧 `dailybits:v1:read` 不再使用。

## 自动化与部署

- 触发：`schedule` 主 `cron "17 22 * * *"`（UTC 22:17 = 北京次日 06:17）+ 备用 `"43 23 * * *"`（07:43）/ `"11 1 * * *"`（09:11），避开整点调度高峰；另 `workflow_dispatch` 手动触发；无 `push` 触发。同日多次运行幂等（无变化不提交，仅重复部署）。
- 权限：`contents: write`、`pages: write`、`id-token: write`；`concurrency: daily-pages` 不取消进行中。
- 步骤：Checkout → Setup Python 3.12（pip 缓存）→ 安装依赖 → 21 项单测 → `python scripts/fetch.py` → 仅 `public/data` 或 `state` 有变化才 commit（`chore(data): update daily data YYYY-MM-DD`）并 push → Setup Node 24 → `npm ci` → `npm run build` → Configure Pages → Upload artifact → Deploy Pages。
- 无空提交/死循环：GITHUB_TOKEN 的提交不触发新运行；数据/seen 不变时跳过提交；全失败则任务失败不部署；无需任何 Secrets。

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

- 定稿数据源基线：Actions `50777338197`（head `088e522`）选中 `selectdb_blog / smithsonian / iciba / mw_wotd / newsinlevels`，自动提交 `240d893` 并部署；同日重跑 `50777631059` 无变化、无提交；线上 10/10 校验通过。
- 多推荐 + 收藏（本地）：`unittest` 21/21；本地正式运行生成 9 条（3 类 × 3 条）、seen 记 3 条；同日重跑日文件/index/seen 哈希不变；`npm run build` 通过；E2E 31/31（推荐切换循环与刷新记忆、按条目已学、收藏/取消、收藏页、历史 9 条只读+收藏、打卡、回退场景、375px 无溢出、无 JS 报错）。
- 多推荐 + 收藏（Actions 首跑 `50781739798`，head `e54a5b0`）：成功。21 项单测通过；D1 取 3 条、Smithsonian 取 3 条、英语取 1 句 + 3 词 + 3 短文（共 9 条）；自动提交 `33c9a7e chore(data): update daily data 2026-12-21`（含 `state/seen.json` 3 条）并推送；构建部署成功。
- 多推荐 + 收藏（Actions 同日重跑 `50781984828`，head `33c9a7e`）：成功。日志 `unchanged (skipped)` / `[seen] unchanged` / `No data changes to commit`；远端 `main` 仍为 `33c9a7e`（无空提交）；构建部署成功。
- 多推荐 + 收藏（线上校验，无头 Chrome 375px）：线上日 JSON 与 `33c9a7e` 一致（9 条）；3 类各显示 `推荐 1/3` + 「换一条」、切换并写入 view、收藏后在收藏页可见、历史展开 9 条、我的页正常；无 JS 错误、无横向溢出。
- 2026-12-22 定时排障与补跑：原 `cron "0 22 * * *"` 在整点调度高峰未触发（Actions 无 `event=schedule` 运行，线上仍为 12-21）；已将 schedule 改为非整点主时段 `17 22 * * *` + 备用 `43 23 * * *` / `11 1 * * *`（北京 06:17 / 07:43 / 09:11）。手动补跑 `50949237972`（head `f8ba037`）：生成 `2026-12-22.json`（9 条；行业换到网易游戏等 3 条、杂谈轮换到少数派、英语冬至句+3 词+3 短文），`index.json` 2 天、seen 6 条，自动提交 `7848dcd` 并部署；线上验证 `12月22日 周二`、`推荐 1/3`、历史 2 天正常。

## 数据保留策略（默认 KEEP_DAYS=30）

- 配置：`config/sources.yaml` → `settings.keep_days: 30`。
- 每次正式运行后：按真实 `Asia/Shanghai` 今天计算 `cutoff = 今天 - (KEEP_DAYS - 1)`，删除 `public/data/` 下文件名日期早于 `cutoff` 的 `YYYY-MM-DD.json`（含 cutoff 当天，共保留 30 天）。
- 只针对 `YYYY-MM-DD.json`；`index.json`、其他文件不动；随后用剩余日文件重建 `index.json`。
- `--dry-run` 不写不删；`--no-cleanup` 跳过清理（补数旧日期时建议加）；`state/seen.json` 独立保留 180 天 / 300 条。

## 测试与验证

- Python：`.\.venv\Scripts\python.exe -m unittest discover -s tests -v`（21 项：清洗/截断/URL/日期/去重/SelectDB 映射/rc 过滤/News in Levels 标题与短文清洗/行业多选与兜底顺序/seen 多条跳过与复用/英语多卡合成与降级/杂谈轮换与兜底补齐/幂等/保留边界/index/全失败不动文件/配置）。
- 前端：`npm run build`（TS 严格检查 + Vite 构建）。
- 修改后建议：本地 `fetch.py --dry-run` 看选源；构建后做无头浏览器检查；推送后在 Actions 手动触发一次并核对日志与线上。

## 禁止事项（硬约束）

- 不租服务器、不买数据库、不用付费 API/大模型；不提交任何密钥、token、账号或代理配置。
- 不引入数据库/后端服务/账号登录/第三方统计；数据只放 `public/data/`（状态放 `state/`），打卡/已学/收藏/切换位置只放 localStorage。
- 不存文章全文、不整篇转载；只保留标题、短摘要、原文链接、来源、发布时间与短要点（News in Levels Level 2 分级短文经定稿允许，去 Difficult words，≤1200 字）。
- 不把 Pages Source 改为 Deploy from a branch；不手改生成的日 JSON（用 `scripts/fetch.py` 重新生成）。
- 不在工作流里引入 `push` 触发 + 自动提交的组合（避免空提交/死循环）。

## 已知限制

- 打卡/已学/收藏/推荐切换位置只存在当前浏览器 localStorage，不跨设备；清理浏览器数据会丢失。
- 收藏保存完整条目快照（含分级短文，最多约 1KB/条）；条目多时受浏览器 localStorage 配额限制。
- 只保留最近 30 天数据；历史列表最多展示 30 天；每条推荐都记入行业 seen（每日最多 3 条）。
- 英语第 2/3 条没有每日一句（E2 每天仅 1 句）；词/短文不足时对应卡缺该块；E2/E3 无同类备用源。
- 英文单词 `definition_zh` 在 MW 下为 `null`（仅英文释义）。
- 知乎日报非官方接口可能限流（仅杂谈末位兜底）；News in Levels 只取 level 2；D1 只取第 1 页（20 条），候选耗尽会复用并记日志。
- GitHub Actions 定时调度在整点高峰可能延迟甚至漏触发（2026-12-22 实测 `0 22` 未触发）；已改为非整点主时段 + 两个备用时段，且同日重跑幂等（无变化不提交）。若某天仍未见更新，可在 Actions 页手动 Run workflow 或本机 `gh workflow run daily.yml`。仓库 60 天无提交会暂停 schedule。
- 仅面向个人/小范围使用，公网可访问且数据公开；不要写入任何私密内容。
