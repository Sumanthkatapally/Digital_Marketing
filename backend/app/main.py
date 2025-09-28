from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path
from dotenv import load_dotenv
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .analysis import (
    extract_flair_usage,
    extract_keyword_signals,
    find_peak_hours,
    score_engagement,
    summarize_activity,
)
from .content import ContentVariantGenerator
from .mastodon_client import (
    MastodonAPIError,
    fetch_tag_statuses,
    fetch_trending_tags,
    summarise_status,
)
from .reddit_client import RedditAPIError, RedditPost, fetch_subreddit_about, fetch_subreddit_snapshot

if not logging.getLogger().handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

ENV_PATH = Path(__file__).resolve().parent.parent / '.env'
ROOT_ENV_PATH = Path(__file__).resolve().parent.parent.parent / '.env'
if ENV_PATH.exists():
    load_dotenv(ENV_PATH)
elif ROOT_ENV_PATH.exists():
    load_dotenv(ROOT_ENV_PATH)
else:
    load_dotenv()

logger = logging.getLogger(__name__)

MASTODON_INSTANCE = os.getenv("MASTODON_INSTANCE", "https://mastodon.social")

app = FastAPI(title="Reddit Marketing Insights")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

generator = ContentVariantGenerator()


class VariantRequest(BaseModel):
    idea: str = Field(..., description="Core campaign concept or angle")
    subreddit: str = Field(..., description="Target subreddit without the r/ prefix")
    tones: List[str] = Field(default_factory=lambda: ["informal", "insightful", "story-driven"])
    variant_count: int = Field(default=3, ge=1, le=6)


class VariantResponse(BaseModel):
    title: str
    body: str
    cta: str | None = None


class CampaignPlanRequest(VariantRequest):
    pass


class CampaignPlanResponse(BaseModel):
    campaign_overview: str
    audience_signals: str
    timing_strategy: str
    content_variants: List[VariantResponse]
    next_steps: List[str]
    reddit_insights: Dict[str, Any] | None = None
    mastodon_context: Dict[str, Any] | None = None


@app.get("/health")
async def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/api/subreddit/{subreddit}")
async def subreddit_overview(subreddit: str) -> Dict[str, object]:
    logger.info("Fetching subreddit overview for r/%s", subreddit)
    try:
        snapshot_task = asyncio.create_task(
            fetch_subreddit_snapshot(subreddit, limit=75, include_hot=True, include_top=True)
        )
        about_task = asyncio.create_task(fetch_subreddit_about(subreddit))
        snapshot, about = await asyncio.gather(snapshot_task, about_task)
    except RedditAPIError as exc:  # pragma: no cover - network failure path
        logger.exception("Reddit API error for r/%s", subreddit)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    posts = _merge_posts(snapshot)
    if not posts:
        logger.info("No posts found for r/%s", subreddit)
        raise HTTPException(status_code=404, detail="No posts found for subreddit")

    activity = summarize_activity(posts)
    keywords = extract_keyword_signals(posts, top_n=30)
    flairs = extract_flair_usage(posts)
    engagement = score_engagement(posts)
    peak_hours = find_peak_hours(activity["hourly_counts"], top_n=5)

    listing_breakdown = {listing: len(items) for listing, items in snapshot.items()}
    logger.info(
        "r/%s snapshot totals: listings=%s unique_posts=%s peak_hours=%s",
        subreddit,
        listing_breakdown,
        len(posts),
        peak_hours,
    )
    logger.info(
        "r/%s top keywords: %s",
        subreddit,
        [keyword for keyword, _ in keywords[:10]],
    )
    logger.info(
        "r/%s top flairs: %s",
        subreddit,
        [flair for flair, _ in flairs[:10]],
    )

    return {
        "about": {
            "title": about.get("title"),
            "subscribers": about.get("subscribers"),
            "active_user_count": about.get("active_user_count"),
            "description": about.get("public_description"),
            "allow_comments": about.get("allow_videos"),
        },
        "activity": activity,
        "peak_hours_utc": peak_hours,
        "keywords": keywords,
        "flairs": flairs,
        "engagement": engagement,
    }


