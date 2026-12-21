#!/usr/bin/env python3
"""每天学一点（Daily Bits）抓取 CLI。

第 2 步能力：
  - 逐源测试：--source <id> [--date YYYY-MM-DD] [--dry-run]
  - 健康检查：不带 --source，遍历所有 enabled 源并打印 OK/FAIL
  - 不写任何文件（写入日数据/清理/index 在第 3 步接入）
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

from adapters import get_adapter
from adapters.base import (
    Candidate,
    Context,
    FetchError,
    Settings,
    Source,
    parse_target_date,
    today_shanghai,
)

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config" / "sources.yaml"
DEFAULT_FALLBACK_WORDS = ROOT / "config" / "fallback_words.txt"
CATEGORY_ORDER = ["industry", "english", "other"]
VALID_TYPES = {"rss", "json"}
VALID_ROLES = {"item", "sentence", "word"}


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


def pick_word_hint(words: list[str], target_date) -> str:
    if not words:
        return ""
    return words[target_date.toordinal() % len(words)]


def build_context(settings: Settings, target_date) -> Context:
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


def source_to_dict(source: Source) -> dict:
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Daily Bits fetch CLI (per-source test / health check)")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG), help="sources.yaml 路径")
    parser.add_argument("--source", help="只测试某个源 id（含 disabled 源）")
    parser.add_argument("--date", help="目标日期 YYYY-MM-DD（默认 Asia/Shanghai 今天）")
    parser.add_argument("--dry-run", action="store_true", help="只测试/打印，不写任何文件")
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

    print(f"dry_run={args.dry_run} target_date={target_date.isoformat()} word_hint={ctx.word_hint!r}")
    enabled = sorted(
        (s for s in sources if s.enabled),
        key=lambda s: (CATEGORY_ORDER.index(s.category), s.priority, s.id),
    )
    ok_by_category = {category: 0 for category in CATEGORY_ORDER}
    failures = 0
    for source in enabled:
        try:
            candidates = fetch_source(source, ctx)
        except FetchError as exc:
            failures += 1
            print(f"FAIL [{source.category}] {source.id} ({source.name}): {exc}")
            continue
        ok_by_category[source.category] += 1
        top = candidates[0]
        print(
            f"OK   [{source.category}] {source.id} ({source.name}): {len(candidates)} candidate(s) | top: {top.title[:48]}"
        )
    missing = [category for category, count in ok_by_category.items() if count == 0]
    print(
        f"summary: enabled={len(enabled)} ok={len(enabled) - failures} fail={failures} per_category={ok_by_category}"
    )
    if missing:
        print("category without any OK source: " + ", ".join(missing), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
