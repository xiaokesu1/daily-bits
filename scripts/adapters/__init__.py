from __future__ import annotations

from typing import Callable

from .base import Candidate, Context, FetchError, Source
from .json_api import (
    fetch_dictionaryapi,
    fetch_iciba,
    fetch_selectdb_blog,
    fetch_wikimedia_ontoday,
    fetch_zhihu_daily,
)
from .rss import (
    fetch_doris_releases,
    fetch_mw_wotd,
    fetch_newsinlevels,
    fetch_rss,
)

Adapter = Callable[[Source, Context], list[Candidate]]

ADAPTERS: dict[str, Adapter] = {
    "rss": fetch_rss,
    "selectdb_blog": fetch_selectdb_blog,
    "doris_releases": fetch_doris_releases,
    "newsinlevels": fetch_newsinlevels,
    "mw_wotd": fetch_mw_wotd,
    "iciba": fetch_iciba,
    "zhihu_daily": fetch_zhihu_daily,
    # 以下为保留的插件适配器（不在定稿默认清单内，需要时在 YAML 加回即可）
    "dictionaryapi": fetch_dictionaryapi,
    "wikimedia_ontoday": fetch_wikimedia_ontoday,
}


def get_adapter(name: str) -> Adapter:
    try:
        return ADAPTERS[name]
    except KeyError as exc:
        raise FetchError(f"unknown adapter: {name}") from exc


__all__ = ["ADAPTERS", "get_adapter", "FetchError"]
