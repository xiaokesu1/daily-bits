# 每天学一点（daily-bits）

每天 3 条内容：行业知识 1 条、英语知识 1 条、杂谈 1 条；手机优先，可打卡。

- 线上站点：https://xiaokesu1.github.io/daily-bits/
- 当前进度：第 1–4 步已完成（项目骨架 + Pages 部署链路；数据源插件 + 逐源实测；日数据生成 + 保留策略 + index + 单测；前端今日/历史/我的三页 + 打卡与已学 localStorage + loading/空/错误/回退兜底）。Actions 定时抓取与自动提交将在第 5 步接入。

## 本地命令

```powershell
# 前端
npm install
npm run dev
npm run build

# 抓取脚本（Python 3.11+）
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r scripts\requirements.txt

# 单源测试（支持 disabled 源，不写文件）
.\.venv\Scripts\python.exe scripts\fetch.py --source tmtpost --dry-run
# 预览今日选稿结果（不写文件，stdout 输出日 JSON，日志在 stderr）
.\.venv\Scripts\python.exe scripts\fetch.py --dry-run
# 正式生成：写入 public/data/YYYY-MM-DD.json + 重建 index.json + 清理超期文件
.\.venv\Scripts\python.exe scripts\fetch.py
# 指定目标日期（补数/测试；保留清理仍以真实上海今天为基准）
.\.venv\Scripts\python.exe scripts\fetch.py --date 2026-12-20 --no-cleanup
# 覆盖输出目录（测试用）
.\.venv\Scripts\python.exe scripts\fetch.py --dry-run --output-dir .\tmp\data
# 单元测试（14 项，零网络依赖）
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

本机可选代理：`$env:HTTPS_PROXY="http://127.0.0.1:7897"`（`HTTP_PROXY` 同步设置）。实测差异：

- `theconversation` 本机直连超时、需代理；GitHub Actions 海外直连预期可用（第 5 步复核）。按当前优先级（少数派/爱范儿在前），日常直连通常不会走到它。
- `dictionaryapi` 经 7897 代理会被 Cloudflare 403，需直连或设置 `NO_PROXY=api.dictionaryapi.dev`；Actions 无代理不受影响。它是英文单词兜底源，正常情况优先用 MW。

不要将代理地址、账号、token 或任何密钥写入仓库。

## 选稿与写入规则

- 顺序：`industry` → `other` → `english`（最终 items 按 `industry / english / other` 排列）。
- 行业/杂谈：`enabled=true` 的同分类 `role=item` 源按 `priority` 升序依次尝试；源内候选按发布时间倒序取最新 1 条；失败自动尝试下一个源。
- 英语：`role=sentence`（金山词霸每日一句）与 `role=word`（MW Word of the Day；失败时用 Free Dictionary API + `config/fallback_words.txt` 按日期选词）各自按优先级选 1 条，合成 1 个英语条目（`extra.sentence` + `extra.word`）。
- 去重：当天内按 URL（忽略 `utm_*`、fragment、末尾 `/`、域名大小写）和标题（去空白、小写）去重；重复候选跳过并尝试同源下一条/下一源。
- 全部类别都失败：退出码 1，不写日文件、不动 index、不执行清理（已有数据保持原样）。
- 部分类别成功：写入可用类别并退出 0；缺失类别由前端显示占位。
- 幂等：目标日文件 `items` 与已有文件相同则不重写（保留原 `generated_at`）；`index.json` 不含时间戳字段且仅内容变化时重写 → 重跑不产生 git diff。
- 日志：选稿来源、跳过重复、失败原因、写入/清理/index 状态输出到 stderr（Actions 运行日志可见）。

## 数据保留策略（默认 KEEP_DAYS=30）

- 配置项：`config/sources.yaml` → `settings.keep_days: 30`。
- 每次正式运行后：按真实 `Asia/Shanghai` 今天计算 `cutoff = 今天 - (KEEP_DAYS - 1)`，删除 `public/data/` 下文件名日期早于 `cutoff` 的 `YYYY-MM-DD.json`（含 cutoff 当天，共保留 30 天）。
- 清理只针对 `YYYY-MM-DD.json`，不会删除 `index.json` 或其他文件；随后用剩余日文件重建 `index.json`（`latest_date` + `days` 按日期倒序，包含 `categories` 与 `titles`）。
- `--dry-run` 不写不删；`--no-cleanup` 跳过清理（补数旧日期时建议加）。

## 数据格式

- `public/data/YYYY-MM-DD.json`：`schema_version`、`date`、`generated_at`、`items[]`；每条含 `id`、`category`、`title`、`summary`、`content`、`url`、`source`、`published_at`、`language`、`tags`、`extra`（英语卡 `extra.sentence` / `extra.word`）。
- `public/data/index.json`：`schema_version`、`latest_date`、`days[{date, categories, titles}]`，按日期倒序，不含时间戳字段。
- 约束：`summary` 为去 HTML 纯文本且 ≤200 字；`content` 仅短内容/学习要点（如“每日一句 + 每日单词”），不存全文；`url` 仅允许 `http/https`。
- 示例：`public/data/2026-12-21.json`（当前为真实生成内容：钛媒体 / 金山词霸每日一句 + MW Word of the Day / 少数派）。

## 前端功能

- 今日（`#/today`）：3 张卡片（行业知识 / 英语知识 / 杂谈）；英语卡渲染每日一句 + 每日单词（音标、词性、释义、例句、发音链接、单词详情）；每卡「标记已学」，底部「完成今日打卡」（可撤销），显示已学进度与连续天数；所有外链新窗口打开（`target="_blank" rel="noopener noreferrer"`）。
- 历史（`#/history`）：读取 `index.json` 列出有数据的日期（最多 30 天，含日期、三栏标题、已打卡标记），点开加载当天 3 张卡片（只读，显示已学标记）。
- 我的（`#/me`）：连续打卡天数、累计打卡天数、近 30 天日历（周一对齐，今天描边、已打卡填充）。
- 状态处理：loading 骨架、空数据、加载失败（含重试按钮）均不白屏；今日文件缺失或加载失败时自动回退展示最近一天并显示黄色提示。
- localStorage：`dailybits:v1:checkins`（打卡日期数组）、`dailybits:v1:read`（`{date: [category]}`）；按日期记录，不跨设备。
- 时区：前端用 `Intl` 的 `Asia/Shanghai` 计算“今天”。

