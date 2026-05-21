"""
Behance Designer Scraper
─────────────────────────
What this does:
  Behance is Adobe's design portfolio platform. We search by location and
  creative field to find designers in developing countries.

  Behance is a Next.js app — meaning it builds pages with JavaScript in
  the browser, which makes plain HTML scraping unreliable. However, Next.js
  apps embed their page data as JSON inside a <script id="__NEXT_DATA__">
  tag. We extract that JSON instead of trying to parse HTML classes.

  Fallback: if the JSON approach doesn't find data, we try HTML parsing.

  We collect: name, location, profile URL, and listed skills/fields.

A word on reliability:
  HTML scraping is inherently more fragile than an API. If Behance changes
  how they structure their pages, this scraper may need updating. You'll
  see a clear message if it stops finding data.
"""

import os
import sys
import json
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from utils import retry_request, save_csv
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def search_designers(location: str, field: str = "graphic-design", max_results: int = 50) -> list[dict]:
    """
    Search Behance for designers by location and creative field.

    Args:
        location:    Country to search in, e.g. "Philippines"
        field:       Creative field, e.g. "graphic-design", "ui-ux", "web-design"
        max_results: How many profiles to collect

    Returns:
        A list of dicts, one per designer found.
    """
    results: list[dict] = []
    seen_urls: set[str] = set()
    page = 1

    print(f"\n[Behance] Searching for '{field}' designers in '{location}'...")

    while len(results) < max_results:
        url = "https://www.behance.net/search/users"
        params = {"field": field, "location": location, "page": page}

        response = retry_request(url, headers=HEADERS, params=params, timeout=20)

        if response is None:
            print("  [Behance] Could not reach Behance after retries. Stopping.")
            break

        if response.status_code == 429:
            print("  [Behance] Rate limited — waiting 45 seconds...")
            time.sleep(45)
            continue

        if response.status_code == 403:
            print("  [Behance] Access blocked (403). Behance may be blocking automated requests.")
            print("  [Behance] Try again later or reduce max_results.")
            break

        if response.status_code != 200:
            print(f"  [Behance] Unexpected status {response.status_code}. Stopping.")
            break

        # Strategy 1: extract from the embedded JSON (more reliable)
        profiles = _extract_from_next_data(response.text)

        # Strategy 2: fall back to HTML parsing if JSON wasn't found
        if not profiles:
            soup = BeautifulSoup(response.text, "html.parser")
            profiles = _extract_from_html(soup)

        if not profiles:
            print(f"  [Behance] No profiles found on page {page}.")
            if page == 1:
                print("  [Behance] Behance may be rendering with JavaScript only.")
                print("  [Behance] Try a different location spelling (e.g. 'PH' instead of 'Philippines').")
            break

        added = 0
        for profile in profiles:
            if len(results) >= max_results:
                break
            url_key = profile.get("profile_url", "")
            if url_key and url_key in seen_urls:
                continue
            seen_urls.add(url_key)
            results.append(profile)
            added += 1
            print(f"  [{len(results):>3}] {profile['name']} — {profile['location']}")

        if added == 0:
            break  # all results on this page were duplicates — we're done

        page += 1
        time.sleep(2)

    print(f"  [Behance] Collected {len(results)} designer profiles.")
    return results


def _extract_from_next_data(html: str) -> list[dict]:
    """
    Behance (Next.js) embeds all page data as JSON inside a script tag:
      <script id="__NEXT_DATA__" type="application/json">{ ... }</script>

    We parse that JSON and dig into the users array.
    This is faster and more reliable than parsing HTML classes.
    """
    try:
        soup = BeautifulSoup(html, "html.parser")
        script_tag = soup.find("script", {"id": "__NEXT_DATA__"})
        if not script_tag:
            return []

        data = json.loads(script_tag.string)

        # Navigate the nested JSON to find user records
        # The exact path can vary — try the most common locations
        search_results = (
            data.get("props", {})
                .get("pageProps", {})
                .get("initialData", {})
                .get("search", {})
                .get("users", {})
                .get("items", [])
        )

        if not search_results:
            # Try alternate path
            search_results = (
                data.get("props", {})
                    .get("pageProps", {})
                    .get("users", [])
            )

        profiles = []
        for user in search_results:
            name = user.get("display_name") or user.get("username", "")
            location = user.get("city") or user.get("location") or user.get("country", "")
            profile_url = f"https://www.behance.net/{user.get('username', '')}"
            fields = ", ".join(f.get("name", "") for f in user.get("fields", []))

            if name:
                profiles.append({
                    "name":        name,
                    "location":    location or "unknown",
                    "profile_url": profile_url,
                    "fields":      fields,
                    "platform":    "Behance",
                })

        return profiles

    except (json.JSONDecodeError, AttributeError, KeyError):
        return []


def _extract_from_html(soup: BeautifulSoup) -> list[dict]:
    """
    Fallback: try to find designer cards by searching for common HTML
    class patterns. Less reliable but catches cases where JSON extraction fails.
    """
    profiles = []

    # Behance wraps user cards in divs — class names vary but contain "UserCard"
    cards = soup.find_all("div", class_=lambda c: c and "UserCard" in c)

    if not cards:
        # Last resort: look for any <a> tag pointing to a Behance user profile
        cards = soup.find_all("a", href=lambda h: h and "behance.net/" in str(h))

    for card in cards:
        name     = _text_by_class(card, ["UserCard-name", "user-name", "Profile-name"])
        location = _text_by_class(card, ["UserCard-location", "user-location", "Profile-location"])
        link     = card.find("a", href=True) if card.name != "a" else card
        profile_url = (link["href"] if link else "") if link else ""

        if profile_url and not profile_url.startswith("http"):
            profile_url = f"https://www.behance.net{profile_url}"

        if name:
            profiles.append({
                "name":        name,
                "location":    location or "unknown",
                "profile_url": profile_url,
                "fields":      "",
                "platform":    "Behance",
            })

    return profiles


def _text_by_class(element, candidates: list[str]) -> str:
    """Try several CSS class names, return text of first match found."""
    for cls in candidates:
        tag = element.find(class_=lambda c: c and cls in c)
        if tag:
            return tag.get_text(strip=True)
    return ""


def save_to_csv(profiles: list[dict], filename: str = "data/behance_talent.csv") -> None:
    save_csv(profiles, filename, label="Behance")


if __name__ == "__main__":
    profiles = search_designers(location="Philippines", field="graphic-design", max_results=20)
    save_to_csv(profiles)
