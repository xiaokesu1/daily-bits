from __future__ import annotations

import calendar
import re
from typing import Any

import feedparser

from .base import (
    Candidate,
    Context,
    FetchError,
    Source,
    clean_summary,
    http_get,
    iso_from_struct,
    sanitize_tags,
    sanitize_url,
    strip_html,
    truncate,
)

MAX_CANDIDATES = 5
# SelectDB 博客单页 20 条，由 json_api 适配器原样返回用于选稿

def _fetch_feed(source: Source, ctx: Context):
    raw = http_get(
        source.url,
        timeout=source.timeout,
        user_agent=ctx.settings.user_agent,
        max_bytes=ctx.settings.max_bytes,
    )
    parsed = feedparser.parse(raw)
    entries = list(parsed.entries or [])
    if not entries:
        reason = f"feed parse error: {getattr(parsed, 'bozo_exception', 'unknown')}" if getattr(parsed, "bozo", False) else "feed has no entries"
        raise FetchError(reason)
    return entries


def _entry_timestamp(entry: Any) -> float | None:
    for key in ("published_parsed", "updated_parsed"):
        st = entry.get(key)
        if st:
            try:
                return float(calendar.timegm(st))
            except Exception:
                continue
    return None


def _sorted_entries(entries: list[Any]) -> list[Any]:
    indexed = list(enumerate(entries))

    def sort_key(item: tuple[int, Any]):
        idx, entry = item
        ts = _entry_timestamp(entry)
        if ts is None:
            return (1, 0.0, idx)
        return (0, -ts, idx)

    indexed.sort(key=sort_key)
    return [entry for _, entry in indexed]


def _entry_summary(entry: Any, ctx: Context) -> str:
    for raw in (entry.get("summary"), entry.get("description")):
        summary = clean_summary(raw or "", ctx.settings.summary_max_chars)
        if summary:
            return summary
    for block in entry.get("content") or []:
        value = block.get("value") if isinstance(block, dict) else None
        if value:
            summary = clean_summary(value, ctx.settings.summary_max_chars)
            if summary:
                return summary
    return ""


def fetch_rss(source: Source, ctx: Context) -> list[Candidate]:
    entries = _sorted_entries(_fetch_feed(source, ctx))
    candidates: list[Candidate] = []
    for entry in entries:
        title = strip_html(str(entry.get("title") or ""))
        url = sanitize_url(entry.get("link"), base=source.url)
        if not title or not url:
            continue
        summary = _entry_summary(entry, ctx)
        published_at = iso_from_struct(entry.get("published_parsed") or entry.get("updated_parsed"))
        tags = sanitize_tags([t.get("term") for t in (entry.get("tags") or []) if isinstance(t, dict)])
        candidates.append(
            Candidate(
                source_id=source.id,
                category=source.category,
                role=source.role,
                title=title,
                summary=summary,
                content="",
                url=url,
                source=source.name,
                published_at=published_at,
                language=source.language,
                tags=tags,
            )
        )
        if len(candidates) >= MAX_CANDIDATES:
            break
    if not candidates:
        raise FetchError("no usable entries (missing title or link)")
    return candidates


_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")


def _clean_lines(text: str) -> list[str]:
    text = _MD_LINK_RE.sub(r"\1", text)
    text = text.replace("\xa0", " ").replace("\u200b", "")
    lines: list[str] = []
    for line in text.splitlines():
        cleaned = re.sub(r"\s+", " ", line).strip()
        if cleaned:
            lines.append(cleaned)
    return lines


def fetch_mw_wotd(source: Source, ctx: Context) -> list[Candidate]:
    entries = _sorted_entries(_fetch_feed(source, ctx))
    candidates: list[Candidate] = []
    for entry in entries:
        word = strip_html(str(entry.get("title") or ""))
        url = sanitize_url(entry.get("link"), base=source.url)
        if not word or not url:
            continue

        raw_content = ""
        blocks = entry.get("content") or []
        if blocks and isinstance(blocks[0], dict):
            raw_content = str(blocks[0].get("value") or "")
        if not raw_content:
            raw_content = strip_html(str(entry.get("summary") or ""))

        lines = _clean_lines(raw_content)
        joined_head = " ".join(lines[:3])

        phonetic: str | None = None
        match = re.search(r"\\([^\\\n]{2,80})\\", raw_content)
        if match:
            phonetic = "\\" + match.group(1).strip() + "\\"

        part_of_speech: str | None = None
        if phonetic:
            pos_match = re.search(re.escape(phonetic) + r"\s+([a-z]+)", joined_head)
            if pos_match:
                part_of_speech = pos_match.group(1)

        definition: str | None = None
        example: str | None = None
        skip_prefixes = ("Examples", "Did you know", "See the entry", "Merriam-Webster's Word of the Day")
        for line in lines[1:]:
            if example is None and line.startswith("//"):
                example = line.lstrip("/").strip() or None
                continue
            if definition is None and not any(line.startswith(p) for p in skip_prefixes):
                definition = line

        shortdef = strip_html(str(entry.get("merriam_shortdef") or ""))
        if not definition:
            definition = shortdef or None
        if not definition:
            continue

        audio_url: str | None = None
        for link in entry.get("links") or []:
            if not isinstance(link, dict):
                continue
            if link.get("rel") == "enclosure" and str(link.get("type", "")).startswith("audio"):
                audio_url = sanitize_url(link.get("href"))
                break

        word_info = {
            "word": word,
            "phonetic": phonetic,
            "part_of_speech": part_of_speech,
            "definition_zh": None,
            "definition_en": definition,
            "example_en": example,
            "example_zh": None,
            "audio_url": audio_url,
            "source_url": url,
        }
        summary = truncate(shortdef or definition, ctx.settings.summary_max_chars)
        candidates.append(
            Candidate(
                source_id=source.id,
                category=source.category,
                role=source.role,
                title=word,
                summary=summary,
                content="",
                url=url,
                source=source.name,
                published_at=iso_from_struct(entry.get("published_parsed") or entry.get("updated_parsed")),
                language="en",
                tags=["每日单词"],
                extra={"word": word_info},
            )
        )
        if len(candidates) >= MAX_CANDIDATES:
            break
    if not candidates:
        raise FetchError("no usable Word of the Day entries")
    return candidates


