"""Minimal Mastodon API client utilities for gathering trend context."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import httpx
import logging

DEFAULT_INSTANCE = "https://mastodon.social"
USER_AGENT = "DigitalMarketingInsights/0.1"

logger = logging.getLogger(__name__)


class MastodonAPIError(RuntimeError):
    pass


async def fetch_trending_tags(
    *,
    instance: str = DEFAULT_INSTANCE,
    limit: int = 10,
) -> List[Dict[str, Any]]:
    url = f"{instance.rstrip('/')}/api/v1/trends/tags"
    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=10.0) as client:
        response = await client.get(url, params={"limit": limit})
    if response.status_code != httpx.codes.OK:
        raise MastodonAPIError(
            f"Failed to fetch trending tags from {instance}: {response.status_code} {response.text}"
        )
    return response.json()


async def fetch_tag_statuses(
    tag: str,
    *,
    instance: str = DEFAULT_INSTANCE,
    limit: int = 20,
) -> List[Dict[str, Any]]:
    url = f"{instance.rstrip('/')}/api/v1/timelines/tag/{tag}"
    params = {"limit": limit}
    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=10.0) as client:
        response = await client.get(url, params=params)
    if response.status_code == httpx.codes.NOT_FOUND:
        logger.info("Mastodon tag %s not found on %s", tag, instance)
        return []
    if response.status_code != httpx.codes.OK:
        raise MastodonAPIError(
            f"Failed to fetch tag timeline {tag} from {instance}: {response.status_code} {response.text}"
        )
    return response.json()


def summarise_status(status: Dict[str, Any]) -> Dict[str, Optional[str]]:
    account = status.get("account", {})
    content = status.get("content", "")
    summary = {
        "id": status.get("id"),
        "url": status.get("url"),
        "account": account.get("acct"),
        "followers": account.get("followers_count"),
        "boosts": status.get("reblogs_count"),
        "replies": status.get("replies_count"),
        "favourites": status.get("favourites_count"),
        "content": _strip_html(content)[:280],
    }
    return summary


def _strip_html(html: str) -> str:
    # naive HTML tag stripper; good enough for Mastodon content summaries
    import re

    text = re.sub(r"<[^>]+>", "", html)
    return re.sub(r"\s+", " ", text).strip()
