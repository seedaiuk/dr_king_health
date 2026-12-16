#!/usr/bin/env python3
"""
profile_template.py — Shared OSINT profile template for Project Redress.

This template contains ALL shared logic for generating a standalone HTML
OSINT profile directly from Python (no Markdown intermediate).

To add a new profile:
  1. Copy an existing profile folder (e.g. profiles/herbal-zen/)
  2. Replace generate.py with a thin wrapper that imports from this template
     and provides a ProfileConfig for your company.
  3. Edit the ProfileConfig fields (company name, search query, hardcoded
     data, etc.) — nothing in this template needs changing.

Read-only: writes files to disk only. Never sends emails, never submits web
forms, never contacts any organisation. No scraping, no active enumeration,
no unauthorised access (Computer Misuse Act 1990 ss.1-3).
"""

from __future__ import annotations

import argparse
import html
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo


# ---------------------------------------------------------------------------
# Company-specific configuration
# ---------------------------------------------------------------------------

@dataclass
class ProfileConfig:
    """All company-specific data for an OSINT profile.

    Fill in the fields below for each new profile. Everything else in this
    template is shared and should not need editing.
    """

    # ---- Identity ----
    company_name: str = "Your Company"
    company_short: str = "Your Company"
    page_title: str = "OSINT Profile"
    h1_emoji: str = "📋"
    h1_text: str = "Profile"

    # ---- Places API ----
    search_query: str = ""
    live_api_enabled: bool = False
    also_known_as: list[str] = field(default_factory=list)

    # ---- Hardcoded fallback data (observed from public listings) ----
    gmaps_hardcoded: dict[str, Any] = field(default_factory=dict)
    socials_hardcoded: dict[str, dict[str, Any]] = field(default_factory=dict)
    companies_house: dict[str, Any] | None = None

    # ---- UI customisation ----
    session_storage_key: str = "profileRefreshed"
    footer_icon: str = "🌱"
    footer_brand: str = "seedAI"

    # ---- Output ----
    output_filename: str = "index.html"

    # ---- Related profiles (cross-links between profile repos) ----
    related_profiles: list[dict[str, str]] = field(default_factory=list)

    # ---- Company logo ----
    logo_file: str | None = None
    logo_rotate_deg: float = 3.0

    # ---- Site URL (canonical GitHub Pages address) ----
    site_url: str | None = None

    # ---- External CSS / JS (linked, not inline) ----
    css_url: str | None = None
    js_url: str | None = None


# ---------------------------------------------------------------------------
# Places API wiring (shared)
# ---------------------------------------------------------------------------

_PLACES_TEXTSEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
_PLACES_DETAILS_URL = "https://places.googleapis.com/v1/places/{place_id}"


def _fetch_places_textsearch(api_key: str, query: str) -> dict[str, Any]:
    """Call Places API (New) Text Search via POST."""
    url = _PLACES_TEXTSEARCH_URL
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": "places.id,places.displayName,places.formattedAddress",
    }
    body = json.dumps({"textQuery": query}).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body_text = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        body_text = exc.read().decode("utf-8", errors="replace")
        return {"_error": f"HTTP error {exc.code}: {body_text}"}
    except (urllib.error.URLError, OSError) as exc:
        return {"_error": f"network error reaching Google Places API: {exc}"}
    except Exception as exc:  # noqa: BLE001
        return {"_error": f"unexpected error calling Places API: {exc}"}

    try:
        return json.loads(body_text)
    except json.JSONDecodeError as exc:
        return {"_error": f"invalid JSON from Places API: {exc}"}


def _fetch_places_details(api_key: str, place_id: str) -> dict[str, Any]:
    """Call Places API (New) Place Details via GET."""
    url = _PLACES_DETAILS_URL.format(place_id=place_id)
    headers = {
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": "displayName,formattedAddress,internationalPhoneNumber,types,rating,currentOpeningHours,reviews",
    }
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body_text = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        body_text = exc.read().decode("utf-8", errors="replace")
        return {"_error": f"HTTP error {exc.code}: {body_text}"}
    except (urllib.error.URLError, OSError) as exc:
        return {"_error": f"network error reaching Google Places API: {exc}"}
    except Exception as exc:  # noqa: BLE001
        return {"_error": f"unexpected error calling Places API: {exc}"}

    try:
        return json.loads(body_text)
    except json.JSONDecodeError as exc:
        return {"_error": f"invalid JSON from Places API: {exc}"}