@app.post("/api/variants", response_model=List[VariantResponse])
async def generate_variants(payload: VariantRequest) -> List[VariantResponse]:
    logger.info(
        "Variant request: subreddit=r/%s variant_count=%s tones=%s idea_preview=%s",
        payload.subreddit,
        payload.variant_count,
        payload.tones,
        payload.idea[:120],
    )
    try:
        snapshot = await fetch_subreddit_snapshot(
            payload.subreddit, limit=50, include_hot=True, include_top=False
        )
    except RedditAPIError as exc:  # pragma: no cover
        logger.exception("Reddit API error during variant generation for r/%s", payload.subreddit)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    posts = _merge_posts(snapshot)
    community_signals = {
        "keywords": [keyword for keyword, _score in extract_keyword_signals(posts, top_n=20)],
        "flairs": [flair for flair, _count in extract_flair_usage(posts)],
    }
    mastodon_context = await _build_mastodon_context(community_signals["keywords"])
    if mastodon_context:
        community_signals["mastodon_tags"] = [
            sample.get("tag")
            for sample in mastodon_context.get("tag_samples", [])
            if sample and sample.get("tag")
        ]
        community_signals["mastodon_instance"] = mastodon_context.get("instance")
    try:
        variants = generator.generate(
            base_prompt=payload.idea,
            subreddit=payload.subreddit,
            tones=payload.tones,
            community_signals=community_signals,
            variant_count=payload.variant_count,
        )
    except (RuntimeError, ValueError) as exc:
        logger.exception("LLM variant generation failed for r/%s", payload.subreddit)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    logger.info(
        "Generated titles for r/%s: %s",
        payload.subreddit,
        [variant.get("title") for variant in variants],
    )
    return [VariantResponse(**variant) for variant in variants]


@app.post("/api/campaign-plan", response_model=CampaignPlanResponse)
async def generate_campaign_plan(payload: CampaignPlanRequest) -> CampaignPlanResponse:
    logger.info(
        "Campaign plan request: subreddit=r/%s variant_count=%s tones=%s",
        payload.subreddit,
        payload.variant_count,
        payload.tones,
    )
    try:
        snapshot_task = asyncio.create_task(
            fetch_subreddit_snapshot(payload.subreddit, limit=75, include_hot=True, include_top=True)
        )
        about_task = asyncio.create_task(fetch_subreddit_about(payload.subreddit))
        snapshot, about = await asyncio.gather(snapshot_task, about_task)
    except RedditAPIError as exc:  # pragma: no cover
        logger.exception("Reddit API error during campaign plan for r/%s", payload.subreddit)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    posts = _merge_posts(snapshot)
    if not posts:
        logger.info("No posts found for r/%s", payload.subreddit)
        raise HTTPException(status_code=404, detail="No posts found for subreddit")

    activity = summarize_activity(posts)
    keywords = extract_keyword_signals(posts, top_n=30)
    flairs = extract_flair_usage(posts)
    engagement = score_engagement(posts)
    peak_hours = find_peak_hours(activity["hourly_counts"], top_n=5)
    post_digest = _build_post_digest(posts, top_n=5)

    community_signals = {
        "keywords": [keyword for keyword, _score in keywords],
        "flairs": [flair for flair, _count in flairs],
    }
    insights = {
        "about": {
            "title": about.get("title"),
            "subscribers": about.get("subscribers"),
            "active_user_count": about.get("active_user_count"),
            "description": about.get("public_description"),
        },
        "activity": activity,
        "engagement": engagement,
        "peak_hours": peak_hours,
        "keywords": [
            {"keyword": keyword, "frequency": frequency} for keyword, frequency in keywords[:15]
        ],
        "flairs": [
            {"flair": flair, "count": count} for flair, count in flairs[:10]
        ],
        "top_posts": post_digest,
    }
    mastodon_context = await _build_mastodon_context(community_signals["keywords"])
    if mastodon_context:
        community_signals["mastodon_tags"] = [
            sample.get("tag")
            for sample in mastodon_context.get("tag_samples", [])
            if sample and sample.get("tag")
        ]
        insights["mastodon"] = mastodon_context

    try:
        plan_data = generator.generate_campaign_plan(
            base_prompt=payload.idea,
            subreddit=payload.subreddit,
            tones=payload.tones,
            community_signals=community_signals,
            insights=insights,
            variant_count=payload.variant_count,
        )
    except (RuntimeError, ValueError) as exc:
        logger.exception("LLM campaign plan failed for r/%s", payload.subreddit)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    logger.info("Campaign plan generated for r/%s", payload.subreddit)

    return CampaignPlanResponse(
        campaign_overview=plan_data.get("campaign_overview", ""),
        audience_signals=plan_data.get("audience_signals", ""),
        timing_strategy=plan_data.get("timing_strategy", ""),
        content_variants=[VariantResponse(**variant) for variant in plan_data.get("content_variants", [])],
        next_steps=plan_data.get("next_steps", []),
        reddit_insights=insights,
        mastodon_context=mastodon_context if mastodon_context else None,
    )


