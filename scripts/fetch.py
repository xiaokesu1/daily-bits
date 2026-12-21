#!/usr/bin/env python3
"""每天学一点（Daily Bits）抓取 CLI。

能力：
  - 单源测试：--source <id> [--date YYYY-MM-DD] [--dry-run]（不写任何文件）
  - 日常生成：按定稿规则选稿（每类最多 recommendations_per_category 条推荐：
    行业 seen 优先未读、英语三块合成多张、杂谈隔天轮换+兜底），
    写入 public/data/YYYY-MM-DD.json，按 KEEP_DAYS 清理，重建 index.json，并更新 state/seen.json
  - --dry-run：只选稿并打印结果 JSON，不写/不删任何文件（也不写 seen）
  - --date：指定目标日期（补数/测试）；保留清理与 seen 过期按真实上海今天
  - --no-cleanup / --output-dir / --state-dir：本地调试用
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import yaml

from adapters import get_adapter
from adapters.base import (
    Candidate,
    Context,
    FetchError,
    Settings,
    Source,
    now_shanghai_iso,
    parse_target_date,
    today_shanghai,
)

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config" / "sources.yaml"
DEFAULT_FALLBACK_WORDS = ROOT / "config" / "fallback_words.txt"
CATEGORY_ORDER = ["industry", "english", "other"]
VALID_TYPES = {"rss", "json"}
VALID_ROLES = {"item", "sentence", "word", "article"}
VALID_GROUPS = {"", "rotate", "fallback"}
ROTATE_GROUP = "rotate"
FALLBACK_GROUP = "fallback"
INDUSTRY_FALLBACK_TAGS = frozenset({"产品动态", "新闻动态"})
SCHEMA_VERSION = 1
SEEN_SCHEMA_VERSION = 1
SEEN_FILE_NAME = "seen.json"
DAY_FILE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.json$")
DATE_STR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def load_config(path: Path) -> tuple[Settings, list[Source]]:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SystemExit(f"config not found: {path}") from exc
    except yaml.YAMLError as exc:
        raise SystemExit(f"invalid YAML in {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise SystemExit("config root must be a mapping")

    settings_raw = raw.get("settings") or {}
    if not isinstance(settings_raw, dict):
        raise SystemExit("settings must be a mapping")
    known_settings = set(Settings.__dataclass_fields__)
    unknown_settings = sorted(set(settings_raw) - known_settings)
    if unknown_settings:
        raise SystemExit(f"unknown settings keys: {unknown_settings}")
    settings = Settings(**settings_raw)
    for name in (
        "keep_days",
        "summary_max_chars",
        "content_max_chars",
        "article_max_chars",
        "recommendations_per_category",
        "seen_max_items",
        "seen_max_days",
        "default_timeout",
    ):
        value = getattr(settings, name)
        if not isinstance(value, int) or value < 1:
            raise SystemExit(f"settings.{name} must be an integer >= 1")
    if not isinstance(settings.state_dir, str) or not settings.state_dir.strip():
        raise SystemExit("settings.state_dir must be a non-empty string")

    sources_raw = raw.get("sources") or []
    if not isinstance(sources_raw, list):
        raise SystemExit("sources must be a list")
    known_source_fields = set(Source.__dataclass_fields__)
    sources: list[Source] = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(sources_raw):
        if not isinstance(item, dict):
            raise SystemExit(f"sources[{idx}] must be a mapping")
        item = dict(item)
        unknown = sorted(set(item) - known_source_fields)
        if unknown:
            raise SystemExit(f"sources[{idx}] unknown keys: {unknown}")
        for required in ("id", "name", "category", "type", "url"):
            if not item.get(required):
                raise SystemExit(f"sources[{idx}] missing required key: {required}")
        if "timeout" not in item:
            item["timeout"] = settings.default_timeout
        source = Source(**item)
        if source.id in seen_ids:
            raise SystemExit(f"duplicate source id: {source.id}")
        if source.category not in CATEGORY_ORDER:
            raise SystemExit(f"source {source.id}: invalid category '{source.category}'")
        if source.type not in VALID_TYPES:
            raise SystemExit(f"source {source.id}: invalid type '{source.type}'")
        if source.role not in VALID_ROLES:
            raise SystemExit(f"source {source.id}: invalid role '{source.role}'")
        if source.group not in VALID_GROUPS:
            raise SystemExit(f"source {source.id}: invalid group '{source.group}'")
        seen_ids.add(source.id)
        sources.append(source)
    return settings, sources


def load_fallback_words(path: Path) -> list[str]:
    if not path.exists():
        return []
    words: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        word = line.strip()
        if word and not word.startswith("#"):
            words.append(word)
    return words


def pick_word_hint(words: list[str], target_date: date) -> str:
    if not words:
        return ""
    return words[target_date.toordinal() % len(words)]


def build_context(settings: Settings, target_date: date) -> Context:
    words = load_fallback_words(DEFAULT_FALLBACK_WORDS)
    return Context(
        settings=settings,
        target_date=target_date,
        word_hint=pick_word_hint(words, target_date),
        fallback_words=words,
    )


def fetch_source(source: Source, ctx: Context) -> list[Candidate]:
    adapter = get_adapter(source.adapter_name)
    return adapter(source, ctx)


def source_to_dict(source: Source) -> dict[str, Any]:
    return {
        "id": source.id,
        "name": source.name,
        "category": source.category,
        "role": source.role,
        "type": source.type,
        "adapter": source.adapter_name,
        "group": source.group,
        "url": source.url,
        "enabled": source.enabled,
        "priority": source.priority,
        "language": source.language,
    }


def url_key(url: str) -> str:
    parsed = urlsplit(url)
    query_items = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if not key.lower().startswith("utm_")
    ]
    return urlunsplit(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path.rstrip("/"),
            urlencode(query_items),
            "",
        )
    )


def title_key(title: str) -> str:
    return re.sub(r"\s+", " ", title).strip().lower()


def candidate_keys(candidate: Candidate) -> list[tuple[str, str]]:
    keys: list[tuple[str, str]] = []
    if candidate.url:
        keys.append(("url", url_key(candidate.url)))
    if candidate.title:
        keys.append(("title", title_key(candidate.title)))
    return keys


def is_duplicate(candidate: Candidate, seen: set[tuple[str, str]]) -> bool:
    return any(key in seen for key in candidate_keys(candidate))


def mark_seen(candidate: Candidate, seen: set[tuple[str, str]]) -> None:
    seen.update(candidate_keys(candidate))


def _item_from_candidate(candidate: Candidate, date_str: str, seq: int) -> dict[str, Any]:
    return {
        "id": f"{candidate.category}-{date_str}-{seq}",
        "category": candidate.category,
        "title": candidate.title,
        "summary": candidate.summary,
        "content": candidate.content,
        "url": candidate.url,
        "source": candidate.source,
        "published_at": candidate.published_at,
        "language": candidate.language,
        "tags": list(candidate.tags),
        "extra": dict(candidate.extra or {}),
    }


def _compose_english_items(
    sentence: Candidate | None,
    words: list[Candidate],
    articles: list[Candidate],
    date_str: str,
    count: int,
) -> list[dict[str, Any]]:
    total = max(len(words), len(articles), 1 if sentence is not None else 0)
    total = min(total, count)
    items: list[dict[str, Any]] = []
    for idx in range(total):
        sentence_part = sentence if idx == 0 else None
        word_part = words[idx] if idx < len(words) else None
        article_part = articles[idx] if idx < len(articles) else None
        present = [candidate for candidate in (sentence_part, word_part, article_part) if candidate is not None]
        if not present:
            continue
        base = sentence_part or word_part or article_part
        assert base is not None

        extra: dict[str, Any] = {}
        for candidate in present:
            extra.update(candidate.extra or {})

        tags: list[str] = []
        for candidate in present:
            for tag in candidate.tags:
                if tag not in tags:
                    tags.append(tag)

        unique_sources: list[str] = []
        for candidate in present:
            if candidate.source not in unique_sources:
                unique_sources.append(candidate.source)

        parts: list[str] = []
        if "sentence" in extra:
            parts.append("每日一句")
        if "word" in extra:
            parts.append("每日单词")
        if "article" in extra:
            parts.append("分级短文")

        published = base.published_at
        if not published:
            for candidate in (word_part, article_part):
                if candidate is not None and candidate.published_at:
                    published = candidate.published_at
                    break

        seq = len(items) + 1
        items.append(
            {
                "id": f"english-{date_str}-{seq}",
                "category": "english",
                "title": base.title,
                "summary": base.summary,
                "content": " + ".join(parts),
                "url": base.url,
                "source": " + ".join(unique_sources),
                "published_at": published,
                "language": "en",
                "tags": tags,
                "extra": extra,
            }
        )
    return items


# ---------------- 选稿：行业（D1→D2→D3 + D1 兜底 + seen 优先未读，可多选） ----------------

def _has_industry_fallback_tag(candidate: Candidate) -> bool:
    return any(tag in INDUSTRY_FALLBACK_TAGS for tag in candidate.tags)


def _select_industry_items(
    sources: list[Source],
    ctx: Context,
    seen_keys: set[str],
    seen: set[tuple[str, str]],
    count: int,
    log: Callable[[str], None],
) -> tuple[list[dict[str, Any]], list[Candidate]]:
    industry_sources = sorted(
        (s for s in sources if s.enabled and s.category == "industry" and s.role == "item"),
        key=lambda s: (s.priority, s.id),
    )
    if not industry_sources:
        log("[industry] no enabled sources")
        return [], []

    cache: dict[str, list[Candidate]] = {}

    def candidates_for(source: Source) -> list[Candidate]:
        if source.id not in cache:
            try:
                cache[source.id] = fetch_source(source, ctx)
            except FetchError as exc:
                log(f"[industry] {source.id} ({source.name}) FAIL: {exc}")
                cache[source.id] = []
        return cache[source.id]

    date_str = ctx.target_date.isoformat()
    items: list[dict[str, Any]] = []
    chosen: list[Candidate] = []

    def accept(candidate: Candidate, source: Source, stage: str, reuse: bool = False) -> None:
        mark_seen(candidate, seen)
        seq = len(items) + 1
        items.append(_item_from_candidate(candidate, date_str, seq))
        chosen.append(candidate)
        if reuse:
            log(
                f"[industry] REUSE {source.id} ({source.name}) (all recent items seen): "
                f"{candidate.title[:60]}"
            )
        else:
            log(
                f"[industry] PICK {source.id} ({source.name}) [{stage}]: {candidate.title[:60]} "
                f"| published={candidate.published_at}"
            )

    # 第一轮：优先未读（preferred 分组全部源 → fallback 分组兜底）
    for stage in ("preferred", "fallback"):
        if len(items) >= count:
            break
        for source in industry_sources:
            if len(items) >= count:
                break
            for candidate in candidates_for(source):
                if len(items) >= count:
                    break
                fallback_tagged = _has_industry_fallback_tag(candidate)
                if stage == "preferred" and fallback_tagged:
                    continue
                if stage == "fallback" and not fallback_tagged:
                    continue
                if url_key(candidate.url) in seen_keys:
                    log(f"[industry] {source.id}: skip seen '{candidate.title[:40]}'")
                    continue
                if is_duplicate(candidate, seen):
                    log(f"[industry] {source.id}: skip duplicate '{candidate.title[:40]}'")
                    continue
                accept(candidate, source, stage)

    # 第二轮：全部候选都已 seen 时复用（仍优先 preferred，且同日不重复同一条）
    if len(items) < count:
        for stage in ("preferred", "fallback"):
            if len(items) >= count:
                break
            for source in industry_sources:
                if len(items) >= count:
                    break
                for candidate in candidates_for(source):
                    if len(items) >= count:
                        break
                    fallback_tagged = _has_industry_fallback_tag(candidate)
                    if stage == "preferred" and fallback_tagged:
                        continue
                    if stage == "fallback" and not fallback_tagged:
                        continue
                    if is_duplicate(candidate, seen):
                        continue
                    accept(candidate, source, stage, reuse=True)

    if not items:
        log("[industry] ALL SOURCES FAILED / no usable candidate")
    return items, chosen


# ---------------- 选稿：杂谈（M1/M2 隔天轮换，M3/M4 兜底，最多 count 条） ----------------

def _select_other_items(
    sources: list[Source],
    ctx: Context,
    seen: set[tuple[str, str]],
    count: int,
    log: Callable[[str], None],
) -> list[dict[str, Any]]:
    date_str = ctx.target_date.isoformat()
    others = sorted(
        (s for s in sources if s.enabled and s.category == "other" and s.role == "item"),
        key=lambda s: (s.priority, s.id),
    )
    if not others:
        log("[other] no enabled sources")
        return []

    rotate = [s for s in others if s.group == ROTATE_GROUP]
    fallback = [s for s in others if s.group == FALLBACK_GROUP]
    ordered: list[Source] = []
    if rotate:
        index = ctx.target_date.toordinal() % len(rotate)
        chosen = rotate[index]
        log(f"[other] rotate {date_str}: {chosen.id} ({chosen.name}) [{index}/{len(rotate)}]")
        ordered.append(chosen)
    ordered.extend(fallback)
    for source in others:
        if not source.group and source not in ordered:
            ordered.append(source)

    items: list[dict[str, Any]] = []
    for source in ordered:
        if len(items) >= count:
            break
        try:
            candidates = fetch_source(source, ctx)
        except FetchError as exc:
            log(f"[other] {source.id} ({source.name}) FAIL: {exc}")
            continue
        picked_from_source = 0
        for candidate in candidates:
            if len(items) >= count:
                break
            if is_duplicate(candidate, seen):
                log(f"[other] {source.id}: skip duplicate '{candidate.title[:40]}'")
                continue
            mark_seen(candidate, seen)
            seq = len(items) + 1
            items.append(_item_from_candidate(candidate, date_str, seq))
            picked_from_source += 1
            log(
                f"[other] PICK {source.id} ({source.name}): {candidate.title[:60]} "
                f"| published={candidate.published_at}"
            )
        if picked_from_source == 0:
            log(f"[other] {source.id} ({source.name}): no usable candidate; trying next source")

    if not items:
        log("[other] ALL SOURCES FAILED / no usable candidate")
    return items


# ---------------- 选稿：英语（E2 句 + E3 词 + E1 短文；最多 count 张，逐块降级） ----------------

def _collect_english_role(
    role: str,
    sources: list[Source],
    ctx: Context,
    limit: int,
    seen: set[tuple[str, str]],
    log: Callable[[str], None],
) -> list[Candidate]:
    role_sources = sorted(
        (s for s in sources if s.enabled and s.category == "english" and s.role == role),
        key=lambda s: (s.priority, s.id),
    )
    if not role_sources:
        log(f"[english:{role}] no enabled sources")
        return []
    results: list[Candidate] = []
    for source in role_sources:
        if len(results) >= limit:
            break
        try:
            candidates = fetch_source(source, ctx)
        except FetchError as exc:
            log(f"[english:{role}] {source.id} ({source.name}) FAIL: {exc}")
            continue
        picked_from_source = 0
        for candidate in candidates:
            if len(results) >= limit:
                break
            if is_duplicate(candidate, seen):
                log(f"[english:{role}] {source.id}: skip duplicate '{candidate.title[:40]}'")
                continue
            mark_seen(candidate, seen)
            results.append(candidate)
            picked_from_source += 1
            log(f"[english:{role}] PICK {source.id} ({source.name}): {candidate.title[:60]}")
        if picked_from_source == 0:
            log(f"[english:{role}] {source.id} ({source.name}): no usable candidate; trying next source")
    if not results:
        log(f"[english:{role}] ALL SOURCES FAILED / no usable candidate")
    return results


def _select_english_items(
    sources: list[Source],
    ctx: Context,
    seen: set[tuple[str, str]],
    count: int,
    log: Callable[[str], None],
) -> list[dict[str, Any]]:
    sentences = _collect_english_role("sentence", sources, ctx, 1, seen, log)
    words = _collect_english_role("word", sources, ctx, count, seen, log)
    articles = _collect_english_role("article", sources, ctx, count, seen, log)
    sentence = sentences[0] if sentences else None
    items = _compose_english_items(sentence, words, articles, ctx.target_date.isoformat(), count)
    if not items:
        log("[english] ALL SOURCES FAILED / no usable candidate")
    return items


# ---------------- seen 列表（仅行业） ----------------

def seen_path(state_dir: Path) -> Path:
    return state_dir / SEEN_FILE_NAME


def _clean_seen_info(value: Any) -> dict[str, str] | None:
    if not isinstance(value, dict):
        return None
    info: dict[str, str] = {}
    for key in ("source_id", "category", "date", "title"):
        raw = value.get(key)
        if isinstance(raw, str):
            info[key] = raw
    if "date" not in info or not DATE_STR_RE.match(info["date"]):
        return None
    return info


def load_seen(state_dir: Path) -> dict[str, dict[str, str]]:
    path = seen_path(state_dir)
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict) or not isinstance(raw.get("items"), dict):
        return {}
    items: dict[str, dict[str, str]] = {}
    for key, value in raw["items"].items():
        if not isinstance(key, str):
            continue
        info = _clean_seen_info(value)
        if info is not None:
            items[key] = info
    return items


def effective_seen_keys(seen_items: dict[str, dict[str, str]], target_date_str: str) -> set[str]:
    # 同一天已选过的条目仍可再次命中，保证同日重跑幂等；其它日期已选过的才算已读
    return {
        key
        for key, info in seen_items.items()
        if info.get("date") != target_date_str
    }


def normalize_seen(
    entries: dict[str, dict[str, str]],
    max_items: int,
    max_days: int,
    today: date,
) -> dict[str, dict[str, str]]:
    cutoff = (today - timedelta(days=max_days - 1)).isoformat()
    kept = [
        (key, info)
        for key, info in entries.items()
        if info.get("date", "") >= cutoff
    ]
    kept.sort(key=lambda pair: (pair[1].get("date", ""), pair[0]), reverse=True)
    kept = kept[:max_items]
    return {key: info for key, info in sorted(kept, key=lambda pair: pair[0])}


def update_seen(
    state_dir: Path,
    seen_items: dict[str, dict[str, str]],
    candidates: list[Candidate],
    date_str: str,
    settings: Settings,
    log: Callable[[str], None],
    today: date | None = None,
) -> bool:
    if not candidates:
        log("[seen] unchanged (no industry picks)")
        return False
    entries = {key: dict(info) for key, info in seen_items.items()}
    for candidate in candidates:
        key = url_key(candidate.url)
        entries[key] = {
            "source_id": candidate.source_id,
            "category": candidate.category,
            "date": date_str,
            "title": candidate.title[:120],
        }
    normalized = normalize_seen(
        entries,
        settings.seen_max_items,
        settings.seen_max_days,
        today or today_shanghai(),
    )
    if normalized == seen_items:
        log(f"[seen] unchanged ({len(normalized)} item(s))")
        return False
    document = {
        "schema_version": SEEN_SCHEMA_VERSION,
        "updated_at": now_shanghai_iso(),
        "items": normalized,
    }
    atomic_write_text(seen_path(state_dir), dump_json(document))
    log(f"[seen] updated: {len(normalized)} item(s) (industry picks: {len(candidates)})")
    return True


# ---------------- 写入 / 清理 / index ----------------

def build_day_document(date_str: str, items: list[dict[str, Any]], generated_at: str) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "date": date_str,
        "generated_at": generated_at,
        "items": items,
    }


def dump_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def upsert_day_file(path: Path, date_str: str, items: list[dict[str, Any]], generated_at: str) -> bool:
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            existing = None
        if (
            isinstance(existing, dict)
            and existing.get("schema_version") == SCHEMA_VERSION
            and existing.get("date") == date_str
            and existing.get("items") == items
        ):
            return False
    document = build_day_document(date_str, items, generated_at)
    atomic_write_text(path, dump_json(document))
    return True


def apply_retention(
    output_dir: Path,
    keep_days: int,
    today: date,
    log: Callable[[str], None] | None = None,
) -> list[str]:
    cutoff = today - timedelta(days=keep_days - 1)
    removed: list[str] = []
    if not output_dir.exists():
        return removed
    for path in sorted(output_dir.iterdir()):
        if not path.is_file():
            continue
        match = DAY_FILE_RE.match(path.name)
        if not match:
            continue
        try:
            file_date = date.fromisoformat(match.group(1))
        except ValueError:
            continue
        if file_date < cutoff:
            path.unlink()
            removed.append(path.name)
            if log is not None:
                log(f"[retention] remove {path.name} (older than {cutoff.isoformat()})")
    return removed


def build_index(output_dir: Path) -> dict[str, Any] | None:
    entries: list[dict[str, Any]] = []
    if output_dir.exists():
        for path in sorted(output_dir.iterdir()):
            if not path.is_file():
                continue
            match = DAY_FILE_RE.match(path.name)
            if not match:
                continue
            date_str = match.group(1)
            try:
                day = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(day, dict):
                continue
            items = day.get("items")
            if not isinstance(items, list):
                items = []
            categories: list[str] = []
            titles: dict[str, str] = {}
            for category in CATEGORY_ORDER:
                for item in items:
                    if isinstance(item, dict) and item.get("category") == category:
                        categories.append(category)
                        titles[category] = str(item.get("title") or "")
                        break
            entries.append({"date": date_str, "categories": categories, "titles": titles})
    if not entries:
        return None
    entries.sort(key=lambda entry: entry["date"], reverse=True)
    return {
        "schema_version": SCHEMA_VERSION,
        "latest_date": entries[0]["date"],
        "days": entries,
    }


def write_index_if_changed(output_dir: Path, index: dict[str, Any]) -> bool:
    index_path = output_dir / "index.json"
    text = dump_json(index)
    if index_path.exists():
        try:
            if index_path.read_text(encoding="utf-8") == text:
                return False
        except OSError:
            pass
    atomic_write_text(index_path, text)
    return True


def run_daily(
    settings: Settings,
    sources: list[Source],
    ctx: Context,
    output_dir: Path,
    *,
    state_dir: Path | None = None,
    dry_run: bool = False,
    cleanup: bool = True,
    log: Callable[[str], None] | None = None,
) -> int:
    if log is None:
        log = lambda message: print(message, file=sys.stderr)  # noqa: E731
    if state_dir is None:
        state_dir = ROOT / settings.state_dir

    date_str = ctx.target_date.isoformat()
    count = settings.recommendations_per_category
    seen_state = load_seen(state_dir)
    seen_keys = effective_seen_keys(seen_state, date_str)
    intraday_seen: set[tuple[str, str]] = set()
    items: list[dict[str, Any]] = []

    industry_items, industry_candidates = _select_industry_items(
        sources, ctx, seen_keys, intraday_seen, count, log
    )
    items.extend(industry_items)
    other_items = _select_other_items(sources, ctx, intraday_seen, count, log)
    items.extend(other_items)
    english_items = _select_english_items(sources, ctx, intraday_seen, count, log)
    items.extend(english_items)

    items.sort(key=lambda item: CATEGORY_ORDER.index(item["category"]))

    if not items:
        log("[day] ERROR: all enabled sources failed; no files changed")
        return 1

    if dry_run:
        document = build_day_document(date_str, items, now_shanghai_iso())
        print(dump_json(document), end="")
        log(f"[day] dry-run: 未写任何文件（{len(items)} items）")
        return 0

    output_dir.mkdir(parents=True, exist_ok=True)
    day_path = output_dir / f"{date_str}.json"
    wrote_day = upsert_day_file(day_path, date_str, items, now_shanghai_iso())
    log(f"[day] {day_path.name}: {'written' if wrote_day else 'unchanged (skipped)'} ({len(items)} items)")

    if industry_candidates:
        update_seen(state_dir, seen_state, industry_candidates, date_str, settings, log)

    if cleanup:
        removed = apply_retention(output_dir, settings.keep_days, today_shanghai(), log)
        if not removed:
            log("[retention] nothing to remove")
    else:
        log("[retention] skipped (--no-cleanup)")

    index = build_index(output_dir)
    if index is None:
        log("[index] WARN: no day files found; index not written")
    else:
        wrote_index = write_index_if_changed(output_dir, index)
        state = "updated" if wrote_index else "unchanged (skipped)"
        log(f"[index] {state}: {len(index['days'])} day(s), latest={index['latest_date']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Daily Bits fetch CLI (daily generation / single-source test)")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG), help="sources.yaml 路径")
    parser.add_argument("--source", help="只测试某个源 id（含 disabled 源，不写文件）")
    parser.add_argument("--date", help="目标日期 YYYY-MM-DD（默认 Asia/Shanghai 今天）")
    parser.add_argument("--dry-run", action="store_true", help="只选稿/打印，不写不删任何文件")
    parser.add_argument("--no-cleanup", action="store_true", help="跳过 KEEP_DAYS 清理")
    parser.add_argument("--output-dir", help="覆盖 settings.output_dir（默认 仓库根/public/data）")
    parser.add_argument("--state-dir", help="覆盖 settings.state_dir（默认 仓库根/state）")
    args = parser.parse_args(argv)

    settings, sources = load_config(Path(args.config))
    try:
        target_date = parse_target_date(args.date) if args.date else today_shanghai()
    except ValueError as exc:
        parser.error(str(exc))
    ctx = build_context(settings, target_date)

    if args.source:
        matches = [s for s in sources if s.id == args.source]
        if not matches:
            print(f"unknown source id: {args.source}", file=sys.stderr)
            print("available ids: " + ", ".join(s.id for s in sources), file=sys.stderr)
            return 2
        source = matches[0]
        base_payload = {
            "dry_run": args.dry_run,
            "target_date": target_date.isoformat(),
            "source": source_to_dict(source),
        }
        try:
            candidates = fetch_source(source, ctx)
        except FetchError as exc:
            payload = {"ok": False, **base_payload, "error": str(exc)}
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 1
        payload = {"ok": True, **base_payload, "count": len(candidates), "candidates": [c.to_dict() for c in candidates]}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    output_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else ROOT / settings.output_dir
    state_dir = Path(args.state_dir).expanduser().resolve() if args.state_dir else ROOT / settings.state_dir
    return run_daily(
        settings,
        sources,
        ctx,
        output_dir,
        state_dir=state_dir,
        dry_run=args.dry_run,
        cleanup=not args.no_cleanup,
    )


if __name__ == "__main__":
    raise SystemExit(main())