def _find_place_id(api_key: str, config: ProfileConfig) -> dict[str, Any]:
    """Use Places API (New) Text Search to find the company and return its place_id."""
    data = _fetch_places_textsearch(api_key, config.search_query)

    if "_error" in data:
        return data

    places = data.get("places", []) or []
    if not places:
        return {"_error": f"Places textsearch returned no results for {config.company_name}"}

    first = places[0]
    display_name = first.get("displayName", {})
    name = display_name.get("text") if isinstance(display_name, dict) else display_name
    return {"place_id": first.get("id"), "name": name}


def _map_place_result(result: dict[str, Any], config: ProfileConfig) -> dict[str, Any]:
    """Map a Google Places API (New) 'result' object onto the detail schema."""
    opening = result.get("currentOpeningHours") or {}
    place_id = result.get("name", "")
    if place_id.startswith("places/"):
        place_id = place_id[len("places/"):]
    display_name = result.get("displayName", {})
    name = display_name.get("text") if isinstance(display_name, dict) else display_name
    weekday_text = opening.get("weekdayDescriptions") or opening.get("weekdayText")
    reviews = result.get("reviews", []) or []
    review_summary = []
    for rv in reviews[:3]:
        text = rv.get("text", "")
        rating = rv.get("rating", 0)
        if text:
            review_summary.append(f"{rating}/5 — {text[:200]}")
    return {
        "name": name,
        "address": result.get("formattedAddress"),
        "postcode": None,
        "phone": result.get("internationalPhoneNumber"),
        "international_phone": result.get("internationalPhoneNumber"),
        "website": result.get("website"),
        "category": (
            ", ".join(result.get("types", [])) if result.get("types") else None
        ),
        "rating": result.get("rating"),
        "place_id": place_id,
        "google_maps_url": (
            f"https://www.google.com/maps/place/?q=place_id:{place_id}"
            if place_id
            else None
        ),
        "hours": weekday_text,
        "review_summary": review_summary,
        "live": True,
        "source": "live Places API",
        "collected_on": date.today().isoformat(),
        # Carry over company-specific hardcoded fields
        "also_known_as": config.also_known_as,
        "services_observed": config.gmaps_hardcoded.get("services_observed", []),
    }


def _load_dotenv() -> None:
    """Load GOOGLE_PLACES_API_KEY from a .env file in the project root."""
    if os.getenv("GOOGLE_PLACES_API_KEY"):
        return
    script_dir = Path(__file__).resolve().parent
    # Walk up to find the project root (where .env lives)
    project_root = script_dir.parent.parent  # profiles/_template -> redress
    env_file = project_root / ".env"
    if not env_file.exists():
        return
    try:
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key == "GOOGLE_PLACES_API_KEY" and value:
                os.environ["GOOGLE_PLACES_API_KEY"] = value
    except OSError:
        pass


def get_google_maps_details(api_key: str, config: ProfileConfig) -> dict[str, Any]:
    """Return Google Maps business details using config for company-specific data."""
    _load_dotenv()
    api_key = os.getenv("GOOGLE_PLACES_API_KEY", "")

    if config.live_api_enabled and api_key:
        found = _find_place_id(api_key, config)
        if "_error" in found:
            details = dict(config.gmaps_hardcoded)
            details["live"] = False
            details["source"] = (
                "hardcoded (live Places API failed: "
                f"{found['_error']}); observed from public listings"
            )
            details["live_error"] = found["_error"]
            return details

        place_id = found.get("place_id")
        if not place_id:
            details = dict(config.gmaps_hardcoded)
            details["live"] = False
            details["source"] = (
                f"hardcoded (live Places API found no place_id); "
                "observed from public listings"
            )
            details["live_error"] = "no place_id returned by text search"
            return details

        result = _fetch_places_details(api_key, place_id)
        if "_error" in result:
            details = dict(config.gmaps_hardcoded)
            details["live"] = False
            details["source"] = (
                "hardcoded (live Places details failed: "
                f"{result['_error']}); observed from public listings"
            )
            details["live_error"] = result["_error"]
            return details

        mapped = _map_place_result(result, config)
        return mapped

    details = dict(config.gmaps_hardcoded)
    details["live"] = False
    if config.live_api_enabled and not api_key:
        details["note"] = (
            "live_api_enabled=True but GOOGLE_PLACES_API_KEY not set. "
            "Returned hardcoded observed details. Enable the Places API in "
            "Google Cloud, set GOOGLE_PLACES_API_KEY, and flip live_api_enabled "
            "to use live data."
        )
    else:
        details["note"] = (
            "Returned hardcoded observed details. Set live_api_enabled=True and "
            "provide GOOGLE_PLACES_API_KEY to call the live Places API."
        )
    return details