async def _build_mastodon_context(
    keywords: List[str],
    *,
    instance: str = MASTODON_INSTANCE,
    max_tags: int = 5,
    statuses_per_tag: int = 5,
) -> Dict[str, Any]:
    def _keyword_candidates(term: str) -> List[str]:
        cleaned = ''.join(ch if ch.isalnum() else ' ' for ch in term).strip()
        if not cleaned:
            return []
        words = cleaned.lower().split()
        variants: List[str] = []
        if len(words) == 1:
            variants.append(words[0])
        else:
            variants.append(''.join(words))
            variants.append('-'.join(words))
            variants.append('_'.join(words))
        for word in words:
            if len(word) > 2:
                variants.append(word)
        seen_local: set[str] = set()
        ordered: List[str] = []
        for candidate in variants:
            if candidate and candidate not in seen_local:
                ordered.append(candidate)
                seen_local.add(candidate)
        return ordered

    stop_terms = {
        'this', 'that', 'what', 'like', 'just', 'them', 'they', 'have', 'with', 'your', 'from', 'into', 'about',
        'need', 'want', 'will', 'more', 'when', 'then', 'only', 'really', 'should', 'would', 'could', 'there'
    }
    keywords = [kw for kw in keywords if kw and kw.lower() not in stop_terms]

    try:
        trending = await fetch_trending_tags(instance=instance, limit=15)
    except MastodonAPIError as exc:
        logger.warning('Mastodon trending fetch failed: %s', exc)
        trending = []

    matched: List[Dict[str, Any]] = []
    seen_tags: set[str] = set()

    for keyword in keywords:
        for candidate in _keyword_candidates(keyword):
            if candidate.lower() in seen_tags:
                continue
            try:
                statuses = await fetch_tag_statuses(candidate, instance=instance, limit=statuses_per_tag * 2)
            except MastodonAPIError as exc:
                logger.debug('Mastodon tag fetch error for %s: %s', candidate, exc)
                continue
            if not statuses:
                continue
            summaries = [summarise_status(status) for status in statuses[:statuses_per_tag]]
            matched.append(
                {
                    'tag': f'#{candidate}',
                    'source': 'keyword',
                    'keyword': keyword,
                    'sample_statuses': summaries,
                }
            )
            seen_tags.add(candidate.lower())
            break
        if len(matched) >= max_tags:
            break

    for tag in trending:
        if len(matched) >= max_tags:
            break
        name = (tag.get('name') or '').lstrip('#')
        if not name or name.lower() in seen_tags:
            continue
        try:
            statuses = await fetch_tag_statuses(name, instance=instance, limit=statuses_per_tag * 2)
        except MastodonAPIError as exc:
            logger.debug('Mastodon trending tag fetch error for %s: %s', name, exc)
            continue
        if not statuses:
            continue
        summaries = [summarise_status(status) for status in statuses[:statuses_per_tag]]
        matched.append(
            {
                'tag': f'#{name}',
                'source': 'trending',
                'keyword': None,
                'sample_statuses': summaries,
            }
        )
        seen_tags.add(name.lower())

    mastodon_summary = {
        'instance': instance,
        'matched_tags': matched,
        'trending_tags': [
            {
                'name': tag.get('name'),
                'url': tag.get('url'),
                'history': tag.get('history'),
            }
            for tag in trending[:10]
            if tag.get('name')
        ],
    }
    return mastodon_summary

def _merge_posts(snapshot: Dict[str, List[RedditPost]]) -> List[RedditPost]:
    deduped: Dict[str, RedditPost] = {}
    for listing_posts in snapshot.values():
        for post in listing_posts:
            deduped[post.id] = post
    return list(deduped.values())


def _build_post_digest(posts: List[RedditPost], top_n: int = 5) -> Dict[str, List[Dict[str, Any]]]:
    def serialize(post: RedditPost) -> Dict[str, Any]:
        return {
            "id": post.id,
            "title": post.title,
            "selftext": post.selftext[:400],
            "score": post.score,
            "num_comments": post.num_comments,
            "flair": post.flair,
            "url": post.url,
        }

    by_score = [serialize(post) for post in sorted(posts, key=lambda item: item.score, reverse=True)[:top_n]]
    by_comments = [
        serialize(post) for post in sorted(posts, key=lambda item: item.num_comments, reverse=True)[:top_n]
    ]
    return {"by_score": by_score, "by_comments": by_comments}










