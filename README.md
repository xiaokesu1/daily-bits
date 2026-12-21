# 每天学一点（daily-bits）

每天 3 条内容：行业知识 1 条、英语知识 1 条、杂谈 1 条；手机优先，可打卡、看历史。

- 线上站点：https://xiaokesu1.github.io/daily-bits/
- 仓库：https://github.com/xiaokesu1/daily-bits
- 状态：5 步全部完成并上线；抓取、提交、构建、部署由 GitHub Actions 每日自动执行。
- 硬约束：0 元（不租服务器、不买数据库、不用付费 API/大模型、不提交任何密钥）、纯静态、无登录、无数据库。

## 架构

```text
GitHub Actions: .github/workflows/daily.yml
  cron "0 22 * * *" (UTC = 北京次日 06:00) / 手动 workflow_dispatch
    ├─ python -m unittest discover -s tests -v        # 14 项零网络单测
    ├─ python scripts/fetch.py                        # 抓取 + 选稿 + 去重 + 写入 + 清理 + index
    │    ├─ config/sources.yaml                       # 数据源插件配置（15 源）
    │    ├─ config/fallback_words.txt                 # 英语兜底词表
    │    ├─ scripts/adapters/{base,rss,json_api}.py   # 适配器与字段映射
    │    └─ public/data/YYYY-MM-DD.json + index.json  # 默认保留最近 30 天
    ├─ 仅当 public/data 有变化才 git commit + push（无空提交）
    └─ npm ci && npm run build → upload dist → GitHub Pages

浏览器（Vite + React + TypeScript + Tailwind v4，Hash 路由）
  └─ 读取 ./data/index.json 与 ./data/YYYY-MM-DD.json；打卡/已学写 localStorage
```

## 目录结构

```text
daily-bits/
├─ .github/workflows/daily.yml   # 单测 → 抓取 → 按需提交 → 构建 → 部署 Pages
├─ AGENTS.md                     # 仓库约定、命令、禁止事项（AI/协作者先读）
├─ config/
│  ├─ sources.yaml               # 全局设置 + 数据源清单（插件化入口）
│  └─ fallback_words.txt         # Free Dictionary API 兜底词表
├─ scripts/
│  ├─ fetch.py                   # CLI：单源测试 / 日常生成 / --dry-run / --date / --no-cleanup / --output-dir
│  ├─ requirements.txt           # requests / feedparser / PyYAML（固定版本）
│  └─ adapters/
│     ├─ __init__.py             # 适配器注册表
│     ├─ base.py                 # Candidate/Settings/Source/Context、清洗、截断、URL/时间、HTTP
│     ├─ rss.py                  # 通用 RSS/Atom + mw_wotd 单词解析
│     └─ json_api.py             # iciba / dictionaryapi / zhihu_daily / wikimedia_ontoday
├─ tests/test_fetch.py           # 14 项单测（标准库 unittest，零网络）
├─ public/data/                  # 日 JSON + index.json（构建时原样进 dist/data/）
├─ src/
│  ├─ main.tsx / App.tsx         # 入口、hash 路由（#/today、#/history、#/me）、底部导航
│  ├─ pages/{TodayPage,HistoryPage,MePage}.tsx
│  ├─ components/ItemCard.tsx
│  ├─ lib/{categories,data,date,route,storage}.ts
│  ├─ types.ts
│  └─ index.css
├─ index.html
├─ package.json / package-lock.json
├─ vite.config.ts                # base:'./' + @tailwindcss/vite
├─ tsconfig.json
└─ README.md
```

## 本地命令

