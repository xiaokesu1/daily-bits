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
        published_at="2026-12-21T08:00:00+08:00",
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


def standard_responses() -> dict:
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
                title="propitiate",
                summary="to appease",
                url="https://www.merriam-webster.com/word-of-the-day/propitiate-2026-12-21",
                source="Merriam-Webster Word of the Day",
                language="en",
                tags=["每日单词"],
                extra={"word": {"word": "propitiate", "definition_en": "to appease"}},
            )
        ],
        "newsinlevels": [
            make_candidate(
                source_id="newsinlevels",
                category="english",
                role="article",
                title="Diana's black dress sells for millions of dollars",
                summary="A short graded news article excerpt",
                url="https://www.newsinlevels.com/products/dianas-black-dress-sells-for-millions-of-dollars-level-2/",
                source="News in Levels",
                language="en",
                tags=["分级短文", "Interesting"],
                extra={
                    "article": {
                        "level": 2,
                        "title": "Diana's black dress sells for millions of dollars",
                        "text": "Paragraph one.\n\nParagraph two.",
                        "url": "https://www.newsinlevels.com/products/dianas-black-dress-sells-for-millions-of-dollars-level-2/",
                    }
                },
            )
        ],
        "sspai": [
            make_candidate(
                source_id="sspai",
                category="other",
                title="少数派文章",
                summary="少数派摘要",
                url="https://sspai.com/post/1",
                source="少数派",
            )
        ],
        "smithsonian": [
            make_candidate(
                source_id="smithsonian",
                category="other",
                title="Smithsonian Article",
                summary="Smithsonian summary",
                url="https://www.smithsonianmag.com/smart-news/example-180990087/",
                source="Smithsonian Magazine",
                language="en",
            )
        ],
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
    def test_industry_preferred_beats_newer_fallback_and_full_dry_run(self) -> None:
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
        self.assertEqual([item["category"] for item in doc["items"]], ["industry", "english", "other"])
        industry, english, other = doc["items"]

        self.assertEqual(industry["title"], "SelectDB 技术分享最新")
        self.assertNotIn("doris_blog", called)
        self.assertNotIn("doris_releases", called)

        rotate_index = ctx.target_date.toordinal() % 2
        expected_other_title = "少数派文章" if rotate_index == 0 else "Smithsonian Article"
        self.assertEqual(other["title"], expected_other_title)
        self.assertNotIn("ifanr", called)
        self.assertNotIn("zhihu_daily", called)

        self.assertEqual(english["id"], "english-2026-12-21")
        self.assertEqual(english["title"], "The longest night of the year is already turning.")
        self.assertEqual(english["content"], "每日一句 + 每日单词 + 分级短文")
        self.assertEqual(
            english["source"],
            "金山词霸每日一句 + Merriam-Webster Word of the Day + News in Levels",
        )
        self.assertEqual(english["tags"], ["每日一句", "每日单词", "分级短文", "Interesting"])
        self.assertEqual(english["extra"]["sentence"]["en"], "The longest night of the year is already turning.")
        self.assertEqual(english["extra"]["word"]["word"], "propitiate")
        self.assertEqual(english["extra"]["article"]["level"], 2)
        self.assertEqual(english["extra"]["article"]["text"], "Paragraph one.\n\nParagraph two.")
        for source_id in ("selectdb_blog", "iciba", "mw_wotd", "newsinlevels"):
            self.assertIn(source_id, called)
        self.assertTrue(any("PICK selectdb_blog" in message and "[preferred]" in message for message in logs))
        self.assertTrue(any("rotate" in message for message in logs))

    def test_industry_fallback_order_d1_fallback_after_d2_and_d3(self) -> None:
        settings = Settings()
        ctx = Context(settings=settings, target_date=date(2026, 12, 21))
        sources = [s for s in standard_sources() if s.category == "industry"]
        base = standard_responses()

        # D1 仅剩兜底（产品动态），D2 成功 → 选 D2
        only_fallback = [
            make_candidate(
                source_id="selectdb_blog",
                category="industry",
                title="SelectDB 产品动态",
                url="https://www.selectdb.com/blog/product-c",
                source="SelectDB 博客",
                tags=["产品动态"],
            )
        ]
        responses = {"selectdb_blog": only_fallback, "doris_blog": base["doris_blog"], "doris_releases": []}
        logs: list[str] = []
        with mock.patch.object(fetch_mod, "fetch_source", side_effect=lambda s, c: responses[s.id]):
            item, chosen = fetch_mod._select_industry_item(sources, ctx, set(), set(), logs.append)
        self.assertIsNotNone(item)
        assert item is not None and chosen is not None
        self.assertEqual(item["title"], "Doris 博客文章")
        self.assertEqual(chosen.source_id, "doris_blog")

        # D1 兜底 + D2 失败 + D3 成功 → 选 D3
        responses = {
            "selectdb_blog": only_fallback,
            "doris_blog": FetchError("down"),
            "doris_releases": base["doris_releases"],
        }
        logs = []

        def fake_fetch_d3(source: Source, context: Context):
            value = responses[source.id]
            if isinstance(value, Exception):
                raise value
            return value

        with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch_d3):
            item, chosen = fetch_mod._select_industry_item(sources, ctx, set(), set(), logs.append)
        self.assertIsNotNone(item)
        assert item is not None and chosen is not None
        self.assertEqual(chosen.source_id, "doris_releases")

        # D1 兜底 + D2/D3 都失败 → 才用 D1 产品动态
        responses = {
            "selectdb_blog": only_fallback,
            "doris_blog": FetchError("down"),
            "doris_releases": FetchError("down"),
        }
        logs = []
        with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch_d3):
            item, chosen = fetch_mod._select_industry_item(sources, ctx, set(), set(), logs.append)
        self.assertIsNotNone(item)
        assert item is not None and chosen is not None
        self.assertEqual(item["title"], "SelectDB 产品动态")
        self.assertEqual(chosen.source_id, "selectdb_blog")
        self.assertTrue(any("[fallback]" in message for message in logs))

    def test_industry_seen_skips_then_reuses_latest_when_all_seen(self) -> None:
        settings = Settings()
        ctx = Context(settings=settings, target_date=date(2026, 12, 21))
        sources = [s for s in standard_sources() if s.category == "industry"]
        responses = standard_responses()

        def fake_fetch(source: Source, context: Context):
            return responses[source.id]

        tech_key = fetch_mod.url_key("https://www.selectdb.com/blog/tech-a")
        logs: list[str] = []
        with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch):
            item, chosen = fetch_mod._select_industry_item(sources, ctx, {tech_key}, set(), logs.append)
        self.assertIsNotNone(item)
        assert item is not None
        self.assertEqual(item["title"], "SelectDB 用户案例第二")
        self.assertTrue(any("skip seen" in message for message in logs))

        # 所有候选都 seen → REUSE（最新一条，即产品动态）
        all_keys = {
            fetch_mod.url_key(c.url)
            for c in responses["selectdb_blog"] + responses["doris_blog"] + responses["doris_releases"]
        }
        logs = []
        with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch):
            item, chosen = fetch_mod._select_industry_item(sources, ctx, all_keys, set(), logs.append)
        self.assertIsNotNone(item)
        assert item is not None and chosen is not None
        self.assertEqual(item["title"], "SelectDB 产品动态（最新但属兜底）")
        self.assertTrue(any("REUSE selectdb_blog" in message for message in logs))

    def test_english_degrades_when_article_or_all_fail(self) -> None:
        settings = Settings()
        ctx = Context(settings=settings, target_date=date(2026, 12, 21))
        sources = [s for s in standard_sources() if s.category == "english"]
        responses = standard_responses()

        def fake_article_down(source: Source, context: Context):
            if source.id == "newsinlevels":
                raise FetchError("article feed down")
            return responses[source.id]

        logs: list[str] = []
        with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_article_down):
            item = fetch_mod._select_english_item(sources, ctx, set(), logs.append)
        self.assertIsNotNone(item)
        assert item is not None
        self.assertEqual(item["content"], "每日一句 + 每日单词")
        self.assertEqual(set(item["extra"].keys()), {"sentence", "word"})
        self.assertEqual(item["source"], "金山词霸每日一句 + Merriam-Webster Word of the Day")
        self.assertTrue(any("[english:article] newsinlevels" in m and "FAIL" in m for m in logs))

        logs = []
        with mock.patch.object(fetch_mod, "fetch_source", side_effect=FetchError("all down")):
            item = fetch_mod._select_english_item(sources, ctx, set(), logs.append)
        self.assertIsNone(item)
        self.assertTrue(any("ALL SOURCES FAILED" in m for m in logs))

    def test_other_rotation_alternates_and_falls_back(self) -> None:
        settings = Settings()
        sources = [s for s in standard_sources() if s.category == "other"]
        responses = standard_responses()
        called: list[str] = []

        def fake_fetch(source: Source, context: Context):
            called.append(source.id)
            value = responses[source.id]
            if isinstance(value, Exception):
                raise value
            return value

        titles = []
        for target in (date(2026, 12, 21), date(2026, 12, 22)):
            ctx = Context(settings=settings, target_date=target)
            called.clear()
            logs: list[str] = []
            with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch):
                item = fetch_mod._select_other_item(sources, ctx, set(), logs.append)
            self.assertIsNotNone(item)
            assert item is not None
            titles.append(item["title"])
            expected_id = "sspai" if target.toordinal() % 2 == 0 else "smithsonian"
            self.assertEqual(called, [expected_id])
            self.assertTrue(any("rotate" in m for m in logs))
        self.assertEqual(set(titles), {"少数派文章", "Smithsonian Article"})

        # 轮换源失败 → ifanr → zhihu 兜底；不请求未选中的轮换源
        ctx = Context(settings=settings, target_date=date(2026, 12, 21))
        chosen_id = "sspai" if ctx.target_date.toordinal() % 2 == 0 else "smithsonian"
        other_rotate = "smithsonian" if chosen_id == "sspai" else "sspai"
        responses2 = {
            chosen_id: FetchError("rotate down"),
            "ifanr": FetchError("ifanr down"),
            "zhihu_daily": standard_responses()["zhihu_daily"],
            other_rotate: standard_responses()[other_rotate],
        }
        called.clear()
        logs = []

        def fake_fallback(source: Source, context: Context):
            called.append(source.id)
            value = responses2[source.id]
            if isinstance(value, Exception):
                raise value
            return value

        with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fallback):
            item = fetch_mod._select_other_item(sources, ctx, set(), logs.append)
        self.assertIsNotNone(item)
        assert item is not None
        self.assertEqual(item["title"], "知乎日报文章")
        self.assertEqual(called, [chosen_id, "ifanr", "zhihu_daily"])
        self.assertNotIn(other_rotate, called)

        # 轮换源失败 → ifanr 成功，不再请求 zhihu / 未选中轮换源
        responses3 = {
            chosen_id: FetchError("rotate down"),
            "ifanr": standard_responses()["ifanr"],
            "zhihu_daily": standard_responses()["zhihu_daily"],
            other_rotate: standard_responses()[other_rotate],
        }
        called.clear()
        logs = []

        def fake_fallback_ifanr(source: Source, context: Context):
            called.append(source.id)
            value = responses3[source.id]
            if isinstance(value, Exception):
                raise value
            return value

        with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fallback_ifanr):
            item = fetch_mod._select_other_item(sources, ctx, set(), logs.append)
        self.assertIsNotNone(item)
        assert item is not None
        self.assertEqual(item["title"], "爱范儿文章")
        self.assertEqual(called, [chosen_id, "ifanr"])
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
            item = fetch_mod._select_other_item(sources, ctx, seen, logs.append)
        self.assertIsNotNone(item)
        assert item is not None
        self.assertEqual(item["title"], "全新标题")
        self.assertEqual(item["url"], "https://example.com/fresh")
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
            item2 = fetch_mod._select_other_item(sources, ctx, seen2, logs.append)
        self.assertIsNotNone(item2)
        assert item2 is not None
        self.assertEqual(item2["title"], "二源标题")
        self.assertEqual(called, ["ifanr", "zhihu_daily"])


