#!/usr/bin/env python3
"""每天学一点（Daily Bits）抓取 CLI。

能力：
  - 单源测试：--source <id> [--date YYYY-MM-DD] [--dry-run]（不写任何文件）
  - 日常生成：不带 --source，按分类优先级选稿，写入 public/data/YYYY-MM-DD.json，
    按 KEEP_DAYS 清理超期日文件并确定性重建 index.json
  - --dry-run：只选稿并打印结果 JSON，不写/不删任何文件
  - --date：指定目标日期（补数/测试）；保留策略仍以真实上海今天为基准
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
VALID_ROLES = {"item", "sentence", "word"}
SCHEMA_VERSION = 1
DAY_FILE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.json$")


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
    if not isinstance(settings.keep_days, int) or settings.keep_days < 1:
        raise SystemExit("settings.keep_days must be an integer >= 1")
    if not isinstance(settings.summary_max_chars, int) or settings.summary_max_chars < 1:
        raise SystemExit("settings.summary_max_chars must be an integer >= 1")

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


def _item_from_candidate(candidate: Candidate, date_str: str) -> dict[str, Any]:
    return {
        "id": f"{candidate.category}-{date_str}",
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


def compose_english_item(
    sentence: Candidate | None,
    word: Candidate | None,
    date_str: str,
) -> dict[str, Any] | None:
    if sentence is None and word is None:
        return None
    base = sentence or word
    assert base is not None

    extra: dict[str, Any] = {}
    if sentence is not None:
        extra.update(sentence.extra or {})
    if word is not None:
        extra.update(word.extra or {})

    tags: list[str] = []
    for candidate in (sentence, word):
        if candidate is None:
            continue
        for tag in candidate.tags:
            if tag not in tags:
                tags.append(tag)

    source_name = base.source
    if sentence is not None and word is not None and sentence.source != word.source:
        source_name = f"{sentence.source} + {word.source}"

    parts: list[str] = []
    if "sentence" in extra:
        parts.append("每日一句")
    if "word" in extra:
        parts.append("每日单词")
    content = " + ".join(parts)

    published = base.published_at
    if not published and word is not None:
        published = word.published_at

    return {
        "id": f"english-{date_str}",
        "category": "english",
        "title": base.title,
        "summary": base.summary,
        "content": content,
        "url": base.url,
        "source": source_name,
        "published_at": published,
        "language": "en",
        "tags": tags,
        "extra": extra,
    }


def _select_single_item(
    category: str,
    sources: list[Source],
    ctx: Context,
    seen: set[tuple[str, str]],
    log: Callable[[str], None],
) -> dict[str, Any] | None:
    candidates_sources = sorted(
        (s for s in sources if s.enabled and s.category == category and s.role == "item"),
        key=lambda s: (s.priority, s.id),
    )
    if not candidates_sources:
        log(f"[{category}] no enabled sources")
        return None
    for source in candidates_sources:
        try:
            candidates = fetch_source(source, ctx)
        except FetchError as exc:
            log(f"[{category}] {source.id} ({source.name}) FAIL: {exc}")
            continue
        picked: Candidate | None = None
        for candidate in candidates:
            if is_duplicate(candidate, seen):
                log(f"[{category}] {source.id}: skip duplicate '{candidate.title[:40]}'")
                continue
            picked = candidate
            break
        if picked is None:
            log(f"[{category}] {source.id} ({source.name}): no non-duplicate candidate; trying next source")
            continue
        mark_seen(picked, seen)
        log(
            f"[{category}] PICK {source.id} ({source.name}): {picked.title[:60]} "
            f"| published={picked.published_at}"
        )
        return _item_from_candidate(picked, ctx.target_date.isoformat())
    log(f"[{category}] ALL SOURCES FAILED / no usable candidate")
    return None


def _select_english_item(
    sources: list[Source],
    ctx: Context,
    seen: set[tuple[str, str]],
    log: Callable[[str], None],
) -> dict[str, Any] | None:
    date_str = ctx.target_date.isoformat()

    def pick_role(role: str) -> Candidate | None:
        role_sources = sorted(
            (s for s in sources if s.enabled and s.category == "english" and s.role == role),
            key=lambda s: (s.priority, s.id),
        )
        if not role_sources:
            log(f"[english:{role}] no enabled sources")
            return None
        for source in role_sources:
            try:
                candidates = fetch_source(source, ctx)
            except FetchError as exc:
                log(f"[english:{role}] {source.id} ({source.name}) FAIL: {exc}")
                continue
            for candidate in candidates:
                if is_duplicate(candidate, seen):
                    log(f"[english:{role}] {source.id}: skip duplicate '{candidate.title[:40]}'")
                    continue
                log(f"[english:{role}] PICK {source.id} ({source.name}): {candidate.title[:60]}")
                return candidate
            log(f"[english:{role}] {source.id} ({source.name}): no non-duplicate candidate; trying next source")
        log(f"[english:{role}] ALL SOURCES FAILED / no usable candidate")
        return None

    sentence = pick_role("sentence")
    word = pick_role("word")
    item = compose_english_item(sentence, word, date_str)
    if item is None:
        log("[english] ALL SOURCES FAILED / no usable candidate")
        return None
    if sentence is not None:
        mark_seen(sentence, seen)
    if word is not None:
        mark_seen(word, seen)
    return item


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
    dry_run: bool = False,
    cleanup: bool = True,
    log: Callable[[str], None] | None = None,
) -> int:
    if log is None:
        log = lambda message: print(message, file=sys.stderr)  # noqa: E731

    date_str = ctx.target_date.isoformat()
    seen: set[tuple[str, str]] = set()
    items: list[dict[str, Any]] = []

    industry = _select_single_item("industry", sources, ctx, seen, log)
    if industry is not None:
        items.append(industry)
    other = _select_single_item("other", sources, ctx, seen, log)
    if other is not None:
        items.append(other)
    english = _select_english_item(sources, ctx, seen, log)
    if english is not None:
        items.append(english)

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

    if args.output_dir:
        output_dir = Path(args.output_dir).expanduser().resolve()
    else:
        output_dir = ROOT / settings.output_dir
    return run_daily(
        settings,
        sources,
        ctx,
        output_dir,
        dry_run=args.dry_run,
        cleanup=not args.no_cleanup,
    )


if __name__ == "__main__":
    raise SystemExit(main())