```powershell
# 前端（Node >= 20，实测 Node 24）
npm install
npm run dev        # 本地开发
npm run build      # tsc --noEmit && vite build
npm run preview    # 预览 dist

# Python 抓取脚本（Python 3.11+）
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r scripts\requirements.txt

# 单源测试（支持 disabled 源，不写文件，输出规范化候选 JSON）
.\.venv\Scripts\python.exe scripts\fetch.py --source tmtpost --dry-run
# 预览今日选稿（不写文件；stdout 输出日 JSON，日志在 stderr）
.\.venv\Scripts\python.exe scripts\fetch.py --dry-run
# 正式生成：写入 public/data/YYYY-MM-DD.json + 重建 index.json + 清理超期文件
.\.venv\Scripts\python.exe scripts\fetch.py
# 指定目标日期（补数/测试；保留清理仍以真实上海今天为基准）
.\.venv\Scripts\python.exe scripts\fetch.py --date 2026-12-20 --no-cleanup
# 单元测试（14 项，零网络依赖）
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

本机可选代理：`$env:HTTPS_PROXY="http://127.0.0.1:7897"`（`HTTP_PROXY` 同步设置）。实测差异：

- `theconversation` 本机直连超时、需代理；Actions 海外直连可用。
- `dictionaryapi` 经 7897 代理访问会被 Cloudflare 403，需直连或设置 `NO_PROXY=api.dictionaryapi.dev`；Actions 无代理不受影响。

不要把代理地址、账号、token 或任何密钥写入仓库。

## 数据源（插件化）

- 所有源定义在 `config/sources.yaml`：`id / name / category / role / type / url / enabled / priority / timeout / language / adapter / notes`。
- 新增/更换源：通常只改 YAML；特殊字段映射才写适配器并在 `scripts/adapters/__init__.py` 注册；前端不感知源变化。
- 当前清单：行业 5 个（启用 5）、英语 5 个（启用 3）、杂谈 5 个（启用 3），共 15 个（启用 11）。

| 分类 | id | 源 | 角色 | 启用 | 优先级 | 实测 | 说明 |
|---|---|---|---|---|---|---|---|
| 行业 | tmtpost | 钛媒体 RSS | item | 是 | 10 | OK（本机+Actions） | 标题+摘要正常 |
| 行业 | qbitai | 量子位 RSS | item | 是 | 20 | OK（本机） | 标题+摘要正常 |
| 行业 | 199it | 199IT RSS | item | 是 | 30 | OK（本机） | 摘要较长，截断 200 字 |
| 行业 | mittr | MIT Technology Review RSS | item | 是 | 40 | OK（本机） | 英文 |
| 行业 | infoq | InfoQ 中文 RSS | item | 是 | 50 | OK（本机） | 摘要仅“点击查看原文>”，清洗后为空（仅标题+原文链接）；末位备用 |
| 英语 | iciba | 金山词霸每日一句 JSON | sentence | 是 | 10 | OK（本机+Actions） | 句子/翻译/TTS/配图 |
| 英语 | mw_wotd | Merriam-Webster WOTD RSS | word | 是 | 10 | OK（本机+Actions） | 单词/音标/词性/释义/例句/音频 |
| 英语 | dictionaryapi | Free Dictionary API | word | 是 | 20 | OK（本机直连） | 单词兜底；按日期从 `fallback_words.txt` 选词；代理下 403 |
| 英语 | voa_learning_english | VOA Learning English RSS | sentence | 否 | 50 | OK（本机） | 条目均为同名播客、标题重复，可选未启用 |
| 英语 | bbc_6min_english | BBC 6 Minute English RSS | sentence | 否 | 60 | OK（本机） | RSS 约 886KB，可选未启用 |
| 杂谈 | sspai | 少数派 RSS | item | 是 | 10 | OK（本机+Actions） | 已清洗“查看全文”尾巴 |
| 杂谈 | ifanr | 爱范儿 RSS | item | 是 | 20 | OK（本机） | 已清洗公众号推广段 |
| 杂谈 | theconversation | The Conversation Atom | item | 是 | 30 | OK（本机代理） | 英文；本机直连超时，需代理 |
| 杂谈 | zhihu_daily | 知乎日报 JSON | item | 否 | 40 | OK（本机） | 非官方接口可能限流，可选备用 |
| 杂谈 | wikimedia_ontoday | 维基百科·历史上的今天 JSON | item | 否 | 50 | OK（本机） | 需规范 UA、可能 429；可选备用 |

- 本机逐源实测（2026-12-21）：`scripts/fetch.py --source <id> --dry-run` 15/15 解析通过，摘要均 ≤200 字、已去 HTML、无占位文案（InfoQ 按规则为空）。
- GitHub Actions 实测（2026-12-21）：两次运行均选中 `tmtpost / sspai / iciba / mw_wotd` 且全部成功（海外直连可达）；其余启用源按优先级短路未请求，作为备用保留。

## 选稿与写入规则

- 顺序：先选 `industry`、`other`，再选 `english`（最终 items 按 `industry / english / other` 排列）。
- 行业/杂谈：`enabled=true` 且 `role=item` 的同分类源按 `priority` 升序依次尝试；源内候选按发布时间倒序取最新 1 条；失败自动尝试下一个源。
- 英语：`role=sentence`（金山词霸每日一句）与 `role=word`（MW Word of the Day；失败时用 Free Dictionary API + `fallback_words.txt` 按日期选词）各按优先级选 1 条，合成 1 个英语条目（`extra.sentence` + `extra.word`）。
- 去重：当天内按 URL（忽略 `utm_*`、fragment、末尾 `/`、域名大小写）和标题（去空白、小写）去重；重复候选跳过并尝试同源下一条/下一源。
- 全部类别都失败：退出码 1，不写日文件、不动 index、不执行清理（Actions 失败，线上保留旧数据，前端回退到最近一天并提示）。
- 部分类别成功：写入可用类别并退出 0；缺失类别由前端显示占位。
- 幂等：目标日文件 `items` 与已有文件相同则不重写（保留原 `generated_at`）；`index.json` 不含时间戳字段，仅在内容变化时重写 → 重跑不产生 git diff。
- 日志：选稿来源、跳过重复、失败原因、写入/清理/index 状态输出到 stderr（Actions 运行日志可见）。

## 数据格式

- `public/data/YYYY-MM-DD.json`：

```json
{
  "schema_version": 1,
  "date": "2026-12-21",
  "generated_at": "2026-12-21T16:08:05+08:00",
  "items": [
    {
      "id": "english-2026-12-21",
      "category": "english",
      "title": "The longest night of the year is already turning.",
      "summary": "一年中最长的夜，已经开始转向白天。",
      "content": "每日一句 + 每日单词",
      "url": "https://www.iciba.com/",
      "source": "金山词霸每日一句 + Merriam-Webster Word of the Day",
      "published_at": "2026-12-21T00:00:00+08:00",
      "language": "en",
      "tags": ["每日一句", "每日单词"],
      "extra": {
        "sentence": { "en": "...", "zh": "...", "tts_url": "...", "picture": "..." },
        "word": { "word": "propitiate", "phonetic": "\\proh-PISH-ee-ayt\\", "part_of_speech": "verb", "definition_en": "...", "example_en": "...", "audio_url": "...", "source_url": "..." }
      }
    }
  ]
}
```

- `public/data/index.json`：`schema_version`、`latest_date`、`days[{date, categories, titles}]`，按日期倒序，不含时间戳字段。
- 约束：`summary` 为去 HTML 纯文本且 ≤200 字；`content` 仅短内容/学习要点，不存全文；`url` 仅允许 `http/https`；`published_at` 取不到时为 `null`。

## 前端功能与状态

- 今日（`#/today`）：3 张卡片（行业知识 / 英语知识 / 杂谈）；英语卡渲染每日一句 + 每日单词（音标、词性、释义、例句、发音链接、单词详情）；每卡「标记已学」，底部「完成今日打卡」（可撤销），显示已学进度与连续天数；外链新窗口（`target="_blank" rel="noopener noreferrer"`）。
- 历史（`#/history`）：读取 `index.json` 列出有数据的日期（最多 30 天，含日期、三栏标题、今天/已打卡标记），点开加载当天 3 张卡片（只读，显示已学标记）。
- 我的（`#/me`）：连续打卡天数、累计打卡天数、近 30 天日历（周一对齐，今天描边、已打卡填充）。
- 状态处理：loading 骨架、空数据、加载失败（含重试按钮）均不白屏；今日文件缺失或加载失败时自动回退展示最近一天并显示黄色提示。
- localStorage：`dailybits:v1:checkins`（打卡日期数组）、`dailybits:v1:read`（`{date: [category]}`）；按日期记录，不跨设备；损坏数据自动忽略。
- 时区：前端用 `Intl` 的 `Asia/Shanghai` 计算“今天”；连续天数从今天（未打卡则从昨天）向前数。

