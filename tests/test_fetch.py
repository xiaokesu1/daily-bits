from __future__ import annotations

import io
import json
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import fetch as fetch_mod  # noqa: E402
from adapters import json_api, rss as rss_mod  # noqa: E402
from adapters.base import (  # noqa: E402
    Candidate,
    Context,
    FetchError,
    Settings,
    Source,
    clean_summary,
    iso_from_date_text,
    iso_from_struct,
    sanitize_url,
    strip_html,
    truncate,
)


def make_candidate(**overrides) -> Candidate:
    data = dict(
        source_id="src",
        category="industry",
        role="item",
        title="标题",
        summary="摘要",
        url="https://example.com/a",
        source="测试源",
        published_at="2026-06-01T08:00:00+08:00",
        language="zh",
        content="",
        tags=[],
        extra={},
    )
    data.update(overrides)
    return Candidate(**data)


def make_source(**overrides) -> Source:
    data = dict(
        id="src",
        name="测试源",
        category="industry",
        type="rss",
        url="https://example.com/feed",
        enabled=True,
        priority=10,
        timeout=15,
        language="zh",
    )
    data.update(overrides)
    return Source(**data)


def standard_sources() -> list[Source]:
    return [
        make_source(id="selectdb_blog", name="SelectDB 博客", category="industry", priority=10, type="json", adapter="selectdb_blog"),
        make_source(id="doris_blog", name="Apache Doris Blog", category="industry", priority=20, language="en"),
        make_source(id="doris_releases", name="Apache Doris GitHub Releases", category="industry", priority=30, adapter="doris_releases", language="en"),
        make_source(id="newsinlevels", name="News in Levels", category="english", role="article", priority=10, adapter="newsinlevels", language="en"),
        make_source(id="iciba", name="金山词霸每日一句", category="english", role="sentence", priority=10, type="json", adapter="iciba", language="en"),
        make_source(id="mw_wotd", name="Merriam-Webster Word of the Day", category="english", role="word", priority=10, adapter="mw_wotd", language="en"),
        make_source(id="sspai", name="少数派", category="other", priority=10, group="rotate"),
        make_source(id="smithsonian", name="Smithsonian Magazine", category="other", priority=20, group="rotate", language="en"),
        make_source(id="ifanr", name="爱范儿", category="other", priority=30, group="fallback"),
        make_source(id="zhihu_daily", name="知乎日报", category="other", priority=40, group="fallback", type="json", adapter="zhihu_daily"),
    ]


def other_candidates(source_id: str, source_name: str, prefix: str, base_url: str, language: str = "zh") -> list[Candidate]:
    return [
        make_candidate(
            source_id=source_id,
            category="other",
            title=f"{prefix}{idx}",
            summary=f"{prefix}摘要{idx}",
            url=f"{base_url}{idx}",
            source=source_name,
            language=language,
            published_at=f"2026-12-2{4 - idx}T08:00:00+08:00",
        )
        for idx in (1, 2, 3)
    ]


def standard_responses() -> dict:
    words = [
        ("propitiate", "to appease", "https://www.merriam-webster.com/word-of-the-day/propitiate-2026-12-21", "propitiate-2026-12-21"),
        ("meticulous", "very careful", "https://www.merriam-webster.com/word-of-the-day/meticulous-2026-12-20", "meticulous-2026-12-20"),
        ("resilient", "able to recover quickly", "https://www.merriam-webster.com/word-of-the-day/resilient-2026-12-19", "resilient-2026-12-19"),
    ]
    articles = [
        ("Diana's black dress sells for millions of dollars", "dianas-black-dress-sells-for-millions-of-dollars-level-2"),
        ("One year since Australia's social media ban", "one-year-since-australias-social-media-ban-level-2"),
        ("Leaders speak to Putin at G20", "leaders-speak-to-putin-at-g20-level-2"),
    ]
    return {
        "selectdb_blog": [
            make_candidate(
                source_id="selectdb_blog",
                category="industry",
                title="SelectDB 产品动态（最新但属兜底）",
                summary="产品动态摘要",
                url="https://www.selectdb.com/blog/product-c",
                source="SelectDB 博客",
                published_at="2026-12-18T00:00:00+08:00",
                tags=["产品动态"],
            ),
            make_candidate(
                source_id="selectdb_blog",
                category="industry",
                title="SelectDB 技术分享最新",
                summary="技术分享摘要",
                url="https://www.selectdb.com/blog/tech-a",
                source="SelectDB 博客",
                published_at="2026-12-17T00:00:00+08:00",
                tags=["技术分享"],
            ),
            make_candidate(
                source_id="selectdb_blog",
                category="industry",
                title="SelectDB 用户案例第二",
                summary="用户案例摘要",
                url="https://www.selectdb.com/blog/case-b",
                source="SelectDB 博客",
                published_at="2026-12-15T00:00:00+08:00",
                tags=["用户案例"],
            ),
            make_candidate(
                source_id="selectdb_blog",
                category="industry",
                title="SelectDB 技术分享第三",
                summary="技术分享摘要三",
                url="https://www.selectdb.com/blog/tech-c",
                source="SelectDB 博客",
                published_at="2026-12-13T00:00:00+08:00",
                tags=["技术分享"],
            ),
        ],
        "doris_blog": [
            make_candidate(
                source_id="doris_blog",
                category="industry",
                title="Doris 博客文章",
                summary="Doris blog summary",
                url="https://doris.apache.org/blog/article-x/",
                source="Apache Doris Blog",
                language="en",
                tags=["Tech Sharing"],
            )
        ],
        "doris_releases": [
            make_candidate(
                source_id="doris_releases",
                category="industry",
                title="Apache Doris 4.2.0 Release",
                summary="Release notes excerpt",
                url="https://github.com/apache/doris/releases/tag/4.2.0",
                source="Apache Doris GitHub Releases",
                language="en",
                tags=["Release"],
            )
        ],
        "iciba": [
            make_candidate(
                source_id="iciba",
                category="english",
                role="sentence",
                title="The longest night of the year is already turning.",
                summary="一年中最长的夜，已经开始转向白天。",
                url="https://www.iciba.com/",
                source="金山词霸每日一句",
                language="en",
                tags=["每日一句"],
                extra={"sentence": {"en": "The longest night of the year is already turning.", "zh": "一年中最长的夜，已经开始转向白天。"}},
            )
        ],
        "mw_wotd": [
            make_candidate(
                source_id="mw_wotd",
                category="english",
                role="word",
                title=word,
                summary=shortdef,
                url=url,
                source="Merriam-Webster Word of the Day",
                language="en",
                tags=["每日单词"],
                extra={"word": {"word": word, "definition_en": shortdef, "source_url": url}},
            )
            for word, shortdef, url, _ in words
        ],
        "newsinlevels": [
            make_candidate(
                source_id="newsinlevels",
                category="english",
                role="article",
                title=title,
                summary=f"{title} excerpt",
                url=f"https://www.newsinlevels.com/products/{slug}/",
                source="News in Levels",
                language="en",
                tags=["分级短文", "Interesting"],
                extra={
                    "article": {
                        "level": 2,
                        "title": title,
                        "text": f"{title} paragraph one.\n\n{title} paragraph two.",
                        "url": f"https://www.newsinlevels.com/products/{slug}/",
                    }
                },
            )
            for title, slug in articles
        ],
        "sspai": other_candidates("sspai", "少数派", "少数派文章", "https://sspai.com/post/"),
        "smithsonian": other_candidates("smithsonian", "Smithsonian Magazine", "Smithsonian Article ", "https://www.smithsonianmag.com/article-", "en"),
        "ifanr": [
            make_candidate(
                source_id="ifanr",
                category="other",
                title="爱范儿文章",
                summary="爱范儿摘要",
                url="https://www.ifanr.com/1702947",
                source="爱范儿",
            )
        ],
        "zhihu_daily": [
            make_candidate(
                source_id="zhihu_daily",
                category="other",
                title="知乎日报文章",
                summary="知乎日报摘要",
                url="https://daily.zhihu.com/story/1",
                source="知乎日报",
            )
        ],
    }