def get_socials(config: ProfileConfig) -> dict[str, dict[str, Any]]:
    """Return hardcoded socials & directory listings using config data."""
    socials = dict(config.socials_hardcoded)
    socials["_meta"] = {
        "collected_on": date.today().isoformat(),
        "method": "passive observation of public pages",
        "note": "No scraping, no login, no active enumeration. Some platforms return "
        "little or no content without authentication.",
    }
    return socials


# ---------------------------------------------------------------------------
# HTML rendering (shared)
# ---------------------------------------------------------------------------

HTML_CSS = """
body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto,
                 "Helvetica Neue", Arial, sans-serif;
    line-height: 1.6;
    color: #222;
    max-width: 900px;
    margin: 40px auto;
    padding: 0 20px;
    background: #fff;
}
h1, h2, h3, h4, h5, h6 {
    font-weight: 600;
    color: #1a3c5a;
    margin-top: 1.5em;
}
h1 {
    border-bottom: 2px solid #1a3c5a;
    padding-bottom: 0.5em;
    display: flex;
    align-items: center;
    gap: 0.75em;
}
h1 img {
    width: 32px;
    height: 32px;
    border: none;
    margin: 0;
}

/* Top-right datetime panel (London timezone) */
.top-panel {
    display: flex;
    justify-content: flex-end;
    margin-bottom: 1em;
}
.timestamp-panel {
    background: #eef2f7;
    border: 1px solid #ccc;
    border-radius: 6px;
    padding: 0.5em 1em;
    font-size: 0.9em;
    color: #1a3c5a;
    font-weight: 600;
    white-space: nowrap;
}

/* Collapsible details (accordion) */
details {
    margin: 0;
    border: 1px solid #ccc;
    border-radius: 6px;
    overflow: hidden;
}
summary {
    display: flex;
    align-items: center;
    gap: 0.5em;
    padding: 0.6em 1em;
    background: #eef2f7;
    font-weight: 600;
    color: #1a3c5a;
    font-size: 1.15em;
    cursor: pointer;
    outline: none;
    list-style: none;
    margin: 0;
}
summary::-webkit-details-marker {
    display: none;
}
summary::before {
    content: "▶ ";
    font-size: 0.7em;
}
details[open] summary::before {
    content: "▼ ";
    font-size: 0.7em;
}
details[open] {
    background: #fafbfc;
}
details summary:hover {
    background: #e4e9f0;
}
details > * {
    padding: 0 1em 1em 1em;
}
details > p, details > table, details > ul {
    margin-top: 0;
}
details ul {
    margin-left: 0;
    padding-left: 2em;
}
a {
    color: #0066cc;
    text-decoration: none;
}
a:hover {
    text-decoration: underline;
}
a[target="_blank"]::after {
    content: "";
    display: inline-block;
    width: 0.75em;
    height: 0.75em;
    margin-left: 0.15em;
    position: relative;
    top: 0.05em;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 12'%3E%3Cpath d='M6 1h4v4h1V0H0v1h4z' fill='%23666'/%3E%3C/svg%3E");
    background-size: contain;
    background-repeat: no-repeat;
    opacity: 0.7;
}
.table-wrap {
    overflow-x: auto;
    margin: 1em 0;
}
.table-wrap table {
    border-collapse: collapse;
    width: 100%;
    font-size: 0.95em;
    table-layout: fixed;
    margin: 0;
}
th, td {
    border: 1px solid #ccc;
    padding: 0.6em 0.8em;
    text-align: left;
    word-wrap: break-word;
    overflow-wrap: break-word;
    hyphens: auto;
}
th {
    background: #f4f4f4;
    font-weight: 600;
}
img {
    max-width: 100%;
    height: auto;
    display: block;
    margin: 1em auto;
    border: 1px solid #ddd;
    border-radius: 4px;
}
.company-logo {
    width: 48px;
    height: 48px;
    display: inline-block;
    vertical-align: middle;
    margin-right: 8px;
}
.company-logo img {
    width: 100%;
    height: 100%;
    object-fit: contain;
    border: none;
    margin: 0;
    display: block;
}
.old-badge {
    display: inline-block;
    background: #b91c1c;
    color: #fff;
    font-size: 0.68em;
    font-weight: 700;
    padding: 1px 6px;
    border-radius: 4px;
    margin-left: 8px;
    vertical-align: middle;
    text-transform: uppercase;
    letter-spacing: 0.4px;
}
.old-note {
    font-size: 0.85em;
    color: #b91c1c;
    font-style: italic;
    margin: 0.25em 0 0.75em 0;
}
.meta, .bottom-line {
    background: #f9f9f9;
    border-left: 4px solid #1a3c5a;
    padding: 1em;
    margin: 1.5em 0;
    font-size: 0.9em;
}
.note {
    font-size: 0.85em;
    color: #666;
    font-style: italic;
}
footer.seedai-footer {
    margin-top: 3em;
    padding: 1.5em 1em;
    border-top: 1px solid #ccc;
    background: #f4f6f8;
    text-align: center;
}
.seedai-brand {
    display: flex;
    align-items: center;
    gap: 0.5em;
    margin-bottom: 0.75em;
    justify-content: center;
}
.seedai-icon {
    font-size: 1.5em;
}
.seedai-name {
    font-weight: 700;
    letter-spacing: 2px;
    font-size: 1.1em;
    color: #1a3c5a;
    text-transform: uppercase;
}
.seedai-notice {
    font-size: 0.85em;
    color: #555;
    line-height: 1.5;
}

/* Star rating (inline SVG, supports fractional) */
.stars {
    display: inline-flex;
    gap: 3px;
    align-items: center;
}
.social-logo {
    height: 1em;
    width: auto;
    vertical-align: middle;
    border: none;
    margin: 0 0.1em;
    display: inline;
    box-shadow: none;
}
"""


