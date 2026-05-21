"""
Reddit Talent Scraper
─────────────────────
What this does:
  Certain subreddits exist for people to offer freelance services. Posts
  look like:
    "[FOR HIRE] Full-stack developer, 3 years exp, $25/hr, open to remote"

  We use PRAW (Python Reddit API Wrapper) to read those posts, filtering
  for "[FOR HIRE]" so we only get people *offering* work, not looking to hire.

  We collect: Reddit username, post title, post body (lists skills +
  rates), number of upvotes, and a direct link to contact them.

Subreddits searched:
  r/forhire         – General freelance marketplace
  r/HireAProgrammer – Specifically developers
  r/slavelabour     – (Misleading name) Budget-friendly freelancers

Note on location:
  Reddit posts don't include country by default — people usually mention
  their timezone or country inside the post body. Read the "body" column
  in the CSV to find location clues.
"""

import os
import sys
import prawcore

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from utils import save_csv, validate_env
from dotenv import load_dotenv
import praw
import pandas as pd

load_dotenv()

SUBREDDITS = ["forhire", "HireAProgrammer", "slavelabour"]
ENV_KEYS = ["REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET", "REDDIT_USER_AGENT"]

FOR_HIRE_SIGNALS = ["[for hire]", "for hire", "[available]", "available for hire"]
HIRING_SIGNALS   = ["[hiring]", "[paid]", "[task]"]  # posts we want to skip


def _get_reddit_client() -> praw.Reddit:
    return praw.Reddit(
        client_id=os.getenv("REDDIT_CLIENT_ID"),
        client_secret=os.getenv("REDDIT_CLIENT_SECRET"),
        user_agent=os.getenv("REDDIT_USER_AGENT", "talent-scraper/1.0"),
    )


def _is_for_hire(title: str) -> bool:
    """
    Return True if the post title indicates someone is *offering* work.
    We check for known "for hire" phrases and exclude known "hiring" phrases.
    """
    lower = title.lower()
    if any(signal in lower for signal in HIRING_SIGNALS):
        return False
    return any(signal in lower for signal in FOR_HIRE_SIGNALS)


def search_talent(keywords: list[str] = None, max_per_subreddit: int = 50) -> list[dict]:
    """
    Search job subreddits for people offering services.

    Args:
        keywords:          Filter by skill keywords, e.g. ["python", "figma"].
                           Leave as None to collect all [FOR HIRE] posts.
        max_per_subreddit: Max posts to collect from each subreddit.

    Returns:
        A list of dicts, one per post found.
    """
    if not validate_env(ENV_KEYS):
        return []

    reddit = _get_reddit_client()
    results: list[dict] = []
    seen_ids: set[str] = set()

    for subreddit_name in SUBREDDITS:
        print(f"\n[Reddit] Scanning r/{subreddit_name}...")

        try:
            subreddit = reddit.subreddit(subreddit_name)
            # Touch the subreddit once to trigger any auth errors early
            _ = subreddit.display_name
        except prawcore.exceptions.NotFound:
            print(f"  [Reddit] r/{subreddit_name} not found — skipping.")
            continue
        except prawcore.exceptions.Forbidden:
            print(f"  [Reddit] r/{subreddit_name} is private — skipping.")
            continue
        except Exception as e:
            print(f"  [Reddit] Could not access r/{subreddit_name}: {e}")
            continue

        count = 0
        fetch_limit = max_per_subreddit * 4  # fetch extra because we'll filter most out

        try:
            for post in subreddit.new(limit=fetch_limit):
                if count >= max_per_subreddit:
                    break

                # Skip posts we've already seen (can happen across paginations)
                if post.id in seen_ids:
                    continue

                if not _is_for_hire(post.title):
                    continue

                # Keyword filter — skip if none of the keywords appear in the post
                if keywords:
                    post_text = (post.title + " " + (post.selftext or "")).lower()
                    if not any(kw.lower() in post_text for kw in keywords):
                        continue

                # Safely get the username — account may be deleted
                try:
                    username = post.author.name if post.author else "[deleted]"
                except Exception:
                    username = "[deleted]"

                record = {
                    "username":   username,
                    "subreddit":  subreddit_name,
                    "title":      post.title,
                    "body":       (post.selftext or "")[:600],  # first 600 chars of their post
                    "upvotes":    post.score,
                    "post_url":   f"https://reddit.com{post.permalink}",
                    "created_at": pd.to_datetime(post.created_utc, unit="s").strftime("%Y-%m-%d"),
                }

                seen_ids.add(post.id)
                results.append(record)
                count += 1
                print(f"  [{count:>3}] u/{username} — {post.title[:70]}")

        except prawcore.exceptions.TooManyRequests:
            print(f"  [Reddit] Rate limited on r/{subreddit_name}. Partial results saved.")
        except Exception as e:
            print(f"  [Reddit] Unexpected error on r/{subreddit_name}: {e}")

    print(f"\n  [Reddit] Collected {len(results)} posts across {len(SUBREDDITS)} subreddits.")
    return results


def save_to_csv(posts: list[dict], filename: str = "data/reddit_talent.csv") -> None:
    save_csv(posts, filename, label="Reddit")


if __name__ == "__main__":
    posts = search_talent(keywords=["python", "javascript", "figma", "design"], max_per_subreddit=20)
    save_to_csv(posts)
