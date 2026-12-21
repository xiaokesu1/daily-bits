from __future__ import annotations

import json
from typing import Any
from urllib.parse import quote

from .base import (
    Candidate,
    Context,
    FetchError,
    Source,
    clean_summary,
    http_get,
    iso_from_date_text,
    sanitize_tags,
    sanitize_url,
    strip_html,
    truncate,
)

ICIBA_HOME = "https://www.iciba.com/"
MAX_CANDIDATES = 5


def _get_json(url: str, source: Source, ctx: Context) -> Any:
    raw = http_get(
        url,
        timeout=source.timeout,
        user_agent=ctx.settings.user_agent,
        max_bytes=ctx.settings.max_bytes,
    )
    try:
        return json.loads(raw.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        raise FetchError(f"invalid JSON response: {exc}") from exc


def fetch_iciba(source: Source, ctx: Context) -> list[Candidate]:
    data = _get_json(source.url, source, ctx)
    if not isinstance(data, dict):
        raise FetchError("unexpected JSON shape (expected object)")
    en = strip_html(str(data.get("content") or ""))
    zh = strip_html(str(data.get("note") or ""))
    if not en:
        raise FetchError("missing 'content' in iciba response")
    sentence = {
        "en": en,
        "zh": zh,
        "tts_url": sanitize_url(data.get("tts")),
        "picture": sanitize_url(data.get("picture") or data.get("picture2")),
    }
    return [
        Candidate(
            source_id=source.id,
            category=source.category,
            role=source.role,
            title=en,
            summary=truncate(zh, ctx.settings.summary_max_chars),
            content="",
            url=ICIBA_HOME,
            source=source.name,
            published_at=iso_from_date_text(data.get("dateline")),
            language="en",
            tags=["每日一句"],
            extra={"sentence": sentence},
        )
    ]


def fetch_dictionaryapi(source: Source, ctx: Context) -> list[Candidate]:
    word = (ctx.word_hint or "").strip()
    if not word:
        raise FetchError("no word available for dictionaryapi (see config/fallback_words.txt)")
    url = source.url.replace("{word}", quote(word, safe=""))
    data = _get_json(url, source, ctx)
    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        raise FetchError("unexpected JSON shape (expected non-empty list)")
    entry = data[0]

    word_out = strip_html(str(entry.get("word") or word))
    phonetic: str | None = None
    audio_url: str | None = None
    for item in entry.get("phonetics") or []:
        if not isinstance(item, dict):
            continue
        if not phonetic and item.get("text"):
            phonetic = str(item["text"]).strip()
        if not audio_url and item.get("audio"):
            audio_url = sanitize_url(item["audio"])

    meanings = entry.get("meanings") or []
    part_of_speech: str | None = None
    definition_en: str | None = None
    example_en: str | None = None
    if meanings and isinstance(meanings[0], dict):
        first = meanings[0]
        part_of_speech = first.get("partOfSpeech")
        for definition in first.get("definitions") or []:
            if not isinstance(definition, dict):
                continue
            if not definition_en and definition.get("definition"):
                definition_en = strip_html(str(definition["definition"]))
            if not example_en and definition.get("example"):
                example_en = strip_html(str(definition["example"]))
            if definition_en and example_en:
                break
    if not example_en:
        for meaning in meanings[1:]:
            if not isinstance(meaning, dict):
                continue
            for definition in meaning.get("definitions") or []:
                if isinstance(definition, dict) and definition.get("example"):
                    example_en = strip_html(str(definition["example"]))
                    break
            if example_en:
                break
    if not definition_en:
        raise FetchError(f"no definition found for word '{word_out}'")

    source_urls = entry.get("sourceUrls") or []
    source_url = sanitize_url(source_urls[0]) if source_urls else None
    word_info = {
        "word": word_out,
        "phonetic": phonetic,
        "part_of_speech": part_of_speech,
        "definition_zh": None,
        "definition_en": definition_en,
        "example_en": example_en,
        "example_zh": None,
        "audio_url": audio_url,
        "source_url": source_url or url,
    }
    summary_text = definition_en
    if part_of_speech:
        summary_text = f"{part_of_speech}. {definition_en}"
    return [
        Candidate(
            source_id=source.id,
            category=source.category,
            role=source.role,
            title=word_out,
            summary=truncate(summary_text, ctx.settings.summary_max_chars),
            content="",
            url=source_url or url,
            source=source.name,
            published_at=None,
            language="en",
            tags=["每日单词"],
            extra={"word": word_info},
        )
    ]


SELECTDB_BLOG_BASE = "https://www.selectdb.com/blog/"


def fetch_selectdb_blog(source: Source, ctx: Context) -> list[Candidate]:
    data = _get_json(source.url, source, ctx)
    if not isinstance(data, dict) or not isinstance(data.get("blogs"), list):
        raise FetchError("unexpected JSON shape (expected object with 'blogs' list)")
    candidates: list[Candidate] = []
    for item in data["blogs"]:
        if not isinstance(item, dict):
            continue
        title = strip_html(str(item.get("title") or ""))
        url_path = str(item.get("url_path") or "").strip().lstrip("/")
        if not title or not url_path:
            continue
        url = sanitize_url(url_path, base=SELECTDB_BLOG_BASE)
        if not url:
            continue
        summary = clean_summary(str(item.get("summary") or ""), ctx.settings.summary_max_chars)
        categories = item.get("categories")
        tags = sanitize_tags(categories if isinstance(categories, list) else [])
        published_at = iso_from_date_text(str(item.get("date") or "").strip())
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
    if not candidates:
        raise FetchError("no usable blogs in SelectDB response")
    candidates.sort(key=lambda candidate: candidate.published_at or "", reverse=True)
    return candidates


def fetch_zhihu_daily(source: Source, ctx: Context) -> list[Candidate]:
    data = _get_json(source.url, source, ctx)
    if not isinstance(data, dict):
        raise FetchError("unexpected JSON shape (expected object)")
    stories = data.get("stories") or []
    for story in stories:
        if not isinstance(story, dict):
            continue
        title = strip_html(str(story.get("title") or ""))
        url = sanitize_url(story.get("url"))
        if not title or not url:
            continue
        hint = clean_summary(str(story.get("hint") or ""), ctx.settings.summary_max_chars)
        return [
            Candidate(
                source_id=source.id,
                category=source.category,
                role=source.role,
                title=title,
                summary=hint,
                content="",
                url=url,
                source=source.name,
                published_at=iso_from_date_text(data.get("date")),
                language="zh",
                tags=["知乎日报"],
            )
        ]
    raise FetchError("no usable stories in zhihu daily response")


def fetch_wikimedia_ontoday(source: Source, ctx: Context) -> list[Candidate]:
    mm = f"{ctx.target_date.month:02d}"
    dd = f"{ctx.target_date.day:02d}"
    url = source.url.format(mm=mm, dd=dd)
    data = _get_json(url, source, ctx)
    if not isinstance(data, dict):
        raise FetchError("unexpected JSON shape (expected object)")
    events = data.get("events") or []
    candidates: list[Candidate] = []
    for event in events:
        if not isinstance(event, dict):
            continue
        text = strip_html(str(event.get("text") or ""))
        try:
            year = int(event.get("year"))
        except (TypeError, ValueError):
            continue
        if not text:
            continue
        pages = event.get("pages") or []
        page_url: str | None = None
        fallback_url: str | None = None
        for page in pages:
            if not isinstance(page, dict):
                continue
            page_title = str(page.get("title") or "")
            desktop = ((page.get("content_urls") or {}).get("desktop") or {}) if isinstance(page.get("content_urls"), dict) else {}
            candidate_url = sanitize_url(desktop.get("page") if isinstance(desktop, dict) else None)
            if not candidate_url:
                continue
            if fallback_url is None:
                fallback_url = candidate_url
            if page_title and page_title != f"{year}年":
                page_url = candidate_url
                break
        page_url = page_url or fallback_url
        if not page_url:
            continue
        candidates.append(
            Candidate(
                source_id=source.id,
                category=source.category,
                role=source.role,
                title=f"历史上的今天：{year}年",
                summary=truncate(text, ctx.settings.summary_max_chars),
                content="",
                url=page_url,
                source=source.name,
                published_at=f"{year:04d}-{mm}-{dd}T00:00:00+08:00",
                language="zh",
                tags=["历史上的今天"],
            )
        )
        if len(candidates) >= MAX_CANDIDATES:
            break
    if not candidates:
        raise FetchError("no usable on-this-day events")
    return candidates