## 自动化与部署

`daily.yml` 触发与权限：

- 触发：`schedule: cron "0 22 * * *"`（UTC 22:00 = 北京时间次日 06:00）+ `workflow_dispatch` 手动；没有 `push` 触发。
- 权限：`contents: write`（提交数据）、`pages: write`、`id-token: write`；`concurrency: group: daily-pages, cancel-in-progress: false`（不并发、不取消）。
- 步骤：Checkout → Setup Python 3.12（缓存 pip）→ 安装依赖 → 单测 → `python scripts/fetch.py` → 仅 `public/data` 有变化才 commit（`chore(data): update daily data YYYY-MM-DD`）并 push → Setup Node 24 → `npm ci` → `npm run build` → Configure Pages → Upload artifact → Deploy Pages。
- 无空提交/死循环：GITHUB_TOKEN 产生的 push 不会再触发工作流，且 cron/手动数据不变时直接跳过提交；抓取全失败则任务失败，不提交、不部署，线上保留上一版。
- 无需任何 Secrets。

一次性网页设置（已完成；换账号/重建仓库时照做）：

1. 新建 **public** 仓库（如 `daily-bits`），推送本仓库代码到 `main`。
2. Settings → Pages → Build and deployment → Source 选 **GitHub Actions**（不要选 Deploy from a branch）。
3. Settings → Actions → General → Workflow permissions 确认允许 **Read and write**。
4. Actions 页点 `daily` → **Run workflow** 手动触发一次；若出现 `github-pages` 环境审批则 Approve。
5. 打开 `https://<用户名>.github.io/<仓库名>/` 验证（首次约 1–2 分钟）。
6. 无需配置 Secrets；schedule 只在默认分支生效；仓库 60 天无提交会暂停 schedule（每日数据提交通常保持活跃）。

