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


def standard_responses() -> dict:
    return {
        "ind": [
            make_candidate(
                source_id="ind",
                category="industry",
                title="行业标题",
                summary="行业摘要",
                url="https://example.com/industry",
                source="行业源",
            )
        ],
        "other": [
            make_candidate(
                source_id="other",
                category="other",
                title="杂谈标题",
                summary="杂谈摘要",
                url="https://example.com/other",
                source="杂谈源",
            )
        ],
        "iciba": [
            make_candidate(
                source_id="iciba",
                category="english",
                role="sentence",
                title="Hello world.",
                summary="你好世界。",
                url="https://www.iciba.com/",
                source="金山词霸每日一句",
                language="en",
                tags=["每日一句"],
                extra={"sentence": {"en": "Hello world.", "zh": "你好世界。"}},
            )
        ],
        "mw": [
            make_candidate(
                source_id="mw",
                category="english",
                role="word",
                title="meticulous",
                summary="very careful",
                url="https://www.merriam-webster.com/word-of-the-day/meticulous",
                source="Merriam-Webster Word of the Day",
                language="en",
                tags=["每日单词"],
                extra={"word": {"word": "meticulous", "definition_en": "very careful"}},
            )
        ],
    }


def standard_sources() -> list[Source]:
    return [
        make_source(id="ind", category="industry", priority=10),
        make_source(id="other", category="other", priority=10),
        make_source(id="iciba", category="english", role="sentence", priority=10),
        make_source(id="mw", category="english", role="word", priority=10),
    ]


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

    def test_time_helpers(self) -> None:
        self.assertEqual(iso_from_date_text("2026-12-21"), "2026-12-21T00:00:00+08:00")
        self.assertEqual(iso_from_date_text("20261221"), "2026-12-21T00:00:00+08:00")
        self.assertIsNone(iso_from_date_text("not-a-date"))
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