def _single_star(fill: float) -> str:
    """Return one SVG star. `fill` is 0.0 (empty) to 1.0 (full)."""
    star_path = (
        "M12 1 L15 7 L21 7 L17 11 L19 17 L14 13 L12 20 "
        "L10 13 L5 17 L7 11 L3 7 L9 7 Z"
    )
    clip_x = 3 + fill * 18
    return (
        f'<svg width="16" height="16" viewBox="0 0 24 24" '
        f'aria-hidden="true" focusable="false">'
        f'<defs><clipPath id="starclip"><rect x="0" y="0" '
        f'width="{clip_x:.2f}" height="24"/></clipPath></defs>'
        f'<path d="{star_path}" fill="none" stroke="#9ca3af" stroke-width="1.2"/>'
        f'<path d="{star_path}" fill="#fbbf24" clip-path="url(#starclip)"/>'
        f'</svg>'
    )


def stars_svg_html(rating: float | None) -> str:
    """Return inline HTML for a 5-star rating with fractional fill."""
    if rating is None:
        return "<em>Not retrieved</em>"
    full = int(rating)
    frac = rating - full
    parts = []
    for i in range(5):
        if i < full:
            parts.append(_single_star(1.0))
        elif i == full:
            parts.append(_single_star(max(0.0, min(1.0, frac))))
        else:
            parts.append(_single_star(0.0))
    return (
        f'<span class="stars" aria-label="Rating {rating} out of 5">'
        f"{''.join(parts)}</span>"
        f' <span style="font-size:0.9em;color:#666;">({rating} out of 5)</span>'
    )


def _esc(text: str | None | int | float) -> str:
    """Escape a string for safe HTML insertion."""
    return html.escape(str(text or ""), quote=False)


def _link(text: str, url: str | None) -> str:
    """Render a link, opening in a new tab unless it's an internal anchor."""
    if not url:
        return _esc(text)
    if url.startswith("#"):
        return f'<a href="{html.escape(url, quote=True)}">{_esc(text)}</a>'
    return (
        f'<a href="{html.escape(url, quote=True)}" '
        f'target="_blank" rel="noopener noreferrer">{_esc(text)}</a>'
    )


def _favicon_links(favicon_href: str) -> str:
    """Return a single favicon link tag (deduplicated)."""
    return f'<link rel="icon" href="{favicon_href}">'