手动触发命令（本机 `gh` 已登录时）：

```powershell
gh workflow run daily.yml --repo xiaokesu1/daily-bits
gh run list --repo xiaokesu1/daily-bits --workflow daily.yml --limit 3
gh run view <run-id> --repo xiaokesu1/daily-bits --log
```

### 验收记录（2026-12-21）

- 第 1 次手动运行 `50757126505`：成功。14 项单测通过；选源 `tmtpost / sspai / iciba / mw_wotd` 全部成功；少数派新文章导致数据变化 → 自动提交 `6ed17be chore(data): update daily data 2026-12-21` 并推送；构建部署成功。
- 第 2 次手动运行 `50757329618`：成功。同一批选源；`2026-12-21.json: unchanged (skipped)`、`index unchanged (skipped)`、`No data changes to commit`；远端提交仍为 `6ed17be`，无空提交；构建部署成功。
- 线上校验（无头 Chrome，375px）：线上数据与仓库一致；3 张真实卡片、历史展开、我的统计/日历正常；无 JS 报错。
- 本机测试：`unittest` 14/14；前端构建通过；E2E 30/30（今日/历史/我的、已学与打卡持久化、回退/404/空/坏 JSON、外链属性、无 JS 错误）；移动端 375px 无横向溢出、连续天数边界（仅昨天打卡、连续 3 天）通过。

## 数据保留策略（默认 KEEP_DAYS=30）

- 配置项：`config/sources.yaml` → `settings.keep_days: 30`。
- 每次正式运行后：按真实 `Asia/Shanghai` 今天计算 `cutoff = 今天 - (KEEP_DAYS - 1)`，删除 `public/data/` 下文件名日期早于 `cutoff` 的 `YYYY-MM-DD.json`（含 cutoff 当天，共保留 30 天）。
- 清理只针对 `YYYY-MM-DD.json`，不会删除 `index.json` 或其他文件；随后用剩余日文件重建 `index.json`（`latest_date` + `days` 倒序，含 `categories` 与 `titles`）。
- `--dry-run` 不写不删；`--no-cleanup` 跳过清理（补数旧日期时建议加）。

## 测试与验证

- Python：`.\.venv\Scripts\python.exe -m unittest discover -s tests -v`（14 项，覆盖清洗/截断/URL/时间/去重/英语合成/幂等/保留边界/index/全失败不动文件/配置）。
- 前端：`npm run build`（TS 严格检查 + Vite 构建）。
- 修改后建议：本地 `fetch.py --dry-run` 看选源与 JSON；推送后在 Actions 手动触发一次并核对日志与线上页面。

## 禁止事项（硬约束）

- 不租服务器、不买数据库、不用付费 API/大模型；不提交任何密钥、token、账号或代理配置。
- 不引入数据库/后端服务/账号登录/第三方统计；数据只放 `public/data/`，打卡只放 localStorage。
- 不存文章全文、不整篇转载；只保留标题、短摘要、原文链接、来源、发布时间与短要点。
- 不把 Pages Source 改为 Deploy from a branch；不手动手改生成的日 JSON（用 `scripts/fetch.py` 重新生成）。
- 不在工作流里引入 `push` 触发 + 自动提交的组合（避免空提交/死循环）。

## 已知限制

- 打卡/已学只存在当前浏览器 localStorage，不跨设备；清理浏览器数据会丢失。
- 只保留最近 30 天数据；更早自动删除，历史列表最多展示 30 天。
- 英文单词 `definition_zh` 仅当来源提供时才有（MW / Free Dictionary API 仅英文释义）。
- InfoQ RSS 无有效摘要；VOA 条目重复、BBC RSS 较大、知乎日报非官方、维基可能 429 —— 这些可选源默认关闭，可按需改 `enabled: true`。
- GitHub Actions 定时触发可能有数分钟延迟；实际 cron 自动触发需等北京时间次日 06:00 左右验证（调度表达式已配置，手动触发链路已验证）。
- 仅面向个人/小范围使用，公网可访问且数据公开；不要写入任何私密内容。
