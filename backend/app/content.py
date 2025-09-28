"""Content variant generation utilities."""
from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, Iterable, List, Optional

try:
    from openai import OpenAI, BadRequestError
except ImportError:  # pragma: no cover
    OpenAI = None  # type: ignore


DEFAULT_MODEL = "gpt-5"
logger = logging.getLogger(__name__)


def _temperature_kwargs(model: str, target: float | None) -> Dict[str, float]:
    """Return temperature kwargs while respecting model limitations."""
    if target is None:
        return {}
    if model.lower().startswith("gpt-5"):
        return {}
    return {"temperature": target}


class ContentVariantGenerator:
    def __init__(self, *, api_key: Optional[str] = None, model: str = DEFAULT_MODEL) -> None:
        self.model = os.getenv("OPENAI_MODEL", model)
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self._client = None
        if self.api_key and OpenAI is not None:
            self._client = OpenAI(api_key=self.api_key)
        logger.info(
            'ContentVariantGenerator initialised with model=%s client=%s',
            self.model,
            'openai' if self._client else 'disabled',
        )

    def generate(
        self,
        base_prompt: str,
        *,
        subreddit: str,
        tones: Iterable[str],
        community_signals: Dict[str, List[str]],
        variant_count: int = 3,
    ) -> List[Dict[str, str]]:
        tone_list = list(tones)
        if not self._client:
            raise RuntimeError('OpenAI client is not initialised; set OPENAI_API_KEY')
        logger.info(
            'Generating %s variants for r/%s (tones=%s keywords=%s flairs=%s) using OpenAI',
            variant_count,
            subreddit,
            tone_list,
            community_signals.get('keywords', [])[:5],
            community_signals.get('flairs', [])[:5],
        )
        variants = self._llm_generate(
            base_prompt,
            subreddit=subreddit,
            tones=tone_list,
            community_signals=community_signals,
            variant_count=variant_count,
        )
        if not variants:
            raise ValueError('OpenAI did not return any content variants')
        return variants

    def generate_campaign_plan(
        self,
        base_prompt: str,
        *,
        subreddit: str,
        tones: Iterable[str],
        community_signals: Dict[str, List[str]],
        insights: Dict[str, Any],
        variant_count: int = 3,
    ) -> Dict[str, Any]:
        tone_list = list(tones)
        if not self._client:
            raise RuntimeError('OpenAI client is not initialised; set OPENAI_API_KEY')
        logger.info(
            'Generating campaign plan for r/%s with %s variants using OpenAI',
            subreddit,
            variant_count,
        )
        plan = self._llm_campaign_plan(
            base_prompt,
            subreddit=subreddit,
            tones=tone_list,
            community_signals=community_signals,
            insights=insights,
            variant_count=variant_count,
        )
        if not plan:
            raise ValueError('OpenAI did not return the required campaign plan fields')
        return plan

    def _llm_generate(
        self,
        base_prompt: str,
        *,
        subreddit: str,
        tones: List[str],
        community_signals: Dict[str, List[str]],
        variant_count: int,
    ) -> List[Dict[str, str]]:
        assert self._client is not None
        tone_text = ", ".join(tones)
        keywords = ", ".join(community_signals.get("keywords", [])[:12])
        flairs = ", ".join(community_signals.get("flairs", [])[:6])
        mastodon_tags = ", ".join(community_signals.get("mastodon_tags", [])[:5])
        mastodon_instance = community_signals.get("mastodon_instance")
        request = self._client.responses.create(
            model=self.model,
            input=[
                {
                    "role": "system",
                    "content": [
                        {
                            "type": "input_text",
                            "text": (
                                "You are a Reddit-native marketing strategist crafting authentic "
                                "content that avoids corporate jargon and respects community norms."
                            ),
                        }
                    ],
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_text",
                            "text": (
                                f"Subreddit: r/{subreddit}\n"
                                f"Community keywords: {keywords or 'n/a'}\n"
                                f"Common flairs: {flairs or 'n/a'}\n"
                                f"Related Mastodon tags: {mastodon_tags or 'n/a'} (instance: {mastodon_instance or 'mastodon.social'})\n"
                                f"Desired tones: {tone_text}\n"
                                f"Create {variant_count} distinct post variants from this base idea: {base_prompt}.\n"
                                "Each variant should include a Reddit-friendly title, 150-220 word body,"
                                " embed community vocabulary naturally, and close with an organic discussion prompt."
                            ),
                        }
                    ],
                },
            ],
            **_temperature_kwargs(self.model, 0.6),
        )
        output_text = request.output_text or ""
        variants = _parse_variants_from_text(output_text, expected_count=variant_count)
        logger.info("OpenAI response produced %s variants", len(variants))
        return variants

    def _llm_campaign_plan(
        self,
        base_prompt: str,
        *,
        subreddit: str,
        tones: List[str],
        community_signals: Dict[str, List[str]],
        insights: Dict[str, Any],
        variant_count: int,
    ) -> Optional[Dict[str, Any]]:
        assert self._client is not None
        context_payload = {
            "idea": base_prompt,
            "subreddit": subreddit,
            "tones": tones,
            "community_signals": community_signals,
            "insights": insights,
            "variant_count": variant_count,
        }
        prompt_context = json.dumps(context_payload, ensure_ascii=False, indent=2)
        instructions = (
            "You are an experienced digital strategist. Use the provided Reddit and Mastodon intelligence "
            "to craft a campaign plan that feels native to Reddit. Respond with valid JSON following this schema:\n"
            "{\n"
            "  \"campaign_overview\": string,\n"
            "  \"audience_signals\": string,\n"
            "  \"timing_strategy\": string,\n"
            "  \"content_variants\": [ { \"title\": string, \"body\": string, \"cta\": string } ],\n"
            "  \"next_steps\": [ string ]\n"
            "}. Do not include any explanatory text outside the JSON."
        )
        try:
            response = self._client.responses.create(
                model=self.model,
                input=[
                    {
                        "role": "system",
                        "content": [{"type": "input_text", "text": instructions}],
                    },
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "input_text",
                                "text": "Analyse the following JSON context and return the plan strictly as JSON."
                                + "\n\n"
                                + prompt_context,
                            }
                        ],
                    },
                ],
                **_temperature_kwargs(self.model, 0.4),
            )
        except BadRequestError as exc:
            logger.warning("OpenAI campaign plan request rejected: %s", exc)
            raise ValueError(f'OpenAI rejected campaign plan request: {exc}') from exc
        raw_json = (response.output_text or "").strip()
        if not raw_json:
            logger.warning("Empty response text from campaign plan generation")
            raise ValueError('OpenAI returned no campaign plan content')
        try:
            parsed = _extract_json_blob(raw_json)
        except (json.JSONDecodeError, ValueError) as exc:  # pragma: no cover - defensive
            logger.warning("Failed to parse campaign plan JSON: %s", exc)
            raise ValueError('OpenAI campaign plan was not valid JSON')
        required_fields = [
            "campaign_overview",
            "audience_signals",
            "timing_strategy",
            "content_variants",
            "next_steps",
        ]
        missing = [field for field in required_fields if field not in parsed]
        if missing:
            logger.warning("Campaign plan missing fields: %s", missing)
            raise ValueError('OpenAI campaign plan missing required fields: ' + ', '.join(missing))
        variants: List[Dict[str, str]] = []
        for item in parsed.get("content_variants", []):
            title = item.get("title")
            body = item.get("body")
            if not title or not body:
                continue
            variants.append(
                {
                    "title": title,
                    "body": body,
                    "cta": item.get("cta") or "What do you think? Share your take in the comments.",
                }
            )
        parsed["content_variants"] = variants[:variant_count]
        return parsed

    def _rule_based_generate(
        self,
        base_prompt: str,
        *,
        subreddit: str,
        tones: List[str],
        community_signals: Dict[str, List[str]],
        variant_count: int,
    ) -> List[Dict[str, str]]:
        keywords = community_signals.get("keywords", [])
        flairs = community_signals.get("flairs", [])
        variants: List[Dict[str, str]] = []
        for idx in range(variant_count):
            tone = tones[idx % len(tones)] if tones else "insightful"
            keyword_slice = ", ".join(keywords[idx : idx + 3]) if keywords else base_prompt
            flair_hint = flairs[idx % len(flairs)] if flairs else "Discussion"
            title = f"[{flair_hint}] {base_prompt.split(':')[0][:80]}"
            cta_keyword = keywords[idx] if idx < len(keywords) else None
            cta = (
                f"Drop your best {cta_keyword} tips below--what works and what flops?"
                if cta_keyword
                else "Got a take on this? Chime in with your experience."
            )
            body = (
                f"Tone: {tone}\n\n"
                f"Key community hooks: {keyword_slice or 'community-focused'}\n\n"
                f"Contextualize the idea for r/{subreddit} by anchoring it in current conversations,"
                f" invite feedback, and highlight personal takeaways instead of promotional claims."
            )
            variants.append({"title": title.strip(), "body": body, "cta": cta})
        logger.info("Rule-based generator produced %s variants", len(variants))
        return variants

    def _rule_based_campaign_plan(
        self,
        base_prompt: str,
        *,
        subreddit: str,
        tones: List[str],
        community_signals: Dict[str, List[str]],
        insights: Dict[str, Any],
        variant_count: int,
    ) -> Dict[str, Any]:
        about = insights.get("about", {})
        subscribers = about.get("subscribers")
        peak_hours = insights.get("peak_hours", [])
        engagement = insights.get("engagement", {})
        top_keywords = community_signals.get("keywords", [])[:5]
        top_flairs = community_signals.get("flairs", [])[:3]
        weekday_counts = insights.get("activity", {}).get("weekday_counts", [])
        variants = self._rule_based_generate(
            base_prompt,
            subreddit=subreddit,
            tones=tones,
            community_signals=community_signals,
            variant_count=variant_count,
        )
        overview_lines: List[str] = []
        if isinstance(subscribers, int):
            overview_lines.append(f"Subreddit r/{subreddit} has {subscribers:,} subscribers.")
        else:
            overview_lines.append(f"Subreddit r/{subreddit} insights and positioning.")
        if top_flairs:
            overview_lines.append("Top community flairs: " + ", ".join(top_flairs))
        else:
            overview_lines.append("Community leans on open discussion without strict flair usage.")
        overview_lines.append(
            "Average post score: {avg_score}, comments: {avg_comments}.".format(
                avg_score=engagement.get("avg_score", 0),
                avg_comments=engagement.get("avg_comments", 0),
            )
        )
        audience_lines = [
            "Key recurring keywords: " + ", ".join(top_keywords) if top_keywords else "No dominant keywords surfaced; lean into lived experiences.",
            "High-performing posts lean on discussion-oriented flairs." if top_flairs else "Posts rely on storytelling instead of flair signals.",
            "Community expects transparent, story-led posts and peer validation before believing claims.",
        ]
        timing_lines: List[str] = []
        if peak_hours:
            timing_lines.append("Peak UTC hours: " + ", ".join(str(hour) for hour in peak_hours) + ".")
        else:
            timing_lines.append("Peak hours were evenly distributed; A/B test launch times.")
        if weekday_counts:
            weekday_labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
            top_day_indices = sorted(
                range(len(weekday_counts)),
                key=lambda idx: weekday_counts[idx],
                reverse=True,
            )[:2]
            day_names = [
                weekday_labels[idx] if idx < len(weekday_labels) else str(idx)
                for idx in top_day_indices
            ]
            timing_lines.append("Best weekdays: " + ", ".join(day_names))
        else:
            timing_lines.append("Weekday cadence is even; pair AMA or live thread during key drops.")
        next_steps = [
            "Draft Variant 1 and share with trusted community members for gut-check feedback.",
            "Assemble supporting creative (screens, behind-the-scenes photos, data snippets).",
            "Schedule moderation coverage during peak windows to respond quickly.",
            "Capture community responses and feed learnings into the next iteration.",
        ]
        return {
            "campaign_overview": "\n".join(overview_lines),
            "audience_signals": "\n".join(audience_lines),
            "timing_strategy": "\n".join(timing_lines),
            "content_variants": variants,
            "next_steps": next_steps,
        }