def render_html(
    gmaps: dict[str, Any],
    socials: dict[str, Any],
    config: ProfileConfig,
) -> str:
    """Render a complete standalone HTML page from gmaps + socials data.

    No Markdown intermediate — direct Python → HTML output.
    All company-specific text comes from config.
    """
    now_london = datetime.now(ZoneInfo("Europe/London"))
    timestamp = now_london.strftime("%d %b %Y %H:%M GMT")

    lines: list[str] = []
    lines.append("<!DOCTYPE html>")
    lines.append('<html lang="en">')
    lines.append("<head>")
    lines.append('<meta charset="utf-8">')
    lines.append('<meta name="viewport" content="width=device-width, initial-scale=1">')
    lines.append('<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">')
    lines.append('<meta http-equiv="Pragma" content="no-cache">')
    lines.append('<meta http-equiv="Expires" content="0">')
    # ---- Favicon: use company logo if available, else emoji SVG ----
    if config.logo_file:
        favicon_href = f"{config.logo_file}?v=2"
    else:
        favicon_uri = _emoji_to_favicon(config.h1_emoji, size=128)
        favicon_href = favicon_uri
    lines.append(_favicon_links(favicon_href))

    lines.append(f"<title>{_esc(config.page_title)}</title>")
    if config.css_url:
        lines.append(f'<link rel="stylesheet" href="{config.css_url}">')
    else:
        lines.append("<style>")
        lines.append(HTML_CSS)
        lines.append("</style>")
    lines.append("</head>")
    lines.append("<body>")

    # ---- Dash-style top nav bar =====
    lines.append('<nav class="top-nav" id="top-nav">')
    lines.append('    <div class="nav-brand">')
    lines.append(f'        <div class="logo-wrap" onclick="window.location.reload()" style="cursor:pointer;">')
    lines.append(f'            <img class="logo-img" src="{favicon_href}" alt="logo">')
    lines.append('        </div>')
    lines.append('        <div class="nav-title">')
    lines.append(f'            <div class="nav-title-main"><span style="color:var(--accent);">{config.company_short}</span> <span style="color:var(--text);">{_esc(config.h1_text)}</span></div>')
    lines.append(f'            <div class="nav-title-sub">{timestamp} GMT</div>')
    lines.append('        </div>')
    lines.append('    </div>')
    lines.append('    <div class="nav-right">')
    lines.append('        <div class="nav-theme svg-btn" title="Toggle dark/light theme" id="nav-theme">')
    lines.append('            <svg class="svg-icon theme-moon" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79" fill="#ffffff" stroke="none"/></svg>')
    lines.append('            <svg class="svg-icon theme-sun" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" style="display:none"><circle cx="12" cy="12" r="4" fill="currentColor"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/></svg>')
    lines.append('        </div>')
    lines.append('        <div class="nav-refresh svg-btn" onclick="window.location.reload()" title="Refresh page">')
    lines.append('            <svg class="svg-icon refresh-icon" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M15.75 18.5 A7.5 7.5 0 1 1 18.5 8.25"/><path d="M18.5 8.25 L13 4 L13 12.5 Z" fill="var(--accent)" stroke="none"/></svg>')
    lines.append('        </div>')
    lines.append('    </div>')
    lines.append('</nav>')

    # ---- Page content wrapper ----
    lines.append('<div class="page-content">')

    # ---- Header ----
    logo_html = ""
    if config.logo_file:
        logo_html = (
            f'<span class="company-logo" style="transform: rotate({config.logo_rotate_deg}deg);">'
            f'<img src="{_esc(config.logo_file)}" alt="{_esc(config.company_name)} logo" '
            f'aria-hidden="true"></span>'
        )
    lines.append(f'<h1>{logo_html}{config.h1_emoji} {_esc(config.h1_text)}</h1>')

    # ---- Current info at top (prominent header block) ----
    lines.append(f'<h2>📄 Source: {_esc(gmaps.get("source"))}</h2>')
    lines.append(f'<h2>🔌 Live API: {gmaps.get("live")}</h2>')
    if gmaps.get("live_error"):
        lines.append(f'<h2>⚠️ Live error: {_esc(gmaps.get("live_error"))}</h2>')
    if config.site_url:
        lines.append(f'<h2>🏠 Home: <a href="{_esc(config.site_url)}" target="_blank" '
                     f'rel="noopener noreferrer">{_esc(config.site_url)}</a></h2>')
    if config.related_profiles:
        related = " · ".join(
            f'<a href="{_esc(rel.get("url",""))}" target="_blank" '
            f'rel="noopener noreferrer">{_esc(rel.get("icon","📋"))} '
            f'{_esc(rel.get("name",""))}</a>'
            for rel in config.related_profiles
        )
        lines.append(f'<h2>🔗 Related: {related}</h2>')

    # ---- Current contact details (new data — most prominent) ----
    lines.append(f'<h2>📞 Current phone: {_esc(gmaps.get("phone", ""))}</h2>')
    if gmaps.get("website"):
        lines.append(f'<h2>🌐 Current website: {_link("website", gmaps.get("website"))}</h2>')

    lines.append("")
    lines.append('<p><em>All sections below are previous OSINT observations '
                 '(marked OLD) — retained for reference.</em></p>')
    lines.append("")

    # ---- Google Maps ----
    lines.append('<h2 id="google-maps-business-details">📍 Google Maps <span class="old-badge">OLD</span></h2>')
    lines.append('<p class="old-note">Previous observation — superseded by current phone/website at top of page.</p>')
    lines.append(f'<p><strong>Name:</strong> {_esc(gmaps.get("name"))}</p>')
    if gmaps.get("also_known_as"):
        lines.append(f'<p><strong>Also known as:</strong> {_esc(", ".join(gmaps.get("also_known_as", [])))}</p>')
    lines.append(f'<p><strong>Address:</strong> {_esc(gmaps.get("address"))}</p>')
    if gmaps.get("postcode"):
        lines.append(f'<p><strong>Postcode:</strong> {_esc(gmaps.get("postcode"))}</p>')
    if gmaps.get("about_us_url"):
        lines.append(f'<p><strong>About Us:</strong> {_link("About Us", gmaps.get("about_us_url"))}</p>')
    if gmaps.get("category"):
        lines.append(f'<p><strong>Category:</strong> {_esc(gmaps.get("category"))}</p>')
    if gmaps.get("place_id"):
        lines.append(f'<p><strong>Place ID:</strong> {_esc(gmaps.get("place_id"))}</p>')
    if gmaps.get("google_maps_url"):
        lines.append(f'<p><strong>Google Maps URL:</strong> {_link("Google Maps", gmaps.get("google_maps_url"))}</p>')
    if gmaps.get("rating") is not None:
        lines.append(f'<p><strong>Rating:</strong> {stars_svg_html(gmaps.get("rating"))}</p>')
    if gmaps.get("review_summary"):
        lines.append("<h3>Recent Google Maps reviews</h3>")
        for rv in gmaps["review_summary"]:
            lines.append(f'<p>{_esc(rv)}</p>')
    if gmaps.get("services_observed"):
        lines.append("<h3>Services observed</h3>")
        lines.append("<ul>")
        for svc in gmaps["services_observed"]:
            lines.append(f"<li>{_esc(svc)}</li>")
        lines.append("</ul>")
    if gmaps.get("hours"):
        lines.append("<h3>Hours (from live Places API)</h3>")
        lines.append("<ul>")
        for entry in gmaps["hours"]:
            lines.append(f"<li>{_esc(entry)}</li>")
        lines.append("</ul>")

    # ---- Companies House ----
    ch = config.companies_house
    if ch:
        lines.append(f'<h2 id="companies-house">🏢 Companies House — {_esc(ch.get("company_name", ""))} <span class="old-badge">OLD</span></h2>')
        lines.append('<p class="old-note">Previous Companies House observation — retained for reference.</p>')
        lines.append("<p>Registered at Companies House (UK):</p>")
        lines.append(f'<p><strong>Company name:</strong> {_esc(ch.get("company_name"))}</p>')
        lines.append(f'<p><strong>Company number:</strong> {_esc(ch.get("company_number"))}</p>')
        lines.append(f'<p><strong>Incorporation date:</strong> {_esc(ch.get("incorporation_date"))}</p>')
        lines.append(f'<p><strong>Registered office address:</strong> {_esc(ch.get("registered_office_address"))}</p>')
        lines.append(f'<p><strong>Company status:</strong> {_esc(ch.get("company_status"))}</p>')
        lines.append(f'<p><strong>Nature of business (SIC):</strong> {_esc(ch.get("nature_of_business"))}</p>')
        lines.append(f'<p><strong>Latest accounts made up to:</strong> {_esc(ch.get("latest_accounts_made_up_to"))}</p>')
        lines.append("")
        lines.append("<h3>Company officers</h3>")
        lines.append('<div class="table-wrap"><table>')
        lines.append("<thead><tr>")
        lines.append("<th>Officer</th><th>Role</th><th>Date of birth</th><th>Appointed</th><th>Resigned</th><th>Nationality</th><th>Country of residence</th><th>Occupation</th>")
        lines.append("</tr></thead><tbody>")
        for officer in ch.get("officers", []):
            lines.append("<tr>")
            lines.append(f"<td>{_esc(officer.get('name'))}</td>")
            lines.append(f"<td>{_esc(officer.get('role'))}</td>")
            lines.append(f"<td>{_esc(officer.get('date_of_birth'))}</td>")
            lines.append(f"<td>{_esc(officer.get('appointed'))}</td>")
            lines.append(f"<td>{_esc(officer.get('resigned'))}</td>")
            lines.append(f"<td>{_esc(officer.get('nationality'))}</td>")
            lines.append(f"<td>{_esc(officer.get('country_of_residence'))}</td>")
            lines.append(f"<td>{_esc(officer.get('occupation'))}</td>")
            lines.append("</tr>")
        lines.append("</tbody></table></div>")
        lines.append(f'<p><strong>Total officers:</strong> {_esc(ch.get("total_officers"))}</p>')
        lines.append(f'<p><strong>Company secretary:</strong> {_esc(ch.get("company_secretary"))}</p>')
        lines.append(f'<p><strong>Changes in company management:</strong> {_esc(ch.get("management_changes"))}</p>')
        lines.append(f'<p><strong>Source:</strong> {_esc(ch.get("source"))}</p>')

    # ---- Socials & Directory Listings ----
    lines.append('<h2 id="socials-directory-listings">📱 Socials & Directories <span class="old-badge">OLD</span></h2>')
    lines.append('<p class="old-note">Previous passive observations — retained for reference.</p>')
    lines.append("<p>All fetched passively; no login, no scraping, no active enumeration.</p>")
    for platform, info in socials.items():
        if platform == "_meta":
            continue
        lines.append(f'<details><summary>{_esc(platform)}</summary>')
        lines.append(f'<p><strong>URL:</strong> {_link(_esc(info.get("url")), info.get("url"))}</p>')
        if info.get("handle"):
            lines.append(f'<p><strong>Handle:</strong> {_esc(info.get("handle"))}</p>')
        if info.get("address"):
            lines.append(f'<p><strong>Address:</strong> {_esc(info.get("address"))}</p>')
        if info.get("phone"):
            lines.append(f'<p><strong>Phone:</strong> {_esc(info.get("phone"))}</p>')
        if info.get("website"):
            lines.append(f'<p><strong>Website:</strong> {_link("Website", info.get("website"))}</p>')
        if info.get("category"):
            lines.append(f'<p><strong>Category:</strong> {_esc(info.get("category"))}</p>')
        if info.get("hours"):
            lines.append(f'<p><strong>Hours:</strong> {_esc(info.get("hours"))}</p>')
        if info.get("visible_name"):
            lines.append(f'<p><strong>Visible name:</strong> {_esc(info.get("visible_name"))}</p>')
        if info.get("visible_details"):
            lines.append(f'<p><strong>Visible details:</strong> {_esc(info.get("visible_details"))}</p>')
        if info.get("name") and info.get("name") != socials.get(platform, {}).get("visible_name"):
            lines.append(f'<p><strong>Listing name:</strong> {_esc(info.get("name"))}</p>')
        lines.append(f'<p><strong>Source:</strong> {_esc(info.get("source"))}</p>')
        if platform == "trustpilot":
            lines.append(f'<p><strong>Company:</strong> {_esc(info.get("company_name"))}</p>')
            lines.append(f'<p><strong>Website:</strong> {_link("Website", info.get("website"))}</p>')
            lines.append(f'<p><strong>TrustScore:</strong> {_esc(info.get("trust_score"))}</p>')
            lines.append(f'<p><strong>Total reviews:</strong> {_esc(info.get("total_reviews"))}</p>')
            lines.append(f'<p><strong>Star rating breakdown:</strong> {_esc(info.get("star_breakdown"))}</p>')
            lines.append(f'<p><strong>Recent review:</strong> {_esc(info.get("recent_review"))}</p>')
        lines.append("</details>")

    # ---- Close page-content wrapper ----
    lines.append("</div>")

    # ---- Footer ----
    lines.append("")
    lines.append('<footer class="seedai-footer">')
    lines.append('    <div class="seedai-brand">')
    lines.append(f'        <span class="seedai-icon">{config.footer_icon}</span>')
    lines.append(f'        <span class="seedai-name">{config.footer_brand}</span>')
    lines.append("    </div>")
    lines.append('    <div class="seedai-notice">')
    lines.append("        Generated by <strong>Project Redress</strong> (UK jurisdiction).")
    lines.append("        All data passively observed from public pages.")
    lines.append("        No scraping, no login, no unauthorised access.")
    lines.append("        Review before use.")
    lines.append("    </div>")
    lines.append("</footer>")

    if config.js_url:
        lines.append(f'<script src="{config.js_url}"></script>')
    else:
        # ---- Cache-busting reload for iOS Safari ----
        lines.append("<script>")
        lines.append("    // Force a fresh load from the server on first visit so iPhone Safari")
        lines.append("    // does not serve a stale cached copy. sessionStorage prevents a reload loop.")
        lines.append(f"    if (!sessionStorage.getItem('{config.session_storage_key}')) {{")
        lines.append(f"        sessionStorage.setItem('{config.session_storage_key}', '1');")
        lines.append("        window.location.reload();")
        lines.append("    }")
        lines.append("    // Dynamic reload after 1 minute to refresh the page content")
        lines.append("    setTimeout(function() { location.reload(); }, 60000);")
        lines.append("</script>")

    # ---- Theme toggle JS (dash-style) ----
    lines.append("<script>")
    lines.append("(function() {")
    lines.append("    var themeEl = document.getElementById('nav-theme');")
    lines.append("    var root = document.documentElement;")
    lines.append("")
    lines.append("    function sunEl() { return themeEl.querySelector('.theme-sun'); }")
    lines.append("    function moonEl() { return themeEl.querySelector('.theme-moon'); }")
    lines.append("")
    lines.append("    function setTheme(theme) {")
    lines.append("        root.setAttribute('data-theme', theme);")
    lines.append("        localStorage.setItem('profile-theme', theme);")
    lines.append("        if (themeEl) {")
    lines.append("            var isLight = theme === 'light';")
    lines.append("            sunEl().style.display = isLight ? 'block' : 'none';")
    lines.append("            moonEl().style.display = isLight ? 'none' : 'block';")
    lines.append("        }")
    lines.append("    }")
    lines.append("")
    lines.append("    function toggleTheme() {")
    lines.append("        var current = root.getAttribute('data-theme') || 'dark';")
    lines.append("        setTheme(current === 'dark' ? 'light' : 'dark');")
    lines.append("    }")
    lines.append("")
    lines.append("    if (themeEl) {")
    lines.append("        themeEl.addEventListener('click', toggleTheme);")
    lines.append("    }")
    lines.append("")
    lines.append("    var saved = localStorage.getItem('profile-theme');")
    lines.append("    setTheme(saved || 'dark');")
    lines.append("})();")
    lines.append("</script>")

    lines.append("</body>")
    lines.append("</html>")

    return "\n".join(lines)