def expected_other_titles(target: date) -> list[str]:
    if target.toordinal() % 2 == 0:
        return ["少数派文章1", "少数派文章2", "少数派文章3"]
    return ["Smithsonian Article 1", "Smithsonian Article 2", "Smithsonian Article 3"]


class HelpersTest(unittest.TestCase):
    def test_strip_html_cleans_tags_entities_promos_and_view_links(self) -> None:
        promo = (
            "<p>伟大的海盗与卑劣的小偷</p>"
            "<p>#欢迎关注爱范儿官方微信公众号：爱范儿（微信号：ifanr），更多精彩内容第一时间为您奉上。</p>"
        )
        self.assertEqual(strip_html(promo), "伟大的海盗与卑劣的小偷")
        self.assertEqual(strip_html("今天花钱？查看全文"), "今天花钱？")
        self.assertEqual(strip_html('<div align="right"><a href="https://x">点击查看原文></a></div>'), "")
        self.assertEqual(strip_html("It&#8217;s fine &amp; ok"), "It’s fine & ok")
        self.assertEqual(strip_html("<script>bad()</script><p>正文</p>"), "正文")

    def test_truncate_and_clean_summary_limit(self) -> None:
        text = "知" * 300
        trimmed = truncate(text, 200)
        self.assertEqual(len(trimmed), 200)
        self.assertTrue(trimmed.endswith("…"))
        self.assertEqual(truncate("short", 200), "short")
        cleaned = clean_summary("<p>" + text + "</p>", 200)
        self.assertEqual(len(cleaned), 200)
        self.assertLessEqual(len(clean_summary("x" * 500, 200)), 200)

    def test_sanitize_url_allows_only_http_https(self) -> None:
        self.assertIsNone(sanitize_url("javascript:alert(1)"))
        self.assertIsNone(sanitize_url("ftp://example.com/x"))
        self.assertIsNone(sanitize_url(""))
        self.assertEqual(sanitize_url("/a/b", "https://example.com/x"), "https://example.com/a/b")
        self.assertEqual(sanitize_url("https://example.com/path"), "https://example.com/path")

    def test_time_helpers_support_slash_and_compact_dates(self) -> None:
        self.assertEqual(iso_from_date_text("2026-12-21"), "2026-12-21T00:00:00+08:00")
        self.assertEqual(iso_from_date_text("20261221"), "2026-12-21T00:00:00+08:00")
        self.assertEqual(iso_from_date_text("2026/12/17"), "2026-12-17T00:00:00+08:00")
        self.assertEqual(iso_from_date_text("2026/1/5"), "2026-01-05T00:00:00+08:00")
        self.assertIsNone(iso_from_date_text("not-a-date"))
        self.assertIsNone(iso_from_date_text("2026/13/40"))
        utc_struct = time.strptime("2026-12-20 22:00:00", "%Y-%m-%d %H:%M:%S")
        self.assertEqual(iso_from_struct(utc_struct), "2026-12-21T06:00:00+08:00")

    def test_dedupe_keys_ignore_utm_fragment_and_case(self) -> None:
        self.assertEqual(
            fetch_mod.url_key("https://Example.com/a/?utm_source=rss&id=1#frag"),
            fetch_mod.url_key("https://example.com/a?id=1"),
        )
        self.assertNotEqual(
            fetch_mod.url_key("https://example.com/a?id=1"),
            fetch_mod.url_key("https://example.com/a?id=2"),
        )
        self.assertEqual(fetch_mod.title_key("  Hello   World "), "hello world")

    def test_selectdb_adapter_maps_fields_and_builds_blog_url(self) -> None:
        sample = {
            "total": 2,
            "page": 1,
            "blogs": [
                {
                    "id": "1799",
                    "url_path": "apache-doris-hive-partition-metadata-optimization",
                    "title": "旧文章",
                    "date": "2026/12/15",
                    "summary": "旧摘要",
                    "categories": ["技术分享"],
                    "author": "作者",
                },
                {
                    "id": "1800",
                    "url_path": "zto-express-lakehouse-acceleration-real-time-analytics",
                    "title": "新文章 " + "长" * 300,
                    "date": "2026/12/17",
                    "summary": "摘" * 300,
                    "categories": ["用户案例"],
                    "author": "作者",
                },
            ],
        }
        source = make_source(id="selectdb_blog", category="industry", type="json", adapter="selectdb_blog", language="zh")
        ctx = Context(settings=Settings(), target_date=date(2026, 12, 21))
        with mock.patch.object(json_api, "_get_json", return_value=sample):
            candidates = json_api.fetch_selectdb_blog(source, ctx)
        self.assertEqual(len(candidates), 2)
        first = candidates[0]
        self.assertTrue(first.title.startswith("新文章"))
        self.assertEqual(first.url, "https://www.selectdb.com/blog/zto-express-lakehouse-acceleration-real-time-analytics")
        self.assertEqual(first.published_at, "2026-12-17T00:00:00+08:00")
        self.assertEqual(first.tags, ["用户案例"])
        self.assertEqual(first.language, "zh")
        self.assertEqual(len(first.summary), 200)
        self.assertEqual(candidates[1].published_at, "2026-12-15T00:00:00+08:00")

    def test_prerelease_title_filter(self) -> None:
        for title in ("4.1.6-rc02", "4.2.0-rc06", "4.2.0-rc01"):
            self.assertTrue(rss_mod._is_prerelease_title(title), title)
        for title in ("Apache Doris 4.1.6 Release", "Apache Doris 4.2.0", "4.2.0"):
            self.assertFalse(rss_mod._is_prerelease_title(title), title)

    def test_newsinlevels_level_title_and_article_cleaning(self) -> None:
        base, level = rss_mod._base_story_title("Diana’s black dress sells for millions of dollars – level 2")
        self.assertEqual(base, "Diana’s black dress sells for millions of dollars")
        self.assertEqual(level, 2)
        base2, level2 = rss_mod._base_story_title("No level suffix here")
        self.assertEqual(base2, "No level suffix here")
        self.assertIsNone(level2)

        raw = (
            "<p>21-12-2026 07:00</p>\n"
            "<p>First <strong>paragraph</strong> here.</p>\n"
            "<p>Second paragraph &amp; more.</p>\n"
            '<p>Difficult words: <a href="https://x"><strong>luxury</strong></a> (expensive things).</p>\n'
            "<p>You can watch the original video in the Level 3 section.</p>\n"
            '<p>The post <a href="https://x">Story – level 2</a> appeared first on <a href="https://y">Site</a>.</p>\n'
        )
        cleaned = rss_mod._clean_newsinlevels_text(raw, 1200)
        self.assertEqual(cleaned, "First paragraph here.\n\nSecond paragraph & more.")
        self.assertNotIn("Difficult words", cleaned)
        self.assertNotIn("appeared first on", cleaned)
        self.assertNotIn("21-12-2026", cleaned)
        truncated = rss_mod._clean_newsinlevels_text(raw, 20)
        self.assertLessEqual(len(truncated), 20)
        self.assertTrue(truncated.endswith("…"))