# ---------------- D3: Apache Doris GitHub Releases（Atom，跳过 rc 预发布） ----------------

_PRERELEASE_RE = re.compile(r"(?i)(?:^|[\s._-])rc\d*(?=$|[\s._-])")


def _is_prerelease_title(title: str) -> bool:
    return bool(_PRERELEASE_RE.search(title))


def fetch_doris_releases(source: Source, ctx: Context) -> list[Candidate]:
    entries = _sorted_entries(_fetch_feed(source, ctx))
    candidates: list[Candidate] = []
    for entry in entries:
        title = strip_html(str(entry.get("title") or ""))
        url = sanitize_url(entry.get("link"), base=source.url)
        if not title or not url or _is_prerelease_title(title):
            continue
        raw_summary = str(entry.get("summary") or "")
        if not raw_summary:
            blocks = entry.get("content") or []
            if blocks and isinstance(blocks[0], dict):
                raw_summary = str(blocks[0].get("value") or "")
        summary = clean_summary(raw_summary, ctx.settings.summary_max_chars)
        published_at = iso_from_struct(entry.get("updated_parsed") or entry.get("published_parsed"))
        candidates.append(
            Candidate(
                source_id=source.id,
                category=source.category,
                role=source.role,
                title=title,
                summary=summary,
                content="",
                url=url,
                source=source.name,
                published_at=published_at,
                language=source.language,
                tags=["Release"],
            )
        )
        if len(candidates) >= MAX_CANDIDATES:
            break
    if not candidates:
        raise FetchError("no usable release entries (all filtered as rc pre-release?)")
    return candidates


# ---------------- E1: News in Levels（去重后只取 level 2，去掉 Difficult words） ----------------

_P_BLOCK_RE = re.compile(r"(?is)<p[^>]*>(.*?)</p>")
_DATE_LINE_RE = re.compile(r"^\d{1,2}-\d{1,2}-\d{4}\s+\d{1,2}:\d{2}$")
_LEVEL_SUFFIX_RE = re.compile(r"\s*[\u2013\u2014-]\s*level\s*(\d+)\s*$", re.IGNORECASE)


def _base_story_title(title: str) -> tuple[str, int | None]:
    match = _LEVEL_SUFFIX_RE.search(title)
    if not match:
        return title.strip(), None
    return title[: match.start()].strip(), int(match.group(1))


def _clean_newsinlevels_text(raw_html: str, limit: int) -> str:
    blocks: list[str] = []
    for match in _P_BLOCK_RE.finditer(raw_html or ""):
        text = strip_html(match.group(1))
        if not text:
            continue
        if _DATE_LINE_RE.match(text):
            continue
        if text.startswith("Difficult words:"):
            continue
        if text.startswith("You can watch the original video in the Level 3 section"):
            continue
        if text.startswith("The post ") and "appeared first on" in text:
            continue
        blocks.append(text)
    joined = "\n\n".join(blocks).strip()
    if not joined:
        joined = strip_html(raw_html or "")
    return truncate(joined, limit)


def fetch_newsinlevels(source: Source, ctx: Context) -> list[Candidate]:
    entries = _sorted_entries(_fetch_feed(source, ctx))
    seen_stories: set[str] = set()
    candidates: list[Candidate] = []
    for entry in entries:
        raw_title = strip_html(str(entry.get("title") or ""))
        base_title, level = _base_story_title(raw_title)
        if level != 2 or not base_title:
            continue
        story_key = re.sub(r"\s+", " ", base_title).strip().lower()
        if story_key in seen_stories:
            continue
        seen_stories.add(story_key)

        url = sanitize_url(entry.get("link"), base=source.url)
        if not url:
            continue
        raw_html = ""
        blocks = entry.get("content") or []
        if blocks and isinstance(blocks[0], dict):
            raw_html = str(blocks[0].get("value") or "")
        if not raw_html:
            raw_html = str(entry.get("summary") or "")

        article_text = _clean_newsinlevels_text(raw_html, ctx.settings.article_max_chars)
        if not article_text:
            continue
        published_at = iso_from_struct(entry.get("published_parsed") or entry.get("updated_parsed"))
        feed_tags = [t.get("term") for t in (entry.get("tags") or []) if isinstance(t, dict)]
        tags = sanitize_tags(["分级短文", *feed_tags])
        article_info = {
            "level": 2,
            "title": base_title,
            "text": article_text,
            "url": url,
        }
        summary = truncate(re.sub(r"\s+", " ", article_text.replace("\n", " ")).strip(), ctx.settings.summary_max_chars)
        candidates.append(
            Candidate(
                source_id=source.id,
                category=source.category,
                role=source.role,
                title=base_title,
                summary=summary,
                content="",
                url=url,
                source=source.name,
                published_at=published_at,
                language="en",
                tags=tags,
                extra={"article": article_info},
            )
        )
        if len(candidates) >= MAX_CANDIDATES:
            break
    if not candidates:
        raise FetchError("no usable Level 2 article in News in Levels feed")
    return candidates