## 数据源状态（2026-12-21 本机逐源实测）

| 分类 | id | 源 | 角色 | 启用 | 优先级 | 实测 | 说明 |
|---|---|---|---|---|---|---|---|
| 行业 | tmtpost | 钛媒体 RSS | item | 是 | 10 | OK | 标题+摘要正常 |
| 行业 | qbitai | 量子位 RSS | item | 是 | 20 | OK | 标题+摘要正常 |
| 行业 | 199it | 199IT RSS | item | 是 | 30 | OK | 摘要较长，截断 200 字 |
| 行业 | mittr | MIT Technology Review RSS | item | 是 | 40 | OK | 英文 |
| 行业 | infoq | InfoQ 中文 RSS | item | 是 | 50 | OK | 摘要仅“点击查看原文>”，清洗后为空（仅标题+原文链接）；末位备用 |
| 英语 | iciba | 金山词霸每日一句 JSON | sentence | 是 | 10 | OK | 句子/翻译/TTS/配图 |
| 英语 | mw_wotd | Merriam-Webster WOTD RSS | word | 是 | 10 | OK | 单词/音标/词性/释义/例句/音频 |
| 英语 | dictionaryapi | Free Dictionary API | word | 是 | 20 | OK（直连） | 单词兜底；按日期从 `config/fallback_words.txt` 选词；代理下 403 |
| 英语 | voa_learning_english | VOA Learning English RSS | sentence | 否 | 50 | OK | 条目均为同名播客、标题重复，可选未启用 |
| 英语 | bbc_6min_english | BBC 6 Minute English RSS | sentence | 否 | 60 | OK | RSS 约 886KB，可选未启用 |
| 杂谈 | sspai | 少数派 RSS | item | 是 | 10 | OK | 已清洗“查看全文”尾巴 |
| 杂谈 | ifanr | 爱范儿 RSS | item | 是 | 20 | OK | 已清洗公众号推广段 |
| 杂谈 | theconversation | The Conversation Atom | item | 是 | 30 | OK（代理） | 英文；本机直连超时，需代理 |
| 杂谈 | zhihu_daily | 知乎日报 JSON | item | 否 | 40 | OK | 非官方接口可能限流，可选备用 |
| 杂谈 | wikimedia_ontoday | 维基百科·历史上的今天 JSON | item | 否 | 50 | OK | 需规范 UA、可能 429；可选备用 |

实测方式：`scripts/fetch.py --source <id> --dry-run`；15/15 解析通过，摘要均 ≤200 字、已去 HTML、无占位文案（InfoQ 按规则为空）。2026-12-21 直连正式生成已跑通，选中：行业=钛媒体、英语=金山词霸每日一句 + MW Word of the Day、杂谈=少数派；重跑两次文件哈希一致。GitHub Actions 海外网络可达性将在第 5 步复核并更新本表。
