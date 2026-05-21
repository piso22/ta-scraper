"""
Shared utilities used by all three scrapers.

retry_request  — wraps every HTTP call so a temporary failure (network
                 blip, server hiccup) automatically retries instead of
                 crashing the whole run.

validate_env   — checks that all required .env keys are filled in before
                 we start, so you get a clear error message instead of a
                 confusing crash mid-run.

save_csv       — saves results to a CSV and prints the full path on your
                 Mac so you know exactly where to find the file.
"""

import os
import time
import requests
import pandas as pd


# ── Retry logic ──────────────────────────────────────────────────────────────

def retry_request(
    url: str,
    headers: dict = None,
    params: dict = None,
    max_attempts: int = 3,
    timeout: int = 15,
) -> requests.Response | None:
    """
    Make an HTTP GET request, automatically retrying on failure.

    How it works:
      On the first failure it waits 2 seconds, then 4, then 8 ("exponential
      backoff"). This handles temporary blips without hammering the server.
      After max_attempts failures it gives up and returns None.

    Args:
        url:          The URL to fetch.
        headers:      Optional HTTP headers (e.g. Authorization token).
        params:       Optional query parameters (e.g. {"page": 2}).
        max_attempts: How many times to try before giving up.
        timeout:      Seconds to wait for the server to respond.

    Returns:
        A requests.Response object, or None if all attempts failed.
    """
    for attempt in range(1, max_attempts + 1):
        try:
            response = requests.get(url, headers=headers, params=params, timeout=timeout)

            # 5xx codes mean the server had a problem — worth retrying
            if response.status_code in (500, 502, 503, 504):
                raise requests.RequestException(f"server error {response.status_code}")

            return response

        except requests.RequestException as e:
            if attempt == max_attempts:
                print(f"  [network] All {max_attempts} attempts failed: {e}")
                return None

            wait_seconds = 2 ** attempt  # 2s → 4s → 8s
            print(f"  [network] Attempt {attempt} failed ({e}). Retrying in {wait_seconds}s...")
            time.sleep(wait_seconds)

    return None


# ── Environment variable validation ──────────────────────────────────────────

def validate_env(required_keys: list[str]) -> bool:
    """
    Check that all required keys are present and non-empty in the .env file.

    Returns True if everything is set, False if anything is missing.
    Prints a helpful message listing exactly what's missing and where to get it.
    """
    missing = [k for k in required_keys if not os.getenv(k)]

    if not missing:
        return True

    print("\n" + "─" * 50)
    print("  MISSING REQUIRED KEYS IN YOUR .env FILE")
    print("─" * 50)
    for key in missing:
        print(f"  ✗ {key}")
    print()
    print("  See .env.example for instructions on where to get each key.")
    print("─" * 50 + "\n")
    return False


# ── CSV saving ────────────────────────────────────────────────────────────────

def save_csv(records: list[dict], filename: str, label: str = "") -> str | None:
    """
    Save a list of dicts to a CSV file and print the full absolute path.

    Why absolute path?
      Relative paths like "data/github_talent.csv" are confusing — they
      depend on which folder you ran the script from. The absolute path
      (e.g. /Users/you/Documents/RENDE-web-scraper/data/github_talent.csv)
      tells you exactly where to look in Finder.

    Args:
        records:  List of dicts (one per person found).
        filename: Relative or absolute path for the CSV.
        label:    Short name used in log messages, e.g. "GitHub".

    Returns:
        The absolute path of the saved file, or None if nothing was saved.
    """
    if not records:
        print(f"  [{label or 'save'}] No records to save — skipping.")
        return None

    folder = os.path.dirname(filename)
    if folder:
        os.makedirs(folder, exist_ok=True)

    df = pd.DataFrame(records)

    # Deduplicate: drop rows where every column is identical
    before = len(df)
    df = df.drop_duplicates()
    dupes = before - len(df)
    if dupes:
        print(f"  [{label}] Removed {dupes} duplicate row(s).")

    df.to_csv(filename, index=False)

    abs_path = os.path.abspath(filename)
    tag = f"[{label}] " if label else ""
    print(f"  {tag}Saved {len(df)} rows → {abs_path}")
    return abs_path
