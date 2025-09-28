"""
Reddit API client utilities for interacting with the public endpoints.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import httpx
import logging

BASE_URL = "https://www.reddit.com"
USER_AGENT = "DigitalMarketingInsights/0.1"

logger = logging.getLogger(__name__)


class RedditAPIError(RuntimeError):
    pass


@dataclass
class RedditPost:
    id: str
    title: str
    selftext: str
    score: int
    num_comments: int
    created_utc: float
    author: str
    url: str
    flair: Optional[str]
    subreddit: str

    @classmethod
    def from_api(cls, data: Dict[str, Any]) -> "RedditPost":
        post_data = data.get("data", {})
        return cls(
            id=post_data.get("id", ""),
            title=post_data.get("title", ""),
            selftext=post_data.get("selftext", ""),
            score=post_data.get("score", 0),
            num_comments=post_data.get("num_comments", 0),
            created_utc=float(post_data.get("created_utc", 0.0)),
            author=post_data.get("author", ""),
            url=post_data.get("url", ""),
            flair=post_data.get("link_flair_text"),
            subreddit=post_data.get("subreddit", ""),
        )


async def _fetch_listing(
    client: httpx.AsyncClient,
    subreddit: str,
    listing: str = "new",
    limit: int = 100,
    params: Optional[Dict[str, Any]] = None,
) -> List[RedditPost]:
    params = params.copy() if params else {}
    params.setdefault("limit", str(limit))
    url = f"{BASE_URL}/r/{subreddit}/{listing}.json"
    logger.info("Requesting %s posts from %s", listing, url)
    response = await client.get(url, params=params)
    if response.status_code != httpx.codes.OK:
        logger.warning(
            "Reddit request failed for r/%s %s (status %s)",
            subreddit,
            listing,
            response.status_code,
        )
        raise RedditAPIError(
            f"Failed to fetch /r/{subreddit}/{listing}: {response.status_code} {response.text}"
        )
    payload = response.json()
    children = payload.get("data", {}).get("children", [])
    logger.info("Fetched %s items for r/%s %s listing", len(children), subreddit, listing)
    return [RedditPost.from_api(child) for child in children]


async def fetch_subreddit_snapshot(
    subreddit: str,
    *,
    limit: int = 100,
    include_hot: bool = True,
    include_top: bool = False,
) -> Dict[str, List[RedditPost]]:
    headers = {"User-Agent": USER_AGENT}
    async with httpx.AsyncClient(headers=headers, timeout=httpx.Timeout(10.0)) as client:
        tasks = [
            _fetch_listing(client, subreddit, "new", limit=limit),
        ]
        listings = ["new"]
        if include_hot:
            tasks.append(_fetch_listing(client, subreddit, "hot", limit=limit))
            listings.append("hot")
        if include_top:
            tasks.append(
                _fetch_listing(
                    client,
                    subreddit,
                    "top",
                    limit=limit,
                    params={"t": "week"},
                )
            )
            listings.append("top")
        results = await asyncio.gather(*tasks)
    breakdown = {name: len(posts) for name, posts in zip(listings, results)}
    logger.info("Snapshot for r/%s listings: %s", subreddit, breakdown)
    return dict(zip(listings, results))


async def fetch_subreddit_about(subreddit: str) -> Dict[str, Any]:
    headers = {"User-Agent": USER_AGENT}
    url = f"{BASE_URL}/r/{subreddit}/about.json"
    logger.info("Requesting subreddit metadata from %s", url)
    async with httpx.AsyncClient(headers=headers, timeout=httpx.Timeout(10.0)) as client:
        response = await client.get(url)
        if response.status_code != httpx.codes.OK:
            logger.warning(
                "About request failed for r/%s (status %s)",
                subreddit,
                response.status_code,
            )
            raise RedditAPIError(
                f"Failed to fetch subreddit about info: {response.status_code} {response.text}"
            )
        data = response.json().get("data", {})
        logger.info(
            "About data for r/%s: subscribers=%s active_user_count=%s",
            subreddit,
            data.get("subscribers"),
            data.get("active_user_count"),
        )
        return data