class StorageTest(unittest.TestCase):
    def test_upsert_day_file_is_idempotent_and_updates_on_change(self) -> None:
        items = [
            {
                "id": "industry-2026-12-21",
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
            self.assertTrue(
                fetch_mod.upsert_day_file(day_path, "2026-12-21", items, "2026-12-21T06:00:00+08:00")
            )
            first_text = day_path.read_text(encoding="utf-8")
            first_doc = json.loads(first_text)
            self.assertEqual(first_doc["generated_at"], "2026-12-21T06:00:00+08:00")
            self.assertEqual(first_doc["items"], items)
            self.assertEqual(list(outdir.glob("*.tmp")), [])

            with mock.patch.object(fetch_mod, "atomic_write_text") as writer:
                self.assertFalse(
                    fetch_mod.upsert_day_file(day_path, "2026-12-21", items, "2026-12-21T07:00:00+08:00")
                )
                writer.assert_not_called()
            self.assertEqual(day_path.read_text(encoding="utf-8"), first_text)

            changed_items = [dict(items[0], title="新标题")]
            self.assertTrue(
                fetch_mod.upsert_day_file(day_path, "2026-12-21", changed_items, "2026-12-21T07:00:00+08:00")
            )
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

    def test_index_is_deterministic_sorted_and_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            outdir = Path(td)
            day20 = fetch_mod.build_day_document(
                "2026-12-20",
                [
                    {
                        "id": "industry-2026-12-20",
                        "category": "industry",
                        "title": "昨日行业",
                        "summary": "",
                        "content": "",
                        "url": "https://example.com/20",
                        "source": "源",
                        "published_at": None,
                        "language": "zh",
                        "tags": [],
                        "extra": {},
                    }
                ],
                "2026-12-20T06:00:00+08:00",
            )
            items21 = [
                {"id": f"{cat}-2026-12-21", "category": cat, "title": f"{cat} 标题"}
                for cat in ("industry", "english", "other")
            ]
            day21 = fetch_mod.build_day_document("2026-12-21", items21, "2026-12-21T06:00:00+08:00")
            fetch_mod.atomic_write_text(outdir / "2026-12-20.json", fetch_mod.dump_json(day20))
            fetch_mod.atomic_write_text(outdir / "2026-12-21.json", fetch_mod.dump_json(day21))
            (outdir / "broken.json").write_text("{", encoding="utf-8")

            index = fetch_mod.build_index(outdir)
            self.assertIsNotNone(index)
            assert index is not None
            self.assertEqual(index["schema_version"], 1)
            self.assertEqual(index["latest_date"], "2026-12-21")
            self.assertEqual([day["date"] for day in index["days"]], ["2026-12-21", "2026-12-20"])
            self.assertEqual(index["days"][0]["categories"], ["industry", "english", "other"])
            self.assertEqual(
                index["days"][0]["titles"],
                {"industry": "industry 标题", "english": "english 标题", "other": "other 标题"},
            )
            self.assertNotIn("generated_at", index)
            self.assertNotIn("generated_at", index["days"][0])

            self.assertTrue(fetch_mod.write_index_if_changed(outdir, index))
            self.assertFalse(fetch_mod.write_index_if_changed(outdir, index))
            self.assertEqual(fetch_mod.build_index(outdir), index)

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
                fetch_mod.update_seen(state_dir, {}, candidate_a, "2026-12-21", settings, logs.append, today=date(2026, 12, 21))
            )
            seen_file = state_dir / "seen.json"
            self.assertTrue(seen_file.exists())
            doc = json.loads(seen_file.read_text(encoding="utf-8"))
            self.assertEqual(doc["schema_version"], 1)
            key_a = fetch_mod.url_key(candidate_a.url)
            self.assertIn(key_a, doc["items"])
            self.assertEqual(doc["items"][key_a]["source_id"], "selectdb_blog")
            self.assertEqual(doc["items"][key_a]["date"], "2026-12-21")

            loaded = fetch_mod.load_seen(state_dir)
            first_text = seen_file.read_text(encoding="utf-8")
            with mock.patch.object(fetch_mod, "atomic_write_text") as writer:
                self.assertFalse(
                    fetch_mod.update_seen(state_dir, loaded, candidate_a, "2026-12-21", settings, logs.append, today=date(2026, 12, 21))
                )
                writer.assert_not_called()
            self.assertEqual(seen_file.read_text(encoding="utf-8"), first_text)
            self.assertTrue(any("unchanged" in m for m in logs))

            self.assertTrue(
                fetch_mod.update_seen(state_dir, loaded, candidate_b, "2026-12-21", settings, logs.append, today=date(2026, 12, 21))
            )
            self.assertEqual(len(fetch_mod.load_seen(state_dir)), 2)

            # 超过 seen_max_items 时按日期保留最新 2 条
            entries = {
                "https://example.com/1": {"source_id": "s", "category": "industry", "date": "2026-12-01", "title": "1"},
                "https://example.com/2": {"source_id": "s", "category": "industry", "date": "2026-12-02", "title": "2"},
                "https://example.com/3": {"source_id": "s", "category": "industry", "date": "2026-12-03", "title": "3"},
            }
            normalized = fetch_mod.normalize_seen(entries, max_items=2, max_days=180, today=date(2026, 12, 21))
            self.assertEqual(set(normalized.keys()), {"https://example.com/2", "https://example.com/3"})

            # 超过 seen_max_days 的旧记录被清理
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
                        "id": "industry-2026-11-22",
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

            # Day 1 (2026-12-21)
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
            self.assertEqual([item["category"] for item in day1_doc["items"]], ["industry", "english", "other"])
            self.assertEqual(day1_doc["items"][0]["title"], "SelectDB 技术分享最新")
            self.assertEqual(day1_doc["items"][1]["content"], "每日一句 + 每日单词 + 分级短文")
            rotate_index_day1 = date(2026, 12, 21).toordinal() % 2
            self.assertEqual(
                day1_doc["items"][2]["title"],
                "少数派文章" if rotate_index_day1 == 0 else "Smithsonian Article",
            )
            index1 = json.loads(index_path.read_text(encoding="utf-8"))
            self.assertEqual(index1["latest_date"], "2026-12-21")
            self.assertEqual([d["date"] for d in index1["days"]], ["2026-12-21", "2026-11-22"])
            seen1 = fetch_mod.load_seen(state_dir)
            self.assertIn(fetch_mod.url_key("https://www.selectdb.com/blog/tech-a"), seen1)
            self.assertEqual(seen1[fetch_mod.url_key("https://www.selectdb.com/blog/tech-a")]["date"], "2026-12-21")
            self.assertTrue(any("remove 2026-11-21.json" in m for m in logs1))

            # Day 1 rerun (same day) → stable day/index/seen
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

            # Day 2 (2026-12-22) → industry 换下一个未读（用户案例），杂谈轮到另一源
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
            self.assertEqual(day2_doc["items"][0]["title"], "SelectDB 用户案例第二")
            rotate_index_day2 = date(2026, 12, 22).toordinal() % 2
            self.assertEqual(
                day2_doc["items"][2]["title"],
                "少数派文章" if rotate_index_day2 == 0 else "Smithsonian Article",
            )
            self.assertNotEqual(day1_doc["items"][2]["title"], day2_doc["items"][2]["title"])
            self.assertEqual(len(fetch_mod.load_seen(state_dir)), 2)
            # 2026-12-22 的保留 cutoff 为 2026-11-23，2026-11-22 文件被清理
            self.assertFalse((outdir / "2026-11-22.json").exists())
            index3 = json.loads(index_path.read_text(encoding="utf-8"))
            self.assertEqual(index3["latest_date"], "2026-12-22")
            self.assertEqual([d["date"] for d in index3["days"]], ["2026-12-22", "2026-12-21"])

    def test_repo_config_loads_final_sources(self) -> None:
        settings, sources = fetch_mod.load_config(fetch_mod.DEFAULT_CONFIG)
        self.assertEqual(settings.keep_days, 30)
        self.assertEqual(settings.summary_max_chars, 200)
        self.assertEqual(settings.article_max_chars, 1200)
        self.assertEqual(settings.state_dir, "state")
        self.assertEqual(len(sources), 10)
        self.assertEqual(len({source.id for source in sources}), 10)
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
        self.assertEqual(sum(1 for s in sources if s.category == "industry"), 3)
        self.assertEqual(sum(1 for s in sources if s.category == "english"), 3)
        self.assertEqual(sum(1 for s in sources if s.category == "other"), 4)


if __name__ == "__main__":
    unittest.main()