class SelectionTest(unittest.TestCase):
    def test_full_dry_run_multiple_recommendations_and_english_composition(self) -> None:
        settings = Settings()
        ctx = Context(settings=settings, target_date=date(2026, 12, 21))
        sources = standard_sources()
        responses = standard_responses()
        called: list[str] = []

        def fake_fetch(source: Source, context: Context):
            called.append(source.id)
            value = responses[source.id]
            if isinstance(value, Exception):
                raise value
            return value

        logs: list[str] = []
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as td:
            outdir = Path(td) / "data"
            state_dir = Path(td) / "state"
            with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch), redirect_stdout(out):
                rc = fetch_mod.run_daily(settings, sources, ctx, outdir, state_dir=state_dir, dry_run=True, log=logs.append)
            self.assertEqual(rc, 0)
            self.assertFalse(outdir.exists())
            self.assertFalse(state_dir.exists())

        doc = json.loads(out.getvalue())
        self.assertEqual(len(doc["items"]), 9)
        self.assertEqual(
            [item["category"] for item in doc["items"]],
            ["industry", "industry", "industry", "english", "english", "english", "other", "other", "other"],
        )
        industry = doc["items"][0:3]
        english = doc["items"][3:6]
        other = doc["items"][6:9]

        self.assertEqual(
            [item["title"] for item in industry],
            ["SelectDB 技术分享最新", "SelectDB 用户案例第二", "SelectDB 技术分享第三"],
        )
        self.assertEqual([item["id"] for item in industry], [f"industry-2026-12-21-{i}" for i in (1, 2, 3)])
        self.assertNotIn("doris_blog", called)
        self.assertNotIn("doris_releases", called)

        self.assertEqual([item["title"] for item in other], expected_other_titles(ctx.target_date))
        self.assertEqual([item["id"] for item in other], [f"other-2026-12-21-{i}" for i in (1, 2, 3)])
        chosen_other_id = "sspai" if ctx.target_date.toordinal() % 2 == 0 else "smithsonian"
        self.assertIn(chosen_other_id, called)
        self.assertNotIn("ifanr", called)
        self.assertNotIn("zhihu_daily", called)

        first, second, third = english
        self.assertEqual(first["id"], "english-2026-12-21-1")
        self.assertEqual(first["title"], "The longest night of the year is already turning.")
        self.assertEqual(first["content"], "每日一句 + 每日单词 + 分级短文")
        self.assertEqual(first["source"], "金山词霸每日一句 + Merriam-Webster Word of the Day + News in Levels")
        self.assertEqual(first["tags"], ["每日一句", "每日单词", "分级短文", "Interesting"])
        self.assertEqual(first["extra"]["sentence"]["en"], "The longest night of the year is already turning.")
        self.assertEqual(first["extra"]["word"]["word"], "propitiate")
        self.assertEqual(first["extra"]["article"]["title"], "Diana's black dress sells for millions of dollars")

        self.assertEqual(second["id"], "english-2026-12-21-2")
        self.assertEqual(second["title"], "meticulous")
        self.assertEqual(second["summary"], "very careful")
        self.assertEqual(second["content"], "每日单词 + 分级短文")
        self.assertEqual(second["source"], "Merriam-Webster Word of the Day + News in Levels")
        self.assertEqual(set(second["extra"].keys()), {"word", "article"})
        self.assertEqual(second["extra"]["word"]["word"], "meticulous")
        self.assertEqual(second["extra"]["article"]["title"], "One year since Australia's social media ban")

        self.assertEqual(third["id"], "english-2026-12-21-3")
        self.assertEqual(third["title"], "resilient")
        self.assertEqual(third["extra"]["article"]["title"], "Leaders speak to Putin at G20")
        self.assertEqual(third["content"], "每日单词 + 分级短文")

        for source_id in ("selectdb_blog", "iciba", "mw_wotd", "newsinlevels"):
            self.assertIn(source_id, called)
        self.assertTrue(any("PICK selectdb_blog" in message and "[preferred]" in message for message in logs))
        self.assertTrue(any("rotate" in message for message in logs))

    def test_industry_fallback_order_and_fill(self) -> None:
        settings = Settings()
        ctx = Context(settings=settings, target_date=date(2026, 12, 21))
        sources = [s for s in standard_sources() if s.category == "industry"]
        base = standard_responses()
        product_only = [base["selectdb_blog"][0]]
        tech_a_only = [base["selectdb_blog"][1]]
        mixed = [base["selectdb_blog"][0], base["selectdb_blog"][1]]

        # D1 只有兜底产品动态、D2 成功 → count=1 选 D2
        responses = {"selectdb_blog": product_only, "doris_blog": base["doris_blog"], "doris_releases": []}
        logs: list[str] = []
        with mock.patch.object(fetch_mod, "fetch_source", side_effect=lambda s, c: responses[s.id]):
            items, chosen = fetch_mod._select_industry_items(sources, ctx, set(), set(), 1, logs.append)
        self.assertEqual([item["title"] for item in items], ["Doris 博客文章"])
        self.assertEqual(len(chosen), 1)
        self.assertTrue(any("[fallback]" not in m for m in logs))

        # D1 兜底 + D2/D3 失败 → 才用 D1 产品动态
        def fake_fail_d2(source: Source, context: Context):
            if source.id == "selectdb_blog":
                return product_only
            raise FetchError("down")

        logs = []
        with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fail_d2):
            items, _ = fetch_mod._select_industry_items(sources, ctx, set(), set(), 1, logs.append)
        self.assertEqual([item["title"] for item in items], ["SelectDB 产品动态（最新但属兜底）"])
        self.assertTrue(any("[fallback]" in message for message in logs))

        # 多选补位：D1 仅 1 条 preferred + D2 1 + D3 1 → 取 3 条 [D1, D2, D3]
        responses = {
            "selectdb_blog": mixed,
            "doris_blog": base["doris_blog"],
            "doris_releases": base["doris_releases"],
        }
        called: list[str] = []

        def fake_fill(source: Source, context: Context):
            called.append(source.id)
            return responses[source.id]

        logs = []
        with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fill):
            items, _ = fetch_mod._select_industry_items(sources, ctx, set(), set(), 3, logs.append)
        self.assertEqual(
            [item["title"] for item in items],
            ["SelectDB 技术分享最新", "Doris 博客文章", "Apache Doris 4.2.0 Release"],
        )
        self.assertEqual([item["id"] for item in items], [f"industry-2026-12-21-{i}" for i in (1, 2, 3)])
        self.assertEqual(called, ["selectdb_blog", "doris_blog", "doris_releases"])

    def test_industry_seen_skips_and_reuses(self) -> None:
        settings = Settings()
        ctx = Context(settings=settings, target_date=date(2026, 12, 21))
        sources = [s for s in standard_sources() if s.category == "industry"]
        responses = standard_responses()

        def fake_fetch(source: Source, context: Context):
            return responses[source.id]

        seen_keys = {
            fetch_mod.url_key("https://www.selectdb.com/blog/tech-a"),
            fetch_mod.url_key("https://www.selectdb.com/blog/case-b"),
        }
        logs: list[str] = []
        with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch):
            items, chosen = fetch_mod._select_industry_items(sources, ctx, seen_keys, set(), 2, logs.append)
        self.assertEqual([item["title"] for item in items], ["SelectDB 技术分享第三", "Doris 博客文章"])
        self.assertEqual(len(chosen), 2)
        self.assertTrue(any("skip seen" in message for message in logs))

        all_keys = {
            fetch_mod.url_key(c.url)
            for c in responses["selectdb_blog"] + responses["doris_blog"] + responses["doris_releases"]
        }
        logs = []
        with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch):
            items, _ = fetch_mod._select_industry_items(sources, ctx, all_keys, set(), 2, logs.append)
        self.assertEqual([item["title"] for item in items], ["SelectDB 技术分享最新", "SelectDB 用户案例第二"])
        self.assertEqual(sum("REUSE selectdb_blog" in message for message in logs), 2)

    def test_english_multiple_and_degrade(self) -> None:
        settings = Settings()
        ctx = Context(settings=settings, target_date=date(2026, 12, 21))
        sources = [s for s in standard_sources() if s.category == "english"]
        responses = standard_responses()

        # E1 失败 → 只跳过短文，仍生成 3 条（句/词1，词2，词3）
        def fake_article_down(source: Source, context: Context):
            if source.id == "newsinlevels":
                raise FetchError("article feed down")
            return responses[source.id]

        logs: list[str] = []
        with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_article_down):
            items = fetch_mod._select_english_items(sources, ctx, set(), 3, logs.append)
        self.assertEqual(len(items), 3)
        self.assertEqual(items[0]["content"], "每日一句 + 每日单词")
        self.assertEqual(set(items[0]["extra"].keys()), {"sentence", "word"})
        self.assertEqual(items[1]["title"], "meticulous")
        self.assertEqual(items[1]["content"], "每日单词")
        self.assertEqual(items[1]["source"], "Merriam-Webster Word of the Day")
        self.assertTrue(any("[english:article] newsinlevels" in m and "FAIL" in m for m in logs))

        # E2 失败 → 无每日一句；第 1 条从 propitiate + 短文开始
        def fake_sentence_down(source: Source, context: Context):
            if source.id == "iciba":
                raise FetchError("sentence down")
            return responses[source.id]

        logs = []
        with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_sentence_down):
            items = fetch_mod._select_english_items(sources, ctx, set(), 3, logs.append)
        self.assertEqual(len(items), 3)
        self.assertEqual(items[0]["title"], "propitiate")
        self.assertEqual(items[0]["content"], "每日单词 + 分级短文")
        self.assertEqual(set(items[0]["extra"].keys()), {"word", "article"})

        # 全失败 → []
        logs = []
        with mock.patch.object(fetch_mod, "fetch_source", side_effect=FetchError("all down")):
            items = fetch_mod._select_english_items(sources, ctx, set(), 3, logs.append)
        self.assertEqual(items, [])
        self.assertTrue(any("ALL SOURCES FAILED" in m for m in logs))

    def test_other_rotation_alternates_and_fallback_fills(self) -> None:
        settings = Settings()
        sources = [s for s in standard_sources() if s.category == "other"]
        responses = standard_responses()

        for target in (date(2026, 12, 21), date(2026, 12, 22)):
            ctx = Context(settings=settings, target_date=target)
            called: list[str] = []

            def fake_fetch(source: Source, context: Context):
                called.append(source.id)
                return responses[source.id]

            logs: list[str] = []
            with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch):
                items = fetch_mod._select_other_items(sources, ctx, set(), 3, logs.append)
            expected_id = "sspai" if target.toordinal() % 2 == 0 else "smithsonian"
            self.assertEqual([item["title"] for item in items], expected_other_titles(target))
            self.assertEqual(called, [expected_id])
            self.assertTrue(any("rotate" in m for m in logs))
        self.assertNotEqual(expected_other_titles(date(2026, 12, 21)), expected_other_titles(date(2026, 12, 22)))

        # 轮换源失败 → ifanr → zhihu 补齐（count=2，ifanr 1 条 + zhihu 1 条）
        ctx = Context(settings=settings, target_date=date(2026, 12, 21))
        chosen_id = "sspai" if ctx.target_date.toordinal() % 2 == 0 else "smithsonian"
        other_rotate = "smithsonian" if chosen_id == "sspai" else "sspai"
        responses2 = {
            chosen_id: FetchError("rotate down"),
            "ifanr": responses["ifanr"],
            "zhihu_daily": responses["zhihu_daily"],
            other_rotate: responses[other_rotate],
        }
        called = []
        logs = []

        def fake_fallback(source: Source, context: Context):
            called.append(source.id)
            value = responses2[source.id]
            if isinstance(value, Exception):
                raise value
            return value

        with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fallback):
            items = fetch_mod._select_other_items(sources, ctx, set(), 2, logs.append)
        self.assertEqual([item["title"] for item in items], ["爱范儿文章", "知乎日报文章"])
        self.assertEqual([item["id"] for item in items], ["other-2026-12-21-1", "other-2026-12-21-2"])
        self.assertEqual(called, [chosen_id, "ifanr", "zhihu_daily"])
        self.assertNotIn(other_rotate, called)

    def test_dedupe_skips_duplicate_url_and_title_then_falls_back(self) -> None:
        settings = Settings()
        ctx = Context(settings=settings, target_date=date(2026, 12, 21))
        sources = [
            make_source(id="ifanr", category="other", priority=30, group="fallback"),
            make_source(id="zhihu_daily", category="other", priority=40, group="fallback"),
        ]
        responses = {
            "ifanr": [
                make_candidate(source_id="ifanr", category="other", title="不同标题", url="https://example.com/article?utm_source=rss"),
                make_candidate(source_id="ifanr", category="other", title="  Same   Title ", url="https://example.com/other-url"),
                make_candidate(source_id="ifanr", category="other", title="全新标题", url="https://example.com/fresh"),
            ],
            "zhihu_daily": [
                make_candidate(source_id="zhihu_daily", category="other", title="二源标题", url="https://example.com/fallback")
            ],
        }
        called: list[str] = []

        def fake_fetch(source: Source, context: Context):
            called.append(source.id)
            return responses[source.id]

        seen = {
            ("url", fetch_mod.url_key("https://example.com/article")),
            ("title", fetch_mod.title_key("same title")),
        }
        logs: list[str] = []
        with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch):
            items = fetch_mod._select_other_items(sources, ctx, seen, 1, logs.append)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "全新标题")
        self.assertEqual(items[0]["url"], "https://example.com/fresh")
        self.assertEqual(called, ["ifanr"])
        self.assertEqual(sum("skip duplicate" in message for message in logs), 2)

        seen2 = {("url", fetch_mod.url_key("https://example.com/article"))}
        responses_only_dup = {
            "ifanr": [responses["ifanr"][0]],
            "zhihu_daily": responses["zhihu_daily"],
        }
        called.clear()
        logs = []

        def fake_fetch2(source: Source, context: Context):
            called.append(source.id)
            return responses_only_dup[source.id]

        with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch2):
            items2 = fetch_mod._select_other_items(sources, ctx, seen2, 1, logs.append)
        self.assertEqual([item["title"] for item in items2], ["二源标题"])
        self.assertEqual(called, ["ifanr", "zhihu_daily"])


