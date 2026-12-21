# AGENTS.md — daily-bits 项目约定

> 面向在本仓库工作的 AI/协作者。开始前先读本文件与 README.md。

## 一、项目定位
- 每天 3 条：行业知识（industry，Doris 数仓）/ 英语知识（english）/ 杂谈（other）各 1 条；手机优先，可打卡、看历史。
- 形态：纯静态前端（Vite + React + TS + Tailwind v4）→ GitHub Pages；GitHub Actions 每日抓取 → 提交 JSON/状态 → 构建部署。
- 线上：https://xiaokesu1.github.io/daily-bits/ ；仓库：https://github.com/xiaokesu1/daily-bits
- 个人/小范围使用：无账号、无后端、无数据库；打卡/已学只存浏览器 localStorage。

## 二、硬约束（禁止事项）
- 0 元：不租服务器、不买数据库、不用付费 API/大模型；不提交任何密钥/token/代理地址。
- 不引入数据库/后端服务；数据只存 `public/data/YYYY-MM-DD.json` + `public/data/index.json`；行业已读状态存 `state/seen.json`。
- 只存标题、短摘要（≤200 字纯文本）、原文链接、来源、发布时间与短要点；不存全文、不整篇转载。唯一例外：News in Levels Level 2 分级短文（定稿允许，去 Difficult words，正文上限 `article_max_chars=1200` 存 `extra.article.text`）。
- 不建账号/登录/云同步；不要用 Cookie/埋点/第三方统计。
- 时区统一 `Asia/Shanghai`；定时 cron `0 22 * * *`（UTC，即北京次日 06:00）。
- 保留策略默认 `KEEP_DAYS=30`；`state/seen.json` 默认上限 300 条 / 180 天。
- 不提交 `node_modules/`、`dist/`、`.venv/`、`__pycache__/`、本地探针/临时文件；不手改生成的日 JSON / index / seen（用 `scripts/fetch.py`）。
- 前端运行时零额外依赖；Python 依赖仅 `requests`、`feedparser`、`PyYAML`（版本见 `scripts/requirements.txt`），测试只用标准库 `unittest`；新增依赖需先征得同意。

## 三、架构与文件职责
- `.github/workflows/daily.yml`：cron + workflow_dispatch → Python 单测 → 抓取 → 仅 `public/data` 或 `state` 有变化才提交 → 构建 → 部署 Pages；`concurrency: daily-pages`；`permissions: contents:write / pages:write / id-token:write`。
- `config/sources.yaml`：全局设置 + 定稿 10 个源（D1/D2/D3、E1/E2/E3、M1/M2/M3/M4）；`group: rotate|fallback` 仅杂谈用。`config/fallback_words.txt` 为保留适配器词表（默认清单未用）。
- `scripts/fetch.py`：CLI 与编排（选稿、去重、英语三块合成、seen、幂等写入、保留清理、index）；参数 `--source/--dry-run/--date/--no-cleanup/--output-dir/--state-dir`。
- `scripts/adapters/`：`base.py`（模型/清洗/截断/日期支持 `YYYY/MM/DD`/URL/HTTP）、`rss.py`（通用 RSS + `mw_wotd` + `doris_releases` rc 过滤 + `newsinlevels` level2 与短文清洗）、`json_api.py`（`selectdb_blog`、`iciba`、`zhihu_daily`；保留 `dictionaryapi`、`wikimedia_ontoday` 以便加回）、`__init__.py`（注册表）。
- `tests/test_fetch.py`：21 项零网络单测；任何逻辑改动都要跑。
- `src/`：hash 路由与三页、`components/ItemCard.tsx`（含英语 `extra.article` 短文区）、`lib/{categories,data,date,storage,route}.ts`、`types.ts`（含 `EnglishArticle`）。
- `state/seen.json`：行业已选条目（key=规范化 URL，info={source_id,category,date,title}），按 key 排序；随数据一起提交。