class SelectionTest(unittest.TestCase):
    def test_priority_fallback_english_composition_and_dry_run(self) -> None:
        settings = Settings()
        ctx = Context(settings=settings, target_date=date(2026, 12, 21), word_hint="meticulous")
        sources = [
            make_source(id="ind_fail", priority=10, category="industry"),
            make_source(id="ind", priority=20, category="industry"),
            make_source(id="other", priority=10, category="other"),
            make_source(id="iciba", priority=10, category="english", role="sentence"),
            make_source(id="mw", priority=10, category="english", role="word"),
            make_source(id="dictapi", priority=20, category="english", role="word"),
            make_source(id="disabled", priority=1, category="industry", enabled=False),
        ]
        responses = standard_responses()
        responses["ind_fail"] = FetchError("boom")
        responses["dictapi"] = [
            make_candidate(
                source_id="dictapi",
                category="english",
                role="word",
                title="meticulous",
                summary="fallback",
                url="https://en.wiktionary.org/wiki/meticulous",
                source="Free Dictionary API",
                tags=["每日单词"],
                extra={"word": {"word": "meticulous"}},
            )
        ]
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
            outdir = Path(td)
            with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch), redirect_stdout(out):
                rc = fetch_mod.run_daily(settings, sources, ctx, outdir, dry_run=True, log=logs.append)
            self.assertEqual(list(outdir.iterdir()), [])

        self.assertEqual(rc, 0)
        doc = json.loads(out.getvalue())
        self.assertEqual(doc["schema_version"], 1)
        self.assertEqual(doc["date"], "2026-12-21")
        self.assertEqual([item["category"] for item in doc["items"]], ["industry", "english", "other"])

        industry, english, other = doc["items"]
        self.assertEqual(industry["id"], "industry-2026-12-21")
        self.assertEqual(industry["title"], "行业标题")
        self.assertEqual(other["id"], "other-2026-12-21")
        self.assertEqual(english["id"], "english-2026-12-21")
        self.assertEqual(english["title"], "Hello world.")
        self.assertEqual(english["summary"], "你好世界。")
        self.assertEqual(english["url"], "https://www.iciba.com/")
        self.assertEqual(english["source"], "金山词霸每日一句 + Merriam-Webster Word of the Day")
        self.assertEqual(english["content"], "每日一句 + 每日单词")
        self.assertEqual(english["tags"], ["每日一句", "每日单词"])
        self.assertEqual(english["language"], "en")
        self.assertEqual(english["extra"]["sentence"]["en"], "Hello world.")
        self.assertEqual(english["extra"]["word"]["word"], "meticulous")
        for item in doc["items"]:
            for key in ("id", "category", "title", "summary", "content", "url", "source", "published_at", "language", "tags", "extra"):
                self.assertIn(key, item)

        self.assertEqual(called, ["ind_fail", "ind", "other", "iciba", "mw"])
        self.assertNotIn("dictapi", called)
        self.assertNotIn("disabled", called)
        self.assertTrue(any("ind_fail" in message and "FAIL" in message for message in logs))
        self.assertTrue(any("PICK iciba" in message for message in logs))
        self.assertTrue(any("PICK mw" in message for message in logs))

    def test_english_word_only_fallback_uses_dictionaryapi(self) -> None:
        settings = Settings()
        ctx = Context(settings=settings, target_date=date(2026, 12, 21), word_hint="meticulous")
        sources = [
            make_source(id="iciba", category="english", role="sentence", priority=10),
            make_source(id="mw", category="english", role="word", priority=10),
            make_source(id="dictapi", category="english", role="word", priority=20, type="json", adapter="dictionaryapi"),
        ]
        called: list[str] = []

        def fake_fetch(source: Source, context: Context):
            called.append(source.id)
            if source.id in {"iciba", "mw"}:
                raise FetchError("down")
            self.assertEqual(context.word_hint, "meticulous")
            return [
                make_candidate(
                    source_id="dictapi",
                    category="english",
                    role="word",
                    title="meticulous",
                    summary="adjective. very careful",
                    url="https://en.wiktionary.org/wiki/meticulous",
                    source="Free Dictionary API",
                    published_at=None,
                    language="en",
                    tags=["每日单词"],
                    extra={"word": {"word": "meticulous", "definition_en": "very careful"}},
                )
            ]

        logs: list[str] = []
        with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch):
            item = fetch_mod._select_english_item(sources, ctx, set(), logs.append)
        self.assertIsNotNone(item)
        assert item is not None
        self.assertEqual(item["title"], "meticulous")
        self.assertEqual(item["source"], "Free Dictionary API")
        self.assertEqual(item["content"], "每日单词")
        self.assertEqual(item["tags"], ["每日单词"])
        self.assertEqual(item["extra"], {"word": {"word": "meticulous", "definition_en": "very careful"}})
        self.assertEqual(called, ["iciba", "mw", "dictapi"])

    def test_dedupe_skips_duplicate_url_and_title_then_falls_back(self) -> None:
        settings = Settings()
        ctx = Context(settings=settings, target_date=date(2026, 12, 21))
        sources = [
            make_source(id="o1", category="other", priority=10),
            make_source(id="o2", category="other", priority=20),
        ]
        responses = {
            "o1": [
                make_candidate(
                    source_id="o1", category="other", title="不同标题", url="https://example.com/article?utm_source=rss"
                ),
                make_candidate(
                    source_id="o1", category="other", title="  Same   Title ", url="https://example.com/other-url"
                ),
                make_candidate(
                    source_id="o1", category="other", title="全新标题", url="https://example.com/fresh"
                ),
            ],
            "o2": [
                make_candidate(
                    source_id="o2", category="other", title="二源标题", url="https://example.com/fallback"
                )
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
            item = fetch_mod._select_single_item("other", sources, ctx, seen, logs.append)
        self.assertIsNotNone(item)
        assert item is not None
        self.assertEqual(item["title"], "全新标题")
        self.assertEqual(item["url"], "https://example.com/fresh")
        self.assertEqual(called, ["o1"])
        self.assertEqual(sum("skip duplicate" in message for message in logs), 2)

        seen2 = {("url", fetch_mod.url_key("https://example.com/article"))}
        responses_only_dup = {
            "o1": [responses["o1"][0]],
            "o2": [make_candidate(source_id="o2", category="other", title="二源标题", url="https://example.com/fallback")],
        }
        called.clear()
        logs.clear()

        def fake_fetch_only_dup(source: Source, context: Context):
            called.append(source.id)
            return responses_only_dup[source.id]

        with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch_only_dup):
            item2 = fetch_mod._select_single_item("other", sources, ctx, seen2, logs.append)
        self.assertIsNotNone(item2)
        assert item2 is not None
        self.assertEqual(item2["title"], "二源标题")
        self.assertEqual(called, ["o1", "o2"])
        self.assertTrue(any("trying next source" in message for message in logs))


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


class RunDailyTest(unittest.TestCase):
    def test_all_sources_failed_exits_nonzero_and_changes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            outdir = Path(td)
            sentinel = outdir / "2026-12-21.json"
            sentinel.write_text('{"keep": true}', encoding="utf-8")
            before = {path.name: path.read_text(encoding="utf-8") for path in outdir.iterdir()}
            settings = Settings()
            ctx = Context(settings=settings, target_date=date(2026, 12, 21))
            sources = standard_sources()
            logs: list[str] = []
            with mock.patch.object(fetch_mod, "fetch_source", side_effect=FetchError("network down")):
                rc = fetch_mod.run_daily(settings, sources, ctx, outdir, cleanup=True, log=logs.append)
            self.assertEqual(rc, 1)
            after = {path.name: path.read_text(encoding="utf-8") for path in outdir.iterdir()}
            self.assertEqual(before, after)
            self.assertTrue(any("all enabled sources failed" in message for message in logs))

    def test_run_daily_writes_files_is_idempotent_and_cleans_old(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            outdir = Path(td)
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
            ctx = Context(settings=settings, target_date=date(2026, 12, 21))
            responses = standard_responses()

            def fake_fetch(source: Source, context: Context):
                return responses[source.id]

            logs1: list[str] = []
            with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch), mock.patch.object(
                fetch_mod, "today_shanghai", return_value=date(2026, 12, 21)
            ):
                rc1 = fetch_mod.run_daily(settings, standard_sources(), ctx, outdir, cleanup=True, log=logs1.append)
            self.assertEqual(rc1, 0)
            self.assertFalse((outdir / "2026-11-21.json").exists())
            self.assertTrue((outdir / "2026-11-22.json").exists())
            self.assertTrue((outdir / "notes.txt").exists())
            day_path = outdir / "2026-12-21.json"
            index_path = outdir / "index.json"
            self.assertTrue(day_path.exists())
            self.assertTrue(index_path.exists())

            day_doc = json.loads(day_path.read_text(encoding="utf-8"))
            self.assertEqual(day_doc["date"], "2026-12-21")
            self.assertEqual([item["category"] for item in day_doc["items"]], ["industry", "english", "other"])
            self.assertTrue(day_doc["generated_at"].endswith("+08:00"))
            index = json.loads(index_path.read_text(encoding="utf-8"))
            self.assertEqual(index["latest_date"], "2026-12-21")
            self.assertEqual([day["date"] for day in index["days"]], ["2026-12-21", "2026-11-22"])
            self.assertTrue(any("written" in message for message in logs1))
            self.assertTrue(any("remove 2026-11-21.json" in message for message in logs1))

            first_day_text = day_path.read_text(encoding="utf-8")
            first_index_text = index_path.read_text(encoding="utf-8")
            logs2: list[str] = []
            with mock.patch.object(fetch_mod, "fetch_source", side_effect=fake_fetch), mock.patch.object(
                fetch_mod, "today_shanghai", return_value=date(2026, 12, 21)
            ):
                rc2 = fetch_mod.run_daily(settings, standard_sources(), ctx, outdir, cleanup=True, log=logs2.append)
            self.assertEqual(rc2, 0)
            self.assertEqual(day_path.read_text(encoding="utf-8"), first_day_text)
            self.assertEqual(index_path.read_text(encoding="utf-8"), first_index_text)
            self.assertTrue(any("unchanged (skipped)" in message for message in logs2))

    def test_repo_config_loads_and_has_useful_backups(self) -> None:
        settings, sources = fetch_mod.load_config(fetch_mod.DEFAULT_CONFIG)
        self.assertEqual(settings.keep_days, 30)
        self.assertEqual(settings.summary_max_chars, 200)
        self.assertEqual(len(sources), 15)
        self.assertEqual(len({source.id for source in sources}), 15)
        self.assertEqual(sum(1 for source in sources if source.enabled), 11)
        for category in fetch_mod.CATEGORY_ORDER:
            enabled = [source for source in sources if source.enabled and source.category == category]
            self.assertGreaterEqual(len(enabled), 2, category)


if __name__ == "__main__":
    unittest.main()
