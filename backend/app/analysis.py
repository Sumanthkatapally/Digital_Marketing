"""Analytical utilities for Reddit marketing insights."""
from __future__ import annotations

import collections
import math
import statistics
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Tuple

from .reddit_client import RedditPost

STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "but",
    "by",
    "for",
    "from",
    "has",
    "have",
    "i",
    "in",
    "is",
    "it",
    "its",
    "of",
    "on",
    "or",
    "that",
    "the",
    "to",
    "was",
    "were",
    "with",
    "you",
    "your",
}


def _tokenize(text: str) -> Iterable[str]:
    for raw in text.lower().split():
        token = "".join(ch for ch in raw if ch.isalnum())
        if token and token not in STOP_WORDS and len(token) > 2:
            yield token


def summarize_activity(posts: Iterable[RedditPost]) -> Dict[str, List[int]]:
    hourly_counts = [0] * 24
    weekday_counts = [0] * 7
    for post in posts:
        timestamp = datetime.fromtimestamp(post.created_utc, tz=timezone.utc)
        hourly_counts[timestamp.hour] += 1
        weekday_counts[timestamp.weekday()] += 1
    return {
        "hourly_counts": hourly_counts,
        "weekday_counts": weekday_counts,
    }


def find_peak_hours(hourly_counts: List[int], top_n: int = 3) -> List[int]:
    pairs = sorted(
        enumerate(hourly_counts),
        key=lambda item: (item[1], -item[0]),
        reverse=True,
    )
    return [hour for hour, count in pairs[:top_n] if count > 0]


def extract_keyword_signals(posts: Iterable[RedditPost], top_n: int = 25) -> List[Tuple[str, int]]:
    counter: Dict[str, int] = collections.Counter()
    for post in posts:
        tokens = list(_tokenize(post.title))
        if post.selftext:
            tokens.extend(_tokenize(post.selftext))
        counter.update(tokens)
    return counter.most_common(top_n)


def score_engagement(posts: Iterable[RedditPost]) -> Dict[str, float]:
    scores = [post.score for post in posts]
    comments = [post.num_comments for post in posts]
    def _safe_mean(values: List[int]) -> float:
        return float(statistics.mean(values)) if values else 0.0

    return {
        "avg_score": round(_safe_mean(scores), 2),
        "avg_comments": round(_safe_mean(comments), 2),
        "score_std": round(statistics.pstdev(scores), 2) if len(scores) > 1 else 0.0,
        "comment_std": round(statistics.pstdev(comments), 2) if len(comments) > 1 else 0.0,
        "engagement_index": round(_engagement_index(scores, comments), 2),
    }


def _engagement_index(scores: List[int], comments: List[int]) -> float:
    if not scores or not comments:
        return 0.0
    score_norm = statistics.mean(scores)
    comment_norm = statistics.mean(comments)
    return math.sqrt(max(score_norm, 0) * max(comment_norm, 0))


def extract_flair_usage(posts: Iterable[RedditPost]) -> List[Tuple[str, int]]:
    counter: Dict[str, int] = collections.Counter()
    for post in posts:
        if post.flair:
            counter[post.flair] += 1
    return counter.most_common()