def _extract_json_blob(text: str) -> Dict[str, Any]:
    text = text.strip()
    if not text:
        raise ValueError('OpenAI returned empty response')
    if text.startswith('{') and text.endswith('}'):
        return json.loads(text)
    start = text.find('{')
    end = text.rfind('}')
    if start == -1 or end == -1 or end <= start:
        raise ValueError('No JSON object detected in OpenAI response')
    snippet = text[start : end + 1]
    return json.loads(snippet)


def _parse_variants_from_text(text: str, expected_count: int) -> List[Dict[str, str]]:
    variants: List[Dict[str, str]] = []
    blocks = [block.strip() for block in text.split("\n\n") if block.strip()]
    current: Dict[str, str] = {}
    for block in blocks:
        lower = block.lower()
        if lower.startswith("title"):
            if current.get("title") and current.get("body"):
                variants.append(current)
                current = {}
            current["title"] = block.split(":", 1)[-1].strip()
        elif lower.startswith("body"):
            current["body"] = block.split(":", 1)[-1].strip()
        elif lower.startswith("cta"):
            current["cta"] = block.split(":", 1)[-1].strip()
        elif lower.startswith("variant"):
            if current.get("title") and current.get("body"):
                variants.append(current)
                current = {}
        else:
            if "body" in current:
                current["body"] += "\n" + block
    if current.get("title") and current.get("body"):
        variants.append(current)
    for item in variants:
        item.setdefault("cta", "Curious to hear your take--drop a reply below.")
    return variants[:expected_count]


def _format_weekday_activity(weekday_counts: List[int]) -> str:
    if not weekday_counts:
        return "Even distribution across week"
    weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    indexed_counts = sorted(
        [(idx, count) for idx, count in enumerate(weekday_counts)],
        key=lambda pair: pair[1],
        reverse=True,
    )
    top_days = [weekdays[idx] for idx, count in indexed_counts[:3] if idx < len(weekdays) and count]
    return ", ".join(top_days) if top_days else "Even distribution"
