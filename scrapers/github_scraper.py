"""
GitHub Talent Scraper
─────────────────────
What this does:
  GitHub has a free "search API" that lets you find users by location and
  coding language. We send it a query like:
    location:Philippines language:javascript
  and it hands back a list of matching GitHub profiles.

  We collect: username, bio, email (if public), top languages, and a
  link to their profile. Results are saved as a CSV you can open in Excel.

How the GitHub API works (plain english):
  Think of it like a Google search, but instead of web pages it returns
  GitHub user profiles. We send our query as URL parameters, GitHub sends
  back JSON (basically a Python dictionary), and we pick out the fields
  we care about.

Rate limits:
  With a free token you get 5,000 requests per hour. GitHub tells us
  in every response how many we have left — we read that number and
  pause automatically when we're running low.
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from utils import retry_request, save_csv, validate_env
from dotenv import load_dotenv

load_dotenv()

BASE_URL = "https://api.github.com"
ENV_KEYS = ["GITHUB_TOKEN"]


def _headers() -> dict:
    return {"Authorization": f"token {os.getenv('GITHUB_TOKEN')}"}


def _check_rate_limit(response) -> None:
    """
    GitHub includes rate limit info in every response header.
    If we're nearly out of requests, pause until the limit resets.
    This prevents us from getting a 403 error mid-run.
    """
    remaining = int(response.headers.get("X-RateLimit-Remaining", 999))
    reset_at   = int(response.headers.get("X-RateLimit-Reset", 0))

    if remaining < 5:
        wait = max(reset_at - int(time.time()), 0) + 2  # +2s buffer
        print(f"  [GitHub] Rate limit almost gone ({remaining} left). Pausing {wait}s...")
        time.sleep(wait)


def search_developers(location: str, language: str = "", max_results: int = 100) -> list[dict]:
    """
    Search GitHub for developers by location and optional coding language.

    Args:
        location:    Country or city to search in, e.g. "Philippines"
        language:    Coding language filter, e.g. "python". Leave blank for any.
        max_results: How many profiles to collect (max GitHub supports is 1000)

    Returns:
        A list of dictionaries, where each dict is one person's info.
    """
    if not validate_env(ENV_KEYS):
        return []

    query = f"location:{location}"
    if language:
        query += f" language:{language}"

    seen_usernames: set[str] = set()
    results: list[dict] = []
    page = 1

    print(f"\n[GitHub] Searching for developers in '{location}'" + (f" ({language})" if language else "") + "...")

    while len(results) < max_results:
        url = f"{BASE_URL}/search/users"
        params = {
            "q":        query,
            "per_page": 30,
            "page":     page,
            "sort":     "repositories",
            "order":    "desc",
        }

        response = retry_request(url, headers=_headers(), params=params)

        if response is None:
            print("  [GitHub] Could not reach GitHub after multiple retries. Stopping.")
            break

        if response.status_code == 403:
            # 403 means we hit the rate limit — check the reset time and wait
            reset_at = int(response.headers.get("X-RateLimit-Reset", time.time() + 60))
            wait = max(reset_at - int(time.time()), 0) + 2
            print(f"  [GitHub] Rate limited. Waiting {wait}s before continuing...")
            time.sleep(wait)
            continue

        if response.status_code == 422:
            print("  [GitHub] Search query was invalid. Check your location/language spelling.")
            break

        if response.status_code != 200:
            print(f"  [GitHub] Unexpected error {response.status_code}: {response.text[:200]}")
            break

        _check_rate_limit(response)

        data = response.json()
        users_on_page = data.get("items", [])

        if not users_on_page:
            print("  [GitHub] No more results.")
            break

        for user in users_on_page:
            if len(results) >= max_results:
                break

            username = user["login"]
            if username in seen_usernames:
                continue  # skip duplicates that sometimes appear across pages
            seen_usernames.add(username)

            profile = _get_user_details(username)
            if profile:
                results.append(profile)
                bio_preview = (profile["bio"] or "(no bio)")[:60]
                print(f"  [{len(results):>3}] {profile['username']} — {bio_preview}")

        page += 1
        time.sleep(0.5)

    print(f"  [GitHub] Collected {len(results)} profiles.")
    return results


def _get_user_details(username: str) -> dict | None:
    """
    Fetch the full profile for one GitHub user.
    The search endpoint gives a stripped-down version; this gets
    email, bio, followers, and more.
    """
    url = f"{BASE_URL}/users/{username}"
    response = retry_request(url, headers=_headers())

    if response is None or response.status_code != 200:
        return None

    u = response.json()
    top_language = _get_top_language(username)

    return {
        "username":     u.get("login"),
        "name":         u.get("name"),
        "email":        u.get("email"),       # only visible if they made it public
        "bio":          u.get("bio"),
        "location":     u.get("location"),
        "public_repos": u.get("public_repos"),
        "followers":    u.get("followers"),
        "top_language": top_language,
        "github_url":   u.get("html_url"),
        "blog":         u.get("blog"),        # often a personal site or LinkedIn
        "company":      u.get("company"),
    }


def _get_top_language(username: str) -> str:
    """Find the most-used language across a user's recent repos."""
    url = f"{BASE_URL}/users/{username}/repos"
    response = retry_request(url, headers=_headers(), params={"sort": "pushed", "per_page": 10})

    if response is None or response.status_code != 200:
        return ""

    counts: dict[str, int] = {}
    for repo in response.json():
        lang = repo.get("language")
        if lang:
            counts[lang] = counts.get(lang, 0) + 1

    return max(counts, key=counts.get) if counts else ""


def save_to_csv(profiles: list[dict], filename: str = "data/github_talent.csv") -> None:
    save_csv(profiles, filename, label="GitHub")


if __name__ == "__main__":
    profiles = search_developers(location="Philippines", language="python", max_results=10)
    save_to_csv(profiles)
