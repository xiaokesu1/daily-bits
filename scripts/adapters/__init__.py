from __future__ import annotations

from typing import Callable

from .base import Candidate, Context, FetchError, Source
from .json_api import fetch_dictionaryapi, fetch_iciba, fetch_wikimedia_ontoday, fetch_zhihu_daily
from .rss import fetch_mw_wotd, fetch_rss

Adapter = Callable[[Source, Context], list[Candidate]]

ADAPTERS: dict[str, Adapter] = {
    "rss": fetch_rss,
    "mw_wotd": fetch_mw_wotd,
    "iciba": fetch_iciba,
    "dictionaryapi": fetch_dictionaryapi,
    "zhihu_daily": fetch_zhihu_daily,
    "wikimedia_ontoday": fetch_wikimedia_ontoday,
}


def get_adapter(name: str) -> Adapter:
    try:
        return ADAPTERS[name]
    except KeyError as exc:
        raise FetchError(f"unknown adapter: {name}") from exc


__all__ = ["ADAPTERS", "get_adapter", "FetchError"]