def main(config: ProfileConfig, output_path: str | Path | None = None) -> None:
    """Generate the HTML profile for the given config and write to output_path.

    If output_path is None, writes to <cwd>/<output_filename>.
    Each generate.py should pass its own output path explicitly.
    """
    if output_path is None:
        output_path = Path(config.output_filename)
    else:
        output_path = Path(output_path)

    api_key = os.getenv("GOOGLE_PLACES_API_KEY", "")
    gmaps = get_google_maps_details(api_key, config)
    socials = get_socials(config)

    html_out = render_html(gmaps, socials, config)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html_out, encoding="utf-8")

    print(f"HTML written to {output_path}")
    print(f"Business: {gmaps['name']} — {gmaps.get('address')}")
    print(f"Phone: {gmaps.get('phone')}  Website: {gmaps.get('website')}")
    print(f"Live API: {gmaps.get('live')}  Source: {gmaps.get('source')}")
    if gmaps.get("live_error"):
        print(f"Live error: {gmaps['live_error']}")
    print(f"Socials entries: {len([k for k in socials if k != '_meta'])}")
    print("\nNext steps (you must do these yourself):")
    print("  1. Review the output file")
    print("  2. For live Google Maps data, enable the Places API in Google Cloud Console,")
    print("     then set GOOGLE_PLACES_API_KEY and flip live_api_enabled=True in")
    print("     your profile's generate.py config. No Place ID is needed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Render an OSINT profile from a ProfileConfig")
    parser.add_argument("--output", default=None, help="Output HTML file path")
    args = parser.parse_args()
    # Default empty config — users should import ProfileConfig in their own generate.py
    main(ProfileConfig(), args.output)