## 四、定稿选稿规则（不可随意改口径）
- **行业**：`D1(SelectDB，categories 含 技术分享/用户案例，最新未读)` → `D2(Doris Blog RSS，最新未读)` → `D3(Doris Releases，跳过标题含 rc 的预发布，最新未读)` → `D1(产品动态/新闻动态，最新未读)` → 全部已读时 `REUSE` 最新一条。不要求当天发布。D1 链接 `https://www.selectdb.com/blog/<url_path>`；日期 `YYYY/MM/DD`→ISO。
- **seen 仅行业**：跳过 `date != 目标日期` 的 seen URL；同日已选项可再次命中（保证同日重跑幂等）；次日换下一篇未读；seen 上限 300 条 / 180 天；`updated_at` 仅内容变化时更新。
- **英语**：`E2 每日一句(iciba sentence)` + `E3 每日单词(mw_wotd word)` + `E1 分级短文(newsinlevels article)` 合成 1 个 item：`extra.sentence/word/article`，`content="每日一句 + 每日单词 + 分级短文"`。任一块失败只缺该块并记日志（E1 失败只跳过短文）；三块全失败才无英语 item。E1 同故事 level 1/2/3 去重只取 level 2，去日期行/Difficult words/Level 3 提示/WordPress 推广尾，保留 `\n\n` 段落，≤1200 字。
- **杂谈**：`group=rotate` 的源按优先级排序，按 `target_date.toordinal() % len(rotate)` 隔天轮换（当前 0→少数派，1→Smithsonian）；当日源失败 → `group=fallback` 的 ifanr → zhihu_daily；未选中的轮换源不请求。
- **通用**：每源 `timeout: 15`；单源失败记日志并降级不影响其他类别；去重按 URL（忽略 `utm_*`/fragment/末尾 `/`/域名大小写）与标题（去空白、小写）；全部失败 → 退出码 1、不写任何文件（前端回退最近一天）；新增/更换源优先只改 YAML，特殊映射才写适配器并注册。

## 五、幂等与提交规则
- 日文件：`items` 与已有文件深度相等则不重写（保留原 `generated_at`），变化才原子写入。
- `index.json`：按日期倒序，无时间戳字段，内容不变不重写。
- `seen.json`：归一化后与已加载内容相同则不重写（保留 `updated_at`）。
- Actions：`git add public/data`（存在 `state` 则一并 `git add state`），`git diff --cached --quiet` 为空则打印 `No data changes to commit` 且不提交；提交信息 `chore(data): update daily data YYYY-MM-DD`；只有 schedule/workflow_dispatch 触发，GITHUB_TOKEN 提交不会触发新运行。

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
.\.venv\Scripts\python.exe scripts\fetch.py --source selectdb_blog --dry-run
.\.venv\Scripts\python.exe scripts\fetch.py --date 2026-12-20 --dry-run
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

# 手动触发线上工作流（gh 已登录时）
gh workflow run daily.yml --repo xiaokesu1/daily-bits
gh run list --repo xiaokesu1/daily-bits --workflow daily.yml --limit 3
```

本机可选代理：`$env:HTTPS_PROXY="http://127.0.0.1:7897"`（当前 10 源本机直连均可达）。遇到代理下 Cloudflare 403 等差异时优先直连或设置 `NO_PROXY`；不要把代理地址写进仓库。

## 七、修改与验收清单
- 修改前先读相关文件；最小改动，不顺手重写无关代码。
- 改清洗/选稿/去重/轮换/seen/英语合成/保留/index/幂等：同步更新 `tests/test_fetch.py` 并跑全绿；改数据字段还需同步 `src/types.ts`、`README.md`、ItemCard 与 E2E 检查。
- 改前端：`npm run build` 通过；验证今日（含分级短文渲染、去 Difficult words）/历史/我的、回退/空/错误态、375px 无横向溢出；外链保持 `target="_blank" rel="noopener noreferrer"`。
- 每次交付说明：改了哪些文件、如何验证、哪些未验证。
- 禁止把任何密钥、token、个人代理配置提交进仓库；Pages 的 Source 必须保持 **GitHub Actions**。

## 八、已知边界
- 打卡/已学仅在 localStorage（`dailybits:v1:checkins`、`dailybits:v1:read`），不跨设备。
- 数据保留：日文件 30 天；seen 300 条 / 180 天；历史页最多 30 天。
- 行业 D1 只取 API 第 1 页（20 条）；全部 seen 复用最新一条并记 `REUSE` 日志。
- 英语 E2/E3 无同类备用；单块失败按定稿降级保留其余块。
- 英文单词 `definition_zh` 在 MW 下为 null（仅英文释义）。
- Actions 定时触发可能有数分钟延迟；仓库 60 天无提交会暂停 schedule（每日数据提交通常保持活跃）。
- 仅个人/小范围使用；线上数据公开，勿写入私密内容。