class StorageTest(unittest.TestCase):
    def test_upsert_day_file_is_idempotent_and_updates_on_change(self) -> None:
        items = [
            {
                "id": "industry-2026-12-21-1",
                "category": "industry",
                "title": "标题",
                "summary": "摘要",
                "content": "",
                "url": "https://example.com/a",
                "source": "源",
                "published_at": None,
                "language": "zh",
                "tags": [],
                "extra": {},
            }
        ]
        with tempfile.TemporaryDirectory() as td:
            outdir = Path(td)
            day_path = outdir / "2026-12-21.json"
            self.assertTrue(fetch_mod.upsert_day_file(day_path, "2026-12-21", items, "2026-12-21T06:00:00+08:00"))
            first_text = day_path.read_text(encoding="utf-8")
            self.assertEqual(json.loads(first_text)["items"], items)
            self.assertEqual(list(outdir.glob("*.tmp")), [])

            with mock.patch.object(fetch_mod, "atomic_write_text") as writer:
                self.assertFalse(fetch_mod.upsert_day_file(day_path, "2026-12-21", items, "2026-12-21T07:00:00+08:00"))
                writer.assert_not_called()
            self.assertEqual(day_path.read_text(encoding="utf-8"), first_text)

            changed_items = [dict(items[0], title="新标题")]
            self.assertTrue(fetch_mod.upsert_day_file(day_path, "2026-12-21", changed_items, "2026-12-21T07:00:00+08:00"))
            updated_doc = json.loads(day_path.read_text(encoding="utf-8"))
            self.assertEqual(updated_doc["items"], changed_items)
            self.assertEqual(updated_doc["generated_at"], "2026-12-21T07:00:00+08:00")

    def test_retention_keeps_cutoff_day_and_deletes_older(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            outdir = Path(td)
            for name in ("2026-11-21.json", "2026-11-22.json", "2026-12-21.json", "index.json", "notes.txt"):
                (outdir / name).write_text("{}", encoding="utf-8")
            removed = fetch_mod.apply_retention(outdir, 30, date(2026, 12, 21))
            self.assertEqual(removed, ["2026-11-21.json"])
            self.assertFalse((outdir / "2026-11-21.json").exists())
            for kept in ("2026-11-22.json", "2026-12-21.json", "index.json", "notes.txt"):
                self.assertTrue((outdir / kept).exists(), kept)

    def test_index_is_deterministic_uses_primary_title_and_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            outdir = Path(td)
            items21 = [
                {"id": f"industry-2026-12-21-{i}", "category": "industry", "title": f"行业{i}"} for i in (1, 2, 3)
            ] + [
                {"id": "english-2026-12-21-1", "category": "english", "title": "英语主条"},
                {"id": "other-2026-12-21-1", "category": "other", "title": "杂谈主条"},
                {"id": "other-2026-12-21-2", "category": "other", "title": "杂谈次条"},
            ]
            day21 = fetch_mod.build_day_document("2026-12-21", items21, "2026-12-21T06:00:00+08:00")
            fetch_mod.atomic_write_text(outdir / "2026-12-21.json", fetch_mod.dump_json(day21))
            (outdir / "broken.json").write_text("{", encoding="utf-8")

            index = fetch_mod.build_index(outdir)
            self.assertIsNotNone(index)
            assert index is not None
            self.assertEqual(index["latest_date"], "2026-12-21")
            self.assertEqual(index["days"][0]["categories"], ["industry", "english", "other"])
            self.assertEqual(
                index["days"][0]["titles"],
                {"industry": "行业1", "english": "英语主条", "other": "杂谈主条"},
            )
            self.assertNotIn("generated_at", index)
            self.assertTrue(fetch_mod.write_index_if_changed(outdir, index))
            self.assertFalse(fetch_mod.write_index_if_changed(outdir, index))

    def test_seen_update_idempotent_and_normalize_prunes(self) -> None:
        settings = Settings(seen_max_items=2, seen_max_days=180)
        candidate_a = make_candidate(
            source_id="selectdb_blog",
            category="industry",
            title="文章 A",
            url="https://www.selectdb.com/blog/tech-a",
            source="SelectDB 博客",
            tags=["技术分享"],
        )
        candidate_b = make_candidate(
            source_id="selectdb_blog",
            category="industry",
            title="文章 B",
            url="https://www.selectdb.com/blog/case-b",
            source="SelectDB 博客",
            tags=["用户案例"],
        )
        logs: list[str] = []
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td)
            self.assertTrue(
                fetch_mod.update_seen(state_dir, {}, [candidate_a, candidate_b], "2026-12-21", settings, logs.append, today=date(2026, 12, 21))
            )
            seen_file = state_dir / "seen.json"
            doc = json.loads(seen_file.read_text(encoding="utf-8"))
            self.assertEqual(doc["schema_version"], 1)
            key_a = fetch_mod.url_key(candidate_a.url)
            self.assertIn(key_a, doc["items"])
            self.assertEqual(doc["items"][key_a]["date"], "2026-12-21")
            self.assertEqual(len(fetch_mod.load_seen(state_dir)), 2)

            loaded = fetch_mod.load_seen(state_dir)
            first_text = seen_file.read_text(encoding="utf-8")
            logs = []
            with mock.patch.object(fetch_mod, "atomic_write_text") as writer:
                self.assertFalse(
                    fetch_mod.update_seen(state_dir, loaded, [candidate_a, candidate_b], "2026-12-21", settings, logs.append, today=date(2026, 12, 21))
                )
                writer.assert_not_called()
            self.assertEqual(seen_file.read_text(encoding="utf-8"), first_text)
            self.assertTrue(any("unchanged" in m for m in logs))

            entries = {
                "https://example.com/1": {"source_id": "s", "category": "industry", "date": "2026-12-01", "title": "1"},
                "https://example.com/2": {"source_id": "s", "category": "industry", "date": "2026-12-02", "title": "2"},
                "https://example.com/3": {"source_id": "s", "category": "industry", "date": "2026-12-03", "title": "3"},
            }
            normalized = fetch_mod.normalize_seen(entries, max_items=2, max_days=180, today=date(2026, 12, 21))
            self.assertEqual(set(normalized.keys()), {"https://example.com/2", "https://example.com/3"})

            old = {
                "https://example.com/old": {"source_id": "s", "category": "industry", "date": "2025-01-01", "title": "old"},
                "https://example.com/new": {"source_id": "s", "category": "industry", "date": "2026-12-21", "title": "new"},
            }
            normalized2 = fetch_mod.normalize_seen(old, max_items=10, max_days=180, today=date(2026, 12, 21))
            self.assertEqual(set(normalized2.keys()), {"https://example.com/new"})

        self.assertEqual(fetch_mod.effective_seen_keys({key_a: {"date": "2026-12-21"}}, "2026-12-21"), set())
        self.assertEqual(fetch_mod.effective_seen_keys({key_a: {"date": "2026-12-20"}}, "2026-12-21"), {key_a})


