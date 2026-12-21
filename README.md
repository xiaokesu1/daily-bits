# 每天学一点（daily-bits）

每天 3 条内容：行业知识 1 条、英语知识 1 条、杂谈 1 条；手机优先，可打卡。

- 线上站点：https://xiaokesu1.github.io/daily-bits/
- 当前进度：第 1 步（项目骨架 + Pages 部署链路）与第 2 步（数据源插件 + 逐源实测）已完成；日数据落盘/保留策略、前端打卡与历史、Actions 定时抓取将在第 3–5 步接入（页面暂用示例数据）。

## 本地命令

```powershell
# 前端
npm install
npm run dev
npm run build

# 抓取脚本（Python 3.11+）
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r scripts\requirements.txt

# 单源测试（支持 disabled 源）
.\.venv\Scripts\python.exe scripts\fetch.py --source tmtpost --dry-run
# 全部启用源健康检查
.\.venv\Scripts\python.exe scripts\fetch.py --dry-run
# 指定目标日期（维基历史上的今天按 {mm}/{dd} 请求）
.\.venv\Scripts\python.exe scripts\fetch.py --source wikimedia_ontoday --date 2026-12-21 --dry-run
```

本机可选代理：`$env:HTTPS_PROXY="http://127.0.0.1:7897"`（`HTTP_PROXY` 同步设置）。实测差异：

- `theconversation` 本机直连超时、需代理；GitHub Actions 海外直连预期可用（第 5 步复核）。
- `dictionaryapi` 经 7897 代理会被 Cloudflare 403，需直连或设置 `NO_PROXY=api.dictionaryapi.dev`；Actions 无代理不受影响。

不要将代理地址、账号、token 或任何密钥写入仓库。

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

实测方式：`scripts/fetch.py --source <id> --dry-run`；15/15 解析通过，摘要均 ≤200 字、已去 HTML、无占位文案（InfoQ 按规则为空）。GitHub Actions 海外网络可达性将在第 5 步复核并更新本表。
