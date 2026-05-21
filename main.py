"""
RENDE Talent Scraper — Main Entry Point
─────────────────────────────────────────
Run this file to start scraping. It asks a few questions, runs the
scrapers you choose, and saves CSVs to the data/ folder.

How to run:
  python main.py
"""

import os
from dotenv import load_dotenv

load_dotenv()

from scrapers.github_scraper  import search_developers, save_to_csv as save_github
from scrapers.reddit_scraper  import search_talent,     save_to_csv as save_reddit
from scrapers.behance_scraper import search_designers,  save_to_csv as save_behance

SUGGESTED_COUNTRIES = [
    "Philippines", "India", "Nigeria", "Kenya",
    "Pakistan", "Bangladesh", "Colombia", "Argentina",
    "Vietnam", "Indonesia", "Ghana", "Brazil",
]

DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "data"))


def ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    value = input(f"{prompt}{suffix}: ").strip()
    return value if value else default


def _env_status() -> dict[str, bool]:
    """Check which API keys are configured."""
    return {
        "GitHub":  bool(os.getenv("GITHUB_TOKEN") and os.getenv("GITHUB_TOKEN") != "your_github_token_here"),
        "Reddit":  bool(os.getenv("REDDIT_CLIENT_ID") and os.getenv("REDDIT_CLIENT_ID") != "your_reddit_client_id_here"),
        "Behance": True,  # no key needed
    }


def main():
    print("\n" + "=" * 58)
    print("  RENDE Talent Scraper")
    print("=" * 58)

    # Show key status so user knows which scrapers will work
    status = _env_status()
    print("\n  API key status:")
    for name, ready in status.items():
        icon = "✓" if ready else "✗ (not configured — see .env.example)"
        print(f"    {icon}  {name}")

    # Tell the user exactly where files will be saved upfront
    print(f"\n  Results will be saved to:\n    {DATA_DIR}/")

    print("\n  Suggested countries to search:")
    for i, country in enumerate(SUGGESTED_COUNTRIES, 1):
        print(f"    {i:>2}. {country}")

    print()
    country = ask("Enter a country to search (or type your own)", default="Philippines")

    print("\nWhich scrapers would you like to run?")
    run_github  = ask("  GitHub  — finds developers  (y/n)", default="y" if status["GitHub"]  else "n").lower() == "y"
    run_reddit  = ask("  Reddit  — finds both        (y/n)", default="y" if status["Reddit"]  else "n").lower() == "y"
    run_behance = ask("  Behance — finds designers   (y/n)", default="y").lower() == "y"

    saved_files: list[str] = []

    # ── GitHub ────────────────────────────────────────────────────────────────
    if run_github:
        if not status["GitHub"]:
            print("\n  [GitHub] Skipped — GITHUB_TOKEN not set in .env")
        else:
            language = ask("\nFilter GitHub by coding language? (leave blank for any)", default="")
            profiles = search_developers(location=country, language=language, max_results=50)
            if profiles:
                path = os.path.join("data", "github_talent.csv")
                save_github(profiles, path)
                saved_files.append(os.path.abspath(path))

    # ── Reddit ────────────────────────────────────────────────────────────────
    if run_reddit:
        if not status["Reddit"]:
            print("\n  [Reddit] Skipped — Reddit keys not set in .env")
        else:
            raw = ask("\nFilter Reddit by skill keywords? e.g. python,figma (blank = all)", default="")
            keywords = [k.strip() for k in raw.split(",")] if raw else None
            posts = search_talent(keywords=keywords, max_per_subreddit=30)
            if posts:
                path = os.path.join("data", "reddit_talent.csv")
                save_reddit(posts, path)
                saved_files.append(os.path.abspath(path))

    # ── Behance ───────────────────────────────────────────────────────────────
    if run_behance:
        field = ask("\nBehance creative field? (graphic-design / ui-ux / web-design)", default="graphic-design")
        designers = search_designers(location=country, field=field, max_results=30)
        if designers:
            path = os.path.join("data", "behance_talent.csv")
            save_behance(designers, path)
            saved_files.append(os.path.abspath(path))

    # ── Summary ───────────────────────────────────────────────────────────────
    print("\n" + "=" * 58)
    if saved_files:
        print("  Done! Files saved:")
        for f in saved_files:
            print(f"    → {f}")
        print("\n  Tip: open any .csv file in Excel or Numbers to review results.")
    else:
        print("  No results were saved. Check API key setup or try a different country.")
    print("=" * 58 + "\n")


if __name__ == "__main__":
    main()
