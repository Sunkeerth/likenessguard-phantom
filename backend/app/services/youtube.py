"""
YouTube integration via the official YouTube Data API v3 (needs YOUTUBE_API_KEY).

Legal scope: we read public metadata and thumbnails. Full-video analysis of
YouTube content needs a partnership with YouTube — until then, owners can
upload a screen recording, or use the thumbnail scan as a first filter.
"""
from __future__ import annotations

import re

import httpx

from ..config import settings

_API = "https://www.googleapis.com/youtube/v3"
_ID_RE = re.compile(r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})")


class YouTubeError(RuntimeError):
    """Raised when the API key is missing or the API call fails."""


def extract_video_id(url: str) -> str:
    """Pull the 11-char video id out of any common YouTube URL form."""
    m = _ID_RE.search(url)
    if not m:
        raise YouTubeError("Not a recognisable YouTube video URL")
    return m.group(1)


def get_video(video_id: str) -> dict:
    """Fetch title, channel and best thumbnail URL for one video."""
    if not settings.youtube_api_key:
        raise YouTubeError("YOUTUBE_API_KEY is not configured")
    r = httpx.get(f"{_API}/videos", params={"part": "snippet", "id": video_id, "key": settings.youtube_api_key},
                  timeout=15.0)
    r.raise_for_status()
    items = r.json().get("items", [])
    if not items:
        raise YouTubeError("Video not found or private")
    sn = items[0]["snippet"]
    thumbs = sn.get("thumbnails", {})
    best = next((thumbs[k]["url"] for k in ("maxres", "standard", "high", "medium", "default") if k in thumbs), None)
    return {
        "id": video_id,
        "title": sn.get("title"),
        "channel_title": sn.get("channelTitle"),
        "channel_id": sn.get("channelId"),
        "thumbnail_url": best,
        "url": f"https://www.youtube.com/watch?v={video_id}",
    }


def search_videos(query: str, max_results: int = 25) -> list[dict]:
    """Search public videos (e.g. by an enrolled person's name) for the monitoring worker.

    Costs 100 quota units per call — schedule carefully (default quota 10k/day).
    """
    if not settings.youtube_api_key:
        raise YouTubeError("YOUTUBE_API_KEY is not configured")
    r = httpx.get(f"{_API}/search", params={"part": "snippet", "q": query, "type": "video",
                                            "maxResults": max_results, "order": "date",
                                            "key": settings.youtube_api_key}, timeout=15.0)
    r.raise_for_status()
    return [{"id": i["id"]["videoId"], "title": i["snippet"]["title"]} for i in r.json().get("items", [])]
