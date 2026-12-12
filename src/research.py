"""Free multi-source topic research and deduplication."""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

import requests

USER_AGENT = "AutoInstaReelsBot/1.0 (+https://github.com/automated-reels)"
TIMEOUT_SECONDS = 12

FALLBACK_TOPICS = [
    {
        "title": "Why modern chips hit an invisible thermal wall at two nanometers",
        "summary": (
            "As transistors shrink toward two nanometers, quantum tunneling and heat density "
            "limit clock speeds, pushing engineers toward backside power delivery and 3D chip stacking."
        ),
        "url": "builtin://semiconductor-thermal-wall",
        "source": "Curated Tech Brief",
        "score": 100,
    },
    {
        "title": "How satellites navigate without GPS using pulsar X-ray clocks",
        "summary": (
            "Millisecond pulsars spin with atomic-clock precision, emitting X-ray pulses that "
            "deep-space probes can triangulate to determine position anywhere in the solar system."
        ),
        "url": "builtin://pulsar-navigation",
        "source": "Curated Space Brief",
        "score": 95,
    },
    {
        "title": "Why glass fiber carries terabits per second with almost zero loss",
        "summary": (
            "Ultra-pure silica optical fibers bounce laser pulses via total internal reflection "
            "and multiplex dozens of wavelengths down a strand thinner than a human hair."
        ),
        "url": "builtin://fiber-optic-physics",
        "source": "Curated Engineering Brief",
        "score": 90,
    },
]


@dataclass
class TopicCandidate:
    """A researched story or fact candidate for Reel generation."""

    title: str
    summary: str
    url: str
    source: str
    score: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def normalize_text(text: str) -> str:
    """Normalize titles/strings for duplicate comparison."""
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _strip_html(raw: str) -> str:
    cleaned = re.sub(r"<[^>]+>", " ", raw or "")
    return re.sub(r"\s+", " ", html.unescape(cleaned)).strip()


def _fetch_rss_feed(feed_url: str, limit: int = 5) -> list[TopicCandidate]:
    candidates: list[TopicCandidate] = []
    resp = requests.get(feed_url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS)
    resp.raise_for_status()
    root = ET.fromstring(resp.content)

    # Support RSS 2.0 (<item>) and Atom (<entry>)
    items = root.findall(".//item")
    if items:
        for idx, item in enumerate(items[:limit]):
            title = _strip_html(item.findtext("title") or "")
            link = (item.findtext("link") or "").strip()
            desc = _strip_html(item.findtext("description") or "")
            if title and link:
                candidates.append(
                    TopicCandidate(
                        title=title,
                        summary=desc[:500] or title,
                        url=link,
                        source=feed_url.split("/")[2],
                        score=max(10, 60 - idx * 5),
                    )
                )
        return candidates

    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entries = root.findall(".//atom:entry", ns) or root.findall(".//entry")
    for idx, entry in enumerate(entries[:limit]):
        title = _strip_html(
            entry.findtext("atom:title", namespaces=ns) or entry.findtext("title") or ""
        )
        link_el = entry.find("atom:link", ns) or entry.find("link")
        link = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
        summary = _strip_html(
            entry.findtext("atom:summary", namespaces=ns)
            or entry.findtext("atom:content", namespaces=ns)
            or entry.findtext("summary")
            or ""
        )
        if title and link:
            candidates.append(
                TopicCandidate(
                    title=title,
                    summary=summary[:500] or title,
                    url=link,
                    source=feed_url.split("/")[2],
                    score=max(10, 60 - idx * 5),
                )
            )
    return candidates


def _fetch_hacker_news(limit: int = 8) -> list[TopicCandidate]:
    resp = requests.get(
        "https://hacker-news.firebaseio.com/v0/topstories.json",
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    story_ids = resp.json()[:25]
    candidates: list[TopicCandidate] = []
    for sid in story_ids:
        if len(candidates) >= limit:
            break
        item = requests.get(
            f"https://hacker-news.firebaseio.com/v0/item/{sid}.json",
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        ).json()
        if not item or item.get("type") != "story":
            continue
        title = (item.get("title") or "").strip()
        url = (item.get("url") or f"https://news.ycombinator.com/item?id={sid}").strip()
        score = int(item.get("score") or 0)
        if not title or score < 60:
            continue
        candidates.append(
            TopicCandidate(
                title=title,
                summary=f"Trending tech discussion on Hacker News with {score} points: {title}",
                url=url,
                source="Hacker News",
                score=min(100, 40 + score // 10),
            )
        )
    return candidates


def _fetch_wikipedia_on_this_day(limit: int = 4) -> list[TopicCandidate]:
    now = datetime.now(timezone.utc)
    url = f"https://en.wikipedia.org/api/rest_v1/feed/onthisday/selected/{now.month:02d}/{now.day:02d}"
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS)
    resp.raise_for_status()
    data = resp.json()
    candidates: list[TopicCandidate] = []
    for event in data.get("selected", [])[:limit]:
        text = (event.get("text") or "").strip()
        year = event.get("year")
        pages = event.get("pages") or []
        page_url = (
            pages[0].get("content_urls", {}).get("desktop", {}).get("page", "")
            if pages
            else ""
        )
        extract = (pages[0].get("extract", "") if pages else "")[:400]
        if text:
            candidates.append(
                TopicCandidate(
                    title=f"On this day in {year}: {text}" if year else text,
                    summary=extract or text,
                    url=page_url or url,
                    source="Wikipedia On This Day",
                    score=50,
                )
            )
    return candidates


def research_topics(
    config: dict[str, Any],
    history: dict[str, Any],
    custom_topic: str = "",
    mock: bool = False,
) -> list[TopicCandidate]:
    """Gather fresh, non-duplicate topic candidates from free public sources."""
    if custom_topic:
        return [
            TopicCandidate(
                title=custom_topic,
                summary=f"User-requested topic: {custom_topic}",
                url=f"custom://{normalize_text(custom_topic).replace(' ', '-')}",
                source="Custom Topic",
                score=100,
            )
        ]

    used_urls = set(history.get("used_urls", []))
    used_titles = {normalize_text(t) for t in history.get("used_titles", [])}

    pool: list[TopicCandidate] = []
    if not mock:
        r_cfg = config.get("research", {})
        for feed in r_cfg.get("rss_feeds", []):
            try:
                pool.extend(_fetch_rss_feed(feed))
            except Exception as exc:
                print(f"[research] RSS fetch skipped ({feed}): {exc}")

        if r_cfg.get("use_hacker_news", True):
            try:
                pool.extend(_fetch_hacker_news())
            except Exception as exc:
                print(f"[research] Hacker News skipped: {exc}")

        if r_cfg.get("use_wikipedia_on_this_day", True):
            try:
                pool.extend(_fetch_wikipedia_on_this_day())
            except Exception as exc:
                print(f"[research] Wikipedia skipped: {exc}")

    # Filter already-covered topics
    fresh = [
        c
        for c in pool
        if c.url not in used_urls and normalize_text(c.title) not in used_titles
    ]

    if not fresh:
        for item in FALLBACK_TOPICS:
            if item["url"] not in used_urls and normalize_text(item["title"]) not in used_titles:
                fresh.append(TopicCandidate(**item))
        if not fresh:
            fresh.append(TopicCandidate(**FALLBACK_TOPICS[0]))

    fresh.sort(key=lambda c: c.score, reverse=True)
    max_candidates = int(config.get("research", {}).get("max_candidates", 8))
    return fresh[:max_candidates]
