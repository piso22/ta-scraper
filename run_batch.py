"""
Batch Talent Scraper — 10 Countries
─────────────────────────────────────
Run this file instead of main.py when you want to scrape all 10 target
countries in one go, no questions asked.

How to run:
  python run_batch.py

What it does:
  1. Loops through all 10 countries and pulls GitHub developer profiles
  2. Runs the Reddit scraper once (Reddit is not country-specific)
  3. Scores every person on a 0–100 scale based on public signals
  4. Combines everything into one master CSV: data/talent_master.csv

Scoring explained:
  We can't know someone's age or school from GitHub, but we can score
  how "reachable and active" they are:
    +30  Has a public email address (means we can actually contact them)
    +15  Has written a bio (means they care about their profile)
    +15  Has more than 10 followers (means others find their work useful)
    +10  Has more than 50 followers (bonus for popular devs)
    +15  Has more than 5 public repos (actively building things)
    +10  Has more than 20 public repos (prolific builder)
    +5   Has a personal website or blog linked
    ────
    100  maximum possible score
"""

import os
import time
import pandas as pd
from dotenv import load_dotenv

load_dotenv()

# We import directly from the scrapers folder
from scrapers.github_scraper import search_developers
from scrapers.reddit_scraper import search_talent

# ── The 10 target countries ───────────────────────────────────────────────────
# GitHub understands these as location strings in user profiles.
# "Indonesia" and "Vietnam" work; we also try alternate spellings as fallbacks.
TARGET_COUNTRIES = [
    "Brazil",
    "Colombia",
    "Chile",
    "Mexico",
    "United Arab Emirates",
    "Portugal",
    "Romania",
    "Turkey",
    "Indonesia",
    "Vietnam",
]

# How many GitHub profiles to pull per country (10 countries × 50 = up to 500)
PROFILES_PER_COUNTRY = 50

# Where to save the final combined spreadsheet
OUTPUT_FILE = "data/talent_master.csv"


# ── Scoring ───────────────────────────────────────────────────────────────────

def score_profile(row: dict) -> int:
    """
    Calculate a 0–100 reachability + activity score for one person.

    We score based on what's publicly available on GitHub:
    the more active and reachable they are, the higher the score.
    """
    score = 0

    # Reachability signals
    if row.get("email"):
        score += 30   # Has a public email — we can actually reach them

    if row.get("blog"):
        score += 5    # Has a personal website or LinkedIn linked

    # Activity / engagement signals
    if row.get("bio"):
        score += 15   # Took the time to write a bio

    followers = row.get("followers") or 0
    if followers > 10:
        score += 15
    if followers > 50:
        score += 10   # Extra points for genuinely popular devs

    repos = row.get("public_repos") or 0
    if repos > 5:
        score += 15
    if repos > 20:
        score += 10   # Extra points for prolific builders

    return min(score, 100)


# ── GitHub batch run ──────────────────────────────────────────────────────────

def run_github_batch() -> list[dict]:
    """
    Loop through all 10 countries, collect GitHub profiles, and return
    them as one combined list.
    """
    all_profiles = []
    seen_usernames: set[str] = set()

    for i, country in enumerate(TARGET_COUNTRIES, 1):
        print(f"\n{'─' * 50}")
        print(f"  Country {i}/{len(TARGET_COUNTRIES)}: {country}")
        print(f"{'─' * 50}")

        profiles = search_developers(
            location=country,
            language="",           # no language filter — get all types of devs
            max_results=PROFILES_PER_COUNTRY,
        )

        # Deduplicate across countries (some devs list multiple locations)
        new = 0
        for p in profiles:
            username = p.get("username", "")
            if username and username not in seen_usernames:
                seen_usernames.add(username)
                p["search_country"] = country   # remember which country found them
                p["score"] = score_profile(p)
                all_profiles.append(p)
                new += 1

        print(f"  → Added {new} new profiles (total so far: {len(all_profiles)})")

        # Be polite between countries — GitHub allows 5,000 requests/hr
        # but pacing prevents us from burning through them too fast
        if i < len(TARGET_COUNTRIES):
            print("  Pausing 3 seconds before next country...")
            time.sleep(3)

    return all_profiles


# ── Reddit run ────────────────────────────────────────────────────────────────