class RunDailyTest(unittest.TestCase):
    def test_all_sources_failed_exits_nonzero_and_changes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            outdir = Path(td) / "data"
            state_dir = Path(td) / "state"
            outdir.mkdir()
            sentinel = outdir / "2026-12-21.json"
            sentinel.write_text('{"keep": true}', encoding="utf-8")
            before = {path.name: path.read_text(encoding="utf-8") for path in outdir.iterdir()}
            settings = Settings()
            ctx = Context(settings=settings, target_date=date(2026, 12, 21))
            logs: list[str] = []
            with mock.patch.object(fetch_mod, "fetch_source", side_effect=FetchError("network down")):
                rc = fetch_mod.run_daily(
                    settings, standard_sources(), ctx, outdir, state_dir=state_dir, cleanup=True, log=logs.append
                )
            self.assertEqual(rc, 1)
            after = {path.name: path.read_text(encoding="utf-8") for path in outdir.iterdir()}
            self.assertEqual(before, after)
            self.assertFalse((state_dir / "seen.json").exists())
            self.assertTrue(any("all enabled sources failed" in message for message in logs))

    def test_run_daily_writes_idempotent_cleans_and_seen_rotates(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            outdir = Path(td) / "data"
            state_dir = Path(td) / "state"
            outdir.mkdir()
            old_keep = {
                "schema_version": 1,
                "date": "2026-11-22",
                "generated_at": "2026-11-22T06:00:00+08:00",
                "items": [
                    {
                        "id": "industry-2026-11-22-1",
                        "category": "industry",
                        "title": "旧但保留",
                        "summary": "",
                        "content": "",
                        "url": "https://example.com/old",
                        "source": "源",
                        "published_at": None,
                        "language": "zh",
                        "tags": [],
                        "extra": {},
                    }
                ],
            }
            fetch_mod.atomic_write_text(outdir / "2026-11-21.json", fetch_mod.dump_json({"date": "2026-11-21", "items": []}))
            fetch_mod.atomic_write_text(outdir / "2026-11-22.json", fetch_mod.dump_json(old_keep))
            fetch_mod.atomic_write_text(outdir / "notes.txt", "keep me")

            settings = Settings()
            responses = standard_responses()

            def fake_fetch(source: Source, context: Context):
                return responses[source.id]

            ctx1 = Context(settings=settings, target_date=date(2026, 12, 21))
            logs1: list[str] = []
            with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch), mock.patch.object(
                fetch_mod, "today_shanghai", return_value=date(2026, 12, 21)
            ):
                rc1 = fetch_mod.run_daily(
                    settings, standard_sources(), ctx1, outdir, state_dir=state_dir, cleanup=True, log=logs1.append
                )
            self.assertEqual(rc1, 0)
            self.assertFalse((outdir / "2026-11-21.json").exists())
            self.assertTrue((outdir / "2026-11-22.json").exists())
            self.assertTrue((outdir / "notes.txt").exists())

            day1_path = outdir / "2026-12-21.json"
            index_path = outdir / "index.json"
            day1_doc = json.loads(day1_path.read_text(encoding="utf-8"))
            self.assertEqual(len(day1_doc["items"]), 9)
            self.assertEqual(
                [item["category"] for item in day1_doc["items"]],
                ["industry", "industry", "industry", "english", "english", "english", "other", "other", "other"],
            )
            self.assertEqual(
                [item["title"] for item in day1_doc["items"][0:3]],
                ["SelectDB 技术分享最新", "SelectDB 用户案例第二", "SelectDB 技术分享第三"],
            )
            self.assertEqual(
                [item["title"] for item in day1_doc["items"][6:9]],
                expected_other_titles(date(2026, 12, 21)),
            )
            index1 = json.loads(index_path.read_text(encoding="utf-8"))
            self.assertEqual(index1["latest_date"], "2026-12-21")
            self.assertEqual([d["date"] for d in index1["days"]], ["2026-12-21", "2026-11-22"])
            self.assertEqual(index1["days"][0]["titles"]["industry"], "SelectDB 技术分享最新")

            seen1 = fetch_mod.load_seen(state_dir)
            self.assertEqual(len(seen1), 3)
            for slug in ("tech-a", "case-b", "tech-c"):
                key = fetch_mod.url_key(f"https://www.selectdb.com/blog/{slug}")
                self.assertIn(key, seen1)
                self.assertEqual(seen1[key]["date"], "2026-12-21")
            self.assertTrue(any("remove 2026-11-21.json" in m for m in logs1))

            # 同日重跑：日文件/index/seen 均不变
            first_day_text = day1_path.read_text(encoding="utf-8")
            first_index_text = index_path.read_text(encoding="utf-8")
            first_seen_text = (state_dir / "seen.json").read_text(encoding="utf-8")
            logs2: list[str] = []
            with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch), mock.patch.object(
                fetch_mod, "today_shanghai", return_value=date(2026, 12, 21)
            ):
                rc2 = fetch_mod.run_daily(
                    settings, standard_sources(), ctx1, outdir, state_dir=state_dir, cleanup=True, log=logs2.append
                )
            self.assertEqual(rc2, 0)
            self.assertEqual(day1_path.read_text(encoding="utf-8"), first_day_text)
            self.assertEqual(index_path.read_text(encoding="utf-8"), first_index_text)
            self.assertEqual((state_dir / "seen.json").read_text(encoding="utf-8"), first_seen_text)
            self.assertTrue(any("unchanged (skipped)" in m for m in logs2))
            self.assertTrue(any("[seen] unchanged" in m for m in logs2))

            # 次日：industry 跳过已读，依次取 D2 → D3 → D1 兜底；杂谈轮到另一源；11-22 被清理
            ctx2 = Context(settings=settings, target_date=date(2026, 12, 22))
            logs3: list[str] = []
            with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch), mock.patch.object(
                fetch_mod, "today_shanghai", return_value=date(2026, 12, 22)
            ):
                rc3 = fetch_mod.run_daily(
                    settings, standard_sources(), ctx2, outdir, state_dir=state_dir, cleanup=True, log=logs3.append
                )
            self.assertEqual(rc3, 0)
            day2_doc = json.loads((outdir / "2026-12-22.json").read_text(encoding="utf-8"))
            self.assertEqual(len(day2_doc["items"]), 9)
            self.assertEqual(
                [item["title"] for item in day2_doc["items"][0:3]],
                ["Doris 博客文章", "Apache Doris 4.2.0 Release", "SelectDB 产品动态（最新但属兜底）"],
            )
            self.assertEqual(
                [item["title"] for item in day2_doc["items"][6:9]],
                expected_other_titles(date(2026, 12, 22)),
            )
            self.assertNotEqual(expected_other_titles(date(2026, 12, 21)), expected_other_titles(date(2026, 12, 22)))
            self.assertEqual(len(fetch_mod.load_seen(state_dir)), 6)
            self.assertFalse((outdir / "2026-11-22.json").exists())
            index3 = json.loads(index_path.read_text(encoding="utf-8"))
            self.assertEqual(index3["latest_date"], "2026-12-22")
            self.assertEqual([d["date"] for d in index3["days"]], ["2026-12-22", "2026-12-21"])

    def test_repo_config_loads_final_sources(self) -> None:
        settings, sources = fetch_mod.load_config(fetch_mod.DEFAULT_CONFIG)
        self.assertEqual(settings.keep_days, 30)
        self.assertEqual(settings.summary_max_chars, 200)
        self.assertEqual(settings.article_max_chars, 1200)
        self.assertEqual(settings.recommendations_per_category, 3)
        self.assertEqual(settings.state_dir, "state")
        self.assertEqual(len(sources), 10)
        self.assertTrue(all(source.enabled for source in sources))
        self.assertTrue(all(source.timeout == 15 for source in sources))
        by_id = {source.id: source for source in sources}
        self.assertEqual(by_id["selectdb_blog"].adapter_name, "selectdb_blog")
        self.assertEqual(by_id["doris_releases"].adapter_name, "doris_releases")
        self.assertEqual(by_id["newsinlevels"].role, "article")
        self.assertEqual(by_id["iciba"].role, "sentence")
        self.assertEqual(by_id["mw_wotd"].role, "word")
        self.assertEqual(by_id["sspai"].group, "rotate")
        self.assertEqual(by_id["smithsonian"].group, "rotate")
        self.assertEqual(by_id["ifanr"].group, "fallback")
        self.assertEqual(by_id["zhihu_daily"].group, "fallback")


if __name__ == "__main__":
    unittest.main()
