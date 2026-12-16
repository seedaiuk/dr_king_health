#!/usr/bin/env python3
"""
generate.py — Dr King Health OSINT profile generator (template).
Thin wrapper around profile_template.py.
"""

import argparse
import sys
from pathlib import Path
from typing import Any

# Make the shared template importable (same directory).
sys.path.insert(0, str(Path(__file__).resolve().parent))

from profile_template import ProfileConfig, main  # noqa: E402


# ---- Dr King Health configuration (OSINT data gathered 2026-12-08) ----
CONFIG = ProfileConfig(
    company_name="Dr King Health Foods Ltd",
    company_short="Dr King Health",
    page_title="Dr King Health — Profile",
    h1_emoji="",
    h1_text="Dr King Health — Profile",
    search_query="Dr King Health Foods 2 Marina Court Marnham Crescent Greenford UB6 9SS",
    live_api_enabled=False,
    also_known_as=["Dr King Health", "Dr King Health Foods"],
    gmaps_hardcoded={
        "name": "Dr King Health Foods Ltd",
        "address": "2 Marina Court, Marnham Crescent, Greenford, UB6 9SS, United Kingdom",
        "postcode": "UB6 9SS",
        "phone": "+44 20 7381 5485",
        "international_phone": "+44 20 7381 5485",
        "website": "https://drkinghealth.com/",
        "about_us_url": None,
        "category": "Food Manufacturer",
        "services_observed": [
            "Breakfast cereal manufacture",
            "Cereals-based food manufacture",
        ],
        "place_id": None,
        "rating": None,
        "reviews": None,
        "google_maps_url": None,
        "source": "hardcoded (observed from Companies House + DNS lookup; not live Places API)",
        "collected_on": "2026-12-08",
    },
    socials_hardcoded={
        "drkinghealth.co.uk": {
            "url": "https://drkinghealth.co.uk/",
            "type": "domain",
            "visible_name": "drkinghealth.co.uk",
            "visible_details": (
                "Domain registered 5 Dec 2026 via Realtime Register BV t/a Axidomains. "
                "Parked on Hostinger (atlas.dns-parking.com / hyperion.dns-parking.com). "
                "A records: 91.108.103.63, 185.77.97.72. SPF: v=spf1 include:_spf.mail.hostinger.com ~all. "
                "DMARC: v=DMARC1; p=none (monitoring only)."
            ),
            "source": "observed (DNS + RDAP lookup)",
        },
        "drkinghealth.com": {
            "url": "https://drkinghealth.com/",
            "type": "domain",
            "visible_name": "drkinghealth.com",
            "visible_details": (
                "Domain active on StackDNS (ns1-4.stackdns.com). "
                "A record: 185.151.30.126. MX: mx.stackmail.com. "
                "SPF: v=spf1 include:spf.stackmail.com a mx -all. "
                "No DMARC policy found."
            ),
            "source": "observed (DNS lookup)",
        },
    },
    companies_house={
        "company_name": "DR KING HEALTH FOODS LTD",
        "company_number": "08634397",
        "incorporation_date": "1 August 2013",
        "registered_office_address": "2 Marina Court, Marnham Crescent, Greenford, UB6 9SS",
        "company_status": "Active",
        "nature_of_business": "10612 — Manufacture of breakfast cereals and cereals-based food",
        "latest_accounts_made_up_to": "31 August 2025",
        "officers": [],
        "total_officers": "0 (redacted — subscribers only)",
        "company_secretary": "None listed",
        "management_changes": "None recorded",
        "source": "Companies House [find-and-update.company-information.service.gov.uk/company/08634397]",
    },
    session_storage_key="drKingHealthRefreshed",
    footer_icon="🌱",
    footer_brand="seedAI",
    output_filename="index.html",
    logo_file="logo.jpg",
    logo_rotate_deg=0.0,
    site_url="https://seedaiuk.github.io/drkinghealth/",
    css_url="https://seedaiuk.github.io/redress/global.css",
    js_url="https://seedaiuk.github.io/redress/global.js",
    related_profiles=[
        {
            "name": "Herbal Zen — Profile",
            "url": "https://seedaiuk.github.io/herbal-zen/",
            "icon": "🌿",
        }
    ],
)


def _prompt(label: str, default: str | None = None) -> str:
    """Prompt the user for input, with an optional default value."""
    suffix = f" [{default}]" if default else ""
    value = input(f"{label}{suffix}: ").strip()
    return value or default or ""


