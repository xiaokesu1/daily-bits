from __future__ import annotations

import calendar
import html
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlparse

import requests

SHANGHAI_TZ = timezone(timedelta(hours=8), "Asia/Shanghai")


class FetchError(Exception):
    """Raised when a source cannot be fetched or parsed."""


@dataclass
class Settings:
    timezone: str = "Asia/Shanghai"
    keep_days: int = 30
    summary_max_chars: int = 200
    content_max_chars: int = 300
    article_max_chars: int = 1200
    recommendations_per_category: int = 3
    state_dir: str = "state"
    seen_max_items: int = 300
    seen_max_days: int = 180
    user_agent: str = "DailyBits/0.2 (+https://github.com/xiaokesu1/daily-bits)"
    default_timeout: int = 15
    max_bytes: int = 4_000_000
    output_dir: str = "public/data"


@dataclass
class Source:
    id: str
    name: str
    category: str
    type: str
    url: str
    enabled: bool = True
    priority: int = 100
    timeout: int = 15
    role: str = "item"
    adapter: str | None = None
    language: str = "zh"
    group: str = ""
    notes: str = ""

    @property
    def adapter_name(self) -> str:
        return self.adapter or self.type


@dataclass
class Context:
    settings: Settings
    target_date: date
    word_hint: str = ""
    fallback_words: list[str] = field(default_factory=list)


@dataclass
class Candidate:
    source_id: str
    category: str
    role: str
    title: str
    summary: str
    url: str
    source: str
    published_at: str | None = None
    language: str = "zh"
    content: str = ""
    tags: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "category": self.category,
            "role": self.role,
            "title": self.title,
            "summary": self.summary,
            "content": self.content,
            "url": self.url,
            "source": self.source,
            "published_at": self.published_at,
            "language": self.language,
            "tags": self.tags,
            "extra": self.extra,
        }


_BLOCK_TAGS = {
    "br",
    "p",
    "div",
    "li",
    "ul",
    "ol",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "blockquote",
    "tr",
    "td",
    "th",
    "section",
    "article",
    "figure",
    "figcaption",
    "hr",
    "img",
}

_BOILERPLATE_RE = re.compile(r"#?欢迎关注[^。！？\n]*?公众号[^。！？\n]*[。！？]?")
_VIEW_LINK_RE = re.compile(r"(?:点击)?(?:查看原文|查看全文|阅读原文)")
_PLACEHOLDER_TEXTS = {"查看原文", "查看全文", "点击查看原文", "阅读原文"}
# 严格 ISO 日期（CLI 入参与文件名校验）
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_COMPACT_DATE_RE = re.compile(r"^\d{8}$")
_YMD_SEP_RE = re.compile(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$")


class _HTMLTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._skip_depth += 1
        elif tag in _BLOCK_TAGS:
            self._parts.append(" ")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _BLOCK_TAGS:
            self._parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self._skip_depth = max(0, self._skip_depth - 1)
        elif tag in _BLOCK_TAGS:
            self._parts.append(" ")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._parts.append(data)

    def text(self) -> str:
        return "".join(self._parts)


def today_shanghai(now: datetime | None = None) -> date:
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(SHANGHAI_TZ).date()


def now_shanghai_iso() -> str:
    return datetime.now(SHANGHAI_TZ).isoformat(timespec="seconds")


def parse_target_date(text: str) -> date:
    if not _DATE_RE.match(text):
        raise ValueError(f"invalid --date '{text}', expected YYYY-MM-DD")
    return date.fromisoformat(text)


def strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = str(raw)
    if "<" in text or ">" in text:
        parser = _HTMLTextExtractor()
        try:
            parser.feed(text)
            parser.close()
            text = parser.text()
        except Exception:
            text = re.sub(r"<[^>]+>", " ", text)
            text = html.unescape(text)
    else:
        text = html.unescape(text)
    text = text.replace("\xa0", " ").replace("\u200b", "")
    text = _BOILERPLATE_RE.sub(" ", text)
    text = _VIEW_LINK_RE.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if text in _PLACEHOLDER_TEXTS or not re.search(r"[0-9A-Za-z\u4e00-\u9fff]", text):
        return ""
    return text


def truncate(text: str, limit: int) -> str:
    if limit <= 0 or len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def clean_summary(raw: str | None, limit: int) -> str:
    text = strip_html(raw)
    if not text:
        return ""
    return truncate(text, limit)


def sanitize_url(raw: Any, base: str | None = None) -> str | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if base:
        text = urljoin(base, text)
    parsed = urlparse(text)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    return text


def sanitize_tags(raw_tags: Any, limit: int = 5) -> list[str]:
    if not isinstance(raw_tags, (list, tuple)):
        return []
    result: list[str] = []
    for raw in raw_tags:
        if raw is None:
            continue
        tag = strip_html(str(raw))
        if not tag:
            continue
        tag = re.sub(r"\s+", " ", tag).strip()
        if tag and tag not in result:
            result.append(tag)
        if len(result) >= limit:
            break
    return result


def iso_from_date(value: date) -> str:
    return datetime(value.year, value.month, value.day, tzinfo=SHANGHAI_TZ).isoformat(timespec="seconds")


def iso_from_date_text(text: Any) -> str | None:
    if text is None:
        return None
    raw = str(text).strip()
    try:
        if _DATE_RE.match(raw):
            return iso_from_date(date.fromisoformat(raw))
        if _COMPACT_DATE_RE.match(raw):
            return iso_from_date(date(int(raw[:4]), int(raw[4:6]), int(raw[6:8])))
        match = _YMD_SEP_RE.match(raw)
        if match:
            return iso_from_date(date(int(match.group(1)), int(match.group(2)), int(match.group(3))))
    except ValueError:
        return None
    return None


def iso_from_struct(struct_time: Any) -> str | None:
    if not struct_time:
        return None
    try:
        timestamp = calendar.timegm(struct_time)
    except Exception:
        return None
    dt = datetime.fromtimestamp(timestamp, tz=timezone.utc).astimezone(SHANGHAI_TZ)
    return dt.isoformat(timespec="seconds")


def http_get(url: str, *, timeout: int, user_agent: str, max_bytes: int) -> bytes:
    headers = {"User-Agent": user_agent, "Accept": "*/*"}
    try:
        with requests.get(url, headers=headers, timeout=timeout, stream=True) as resp:
            if resp.status_code >= 400:
                raise FetchError(f"HTTP {resp.status_code} for {url}")
            chunks: list[bytes] = []
            total = 0
            for chunk in resp.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    raise FetchError(f"response exceeds {max_bytes} bytes: {url}")
                chunks.append(chunk)
            return b"".join(chunks)
    except requests.RequestException as exc:
        raise FetchError(f"request failed: {exc}") from exc