def run_reddit() -> list[dict]:
    """
    Scrape Reddit's freelance subreddits.
    Reddit is not country-filtered — people self-identify their location
    in their post body, so check the 'body' column to find location clues.
    """
    # Check if Reddit keys are configured
    if (
        not os.getenv("REDDIT_CLIENT_ID")
        or os.getenv("REDDIT_CLIENT_ID") == "your_reddit_client_id_here"
    ):
        print("\n[Reddit] Skipped — Reddit keys not set in .env yet.")
        print("  (See the instructions in the README or ask for help setting them up.)")
        return []

    posts = search_talent(
        keywords=["developer", "designer", "python", "javascript", "react",
                  "figma", "ui", "ux", "freelance"],
        max_per_subreddit=50,
    )

    # Add a score for Reddit posts too
    for post in posts:
        post["score"] = 40 if post.get("upvotes", 0) > 5 else 20
        post["search_country"] = "Reddit (self-reported)"

    return posts


# ── Save and display ──────────────────────────────────────────────────────────

def save_master(github_profiles: list[dict], reddit_posts: list[dict]) -> None:
    """
    Combine GitHub and Reddit results into one master spreadsheet,
    sorted by score (highest first).
    """
    os.makedirs("data", exist_ok=True)

    # Build a unified set of columns that works for both sources
    unified = []

    for p in github_profiles:
        unified.append({
            "score":          p.get("score", 0),
            "source":         "GitHub",
            "search_country": p.get("search_country", ""),
            "username":       p.get("username", ""),
            "name":           p.get("name", ""),
            "email":          p.get("email", ""),
            "location":       p.get("location", ""),
            "bio":            p.get("bio", ""),
            "top_language":   p.get("top_language", ""),
            "public_repos":   p.get("public_repos", ""),
            "followers":      p.get("followers", ""),
            "profile_url":    p.get("github_url", ""),
            "blog":           p.get("blog", ""),
            "company":        p.get("company", ""),
            "post_title":     "",
            "post_body":      "",
        })

    for p in reddit_posts:
        unified.append({
            "score":          p.get("score", 0),
            "source":         "Reddit",
            "search_country": p.get("search_country", ""),
            "username":       p.get("username", ""),
            "name":           "",
            "email":          "",
            "location":       "",
            "bio":            "",
            "top_language":   "",
            "public_repos":   "",
            "followers":      "",
            "profile_url":    p.get("post_url", ""),
            "blog":           "",
            "company":        "",
            "post_title":     p.get("title", ""),
            "post_body":      p.get("body", ""),
        })

    if not unified:
        print("\n[save] No results to save.")
        return

    df = pd.DataFrame(unified)
    df = df.sort_values("score", ascending=False).reset_index(drop=True)
    df.index += 1   # start row numbers at 1 instead of 0
    df.to_csv(OUTPUT_FILE, index_label="rank")

    abs_path = os.path.abspath(OUTPUT_FILE)

    print("\n" + "=" * 58)
    print(f"  DONE — {len(df)} total profiles collected")
    print(f"  Saved to: {abs_path}")
    print("=" * 58)
    print("\n  Top 10 by score:")
    print(f"  {'#':<4} {'Score':<7} {'Username':<22} {'Location':<25} {'Email'}")
    print(f"  {'─'*4} {'─'*6} {'─'*22} {'─'*24} {'─'*25}")
    for _, row in df.head(10).iterrows():
        print(
            f"  {_:<4} "
            f"{row['score']:<7} "
            f"{str(row['username']):<22} "
            f"{str(row['location'])[:24]:<25} "
            f"{row['email'] or '(no public email)'}"
        )
    print(f"\n  Open {abs_path}")
    print("  in Excel or Numbers to see the full list.\n")


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 58)
    print("  RENDE Batch Scraper — 10 Countries")
    print("=" * 58)
    print(f"\n  Target countries: {', '.join(TARGET_COUNTRIES)}")
    print(f"  Profiles per country: {PROFILES_PER_COUNTRY}")
    print(f"  Target total: ~{PROFILES_PER_COUNTRY * len(TARGET_COUNTRIES)}")
    print("\n  Starting GitHub scrape...")

    github_profiles = run_github_batch()

    print("\n  Starting Reddit scrape...")
    reddit_posts = run_reddit()

    save_master(github_profiles, reddit_posts)