def _prompt_bool(label: str, default: bool = False) -> bool:
    """Prompt for a yes/no answer."""
    suffix = "Y/n" if default else "y/N"
    value = input(f"{label} [{suffix}]: ").strip().lower()
    if not value:
        return default
    return value in ("y", "yes", "true", "1")


def _prompt_list(label: str) -> list[str]:
    """Prompt for a comma-separated list."""
    raw = input(f"{label} (comma-separated): ").strip()
    if not raw:
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def interactive_config() -> ProfileConfig:
    """Collect Dr King Health profile data interactively from the terminal."""
    print("\n=== Dr King Health — Interactive Profile Setup ===\n")

    company_name = _prompt("Company name", CONFIG.company_name)
    page_title = _prompt("Page title", f"{company_name} — OSINT Profile")
    h1_text = _prompt("H1 heading text", company_name)
    search_query = _prompt("Google Places search query", company_name)

    print("\n--- Google Maps details (press Enter to skip) ---")
    gmaps_name = _prompt("Business name", company_name)
    gmaps_address = _prompt("Address")
    gmaps_postcode = _prompt("Postcode")
    gmaps_phone = _prompt("Phone")
    gmaps_international = _prompt("International phone (e.g. +44...)")
    gmaps_website = _prompt("Website URL")
    gmaps_category = _prompt("Category")
    gmaps_services = _prompt_list("Services observed")
    gmaps_source = _prompt("Source note", "placeholder — run live lookup to confirm")

    print("\n--- Socials & Directories ---")
    social_url = _prompt("Primary social/directory URL (press Enter to skip)")
    socials: dict[str, dict[str, Any]] = {}
    if social_url:
        social_name = _prompt("Platform name (e.g. Facebook, Treatwell)", "Website")
        socials[social_name.lower()] = {
            "url": social_url,
            "visible_name": _prompt("Visible name", social_name),
            "visible_details": _prompt("Visible details"),
            "source": "observed (public page)",
        }

    print("\n--- Companies House (press Enter to skip) ---")
    ch_name = _prompt("Company name")
    companies_house = None
    if ch_name:
        companies_house = {
            "company_name": ch_name,
            "company_number": _prompt("Company number"),
            "incorporation_date": _prompt("Incorporation date"),
            "registered_office_address": _prompt("Registered office address"),
            "company_status": _prompt("Company status"),
            "nature_of_business": _prompt("Nature of business (SIC)"),
            "latest_accounts_made_up_to": _prompt("Latest accounts made up to"),
            "officers": [],
            "total_officers": "0",
            "company_secretary": "None listed",
            "management_changes": "None recorded",
            "source": "Companies House",
        }

    print("\n--- Live API ---")
    live_api = _prompt_bool("Enable live Places API lookup?", False)

    print("\n--- Output ---")
    output_filename = _prompt("Output filename", CONFIG.output_filename)

    print("\n=== Configuration complete ===\n")

    return ProfileConfig(
        company_name=company_name,
        company_short=company_name,
        page_title=page_title,
        h1_emoji="🏥",
        h1_text=h1_text,
        search_query=search_query,
        live_api_enabled=live_api,
        also_known_as=_prompt_list("Also known as (aliases)"),
        gmaps_hardcoded={
            "name": gmaps_name,
            "address": gmaps_address,
            "postcode": gmaps_postcode,
            "phone": gmaps_phone,
            "international_phone": gmaps_international,
            "website": gmaps_website,
            "about_us_url": None,
            "category": gmaps_category,
            "services_observed": gmaps_services,
            "place_id": None,
            "rating": None,
            "reviews": None,
            "google_maps_url": None,
            "source": gmaps_source,
            "collected_on": None,
        },
        socials_hardcoded=socials,
        companies_house=companies_house,
        session_storage_key="drKingHealthRefreshed",
        footer_icon="🌱",
        footer_brand="seedAI",
        output_filename=output_filename,
    )


if __name__ == "__main__":
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Render Dr King Health OSINT profile")
    parser.add_argument(
        "--output",
        default=None,
        help="Output HTML file path (defaults to index.html next to this script)",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Prompt for profile data interactively in the terminal",
    )
    args = parser.parse_args()

    if args.interactive:
        config = interactive_config()
    else:
        config = CONFIG

    output_path = args.output or Path(__file__).resolve().parent / config.output_filename
    main(config, output_path)
