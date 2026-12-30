# Needs: pip install curl_cffi --break-system-packages
#
# Plain `requests` negotiates TLS the way Python does, not the way a real
# browser does - that's visible to a server before it even reads your headers,
# so a spoofed User-Agent alone doesn't help. curl_cffi replays an actual
# Chrome TLS/HTTP2 handshake instead, which is what got your browser a real
# response while the script kept getting 429s from the same IP.
from curl_cffi import requests
import time
import re
import random
import json
from pathlib import Path

CACHE_FILE = Path("case_price_cache.json")
CACHE_TTL = 60 * 60 * 6  # treat a cached price as fresh for 6 hours

# impersonate="chrome" fills in the matching default headers/fingerprint for
# you - no need to hand-craft a User-Agent on top of it.
session = requests.Session(impersonate="chrome")
session.headers.update({"Referer": "https://steamcommunity.com/market/"})


def parse_price(price_str: str):
    """Extracts numeric value from price string like '3,50€', '€3.50', 'R$ 1,23'."""
    if not price_str:
        return None
    match = re.search(r"[\d.,]+", price_str)
    if match:
        return float(match.group(0).replace(",", "."))
    return None


def load_cache():
    if CACHE_FILE.exists():
        try:
            return json.loads(CACHE_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def save_cache(cache):
    try:
        CACHE_FILE.write_text(json.dumps(cache, indent=2))
    except OSError as e:
        print(f"Warning: could not write cache file: {e}")


class RateLimited(Exception):
    """Raised on a 429. This is an IP-wide ban, not something specific to one item -
    retrying immediately just sends more requests, which can refresh/extend the ban."""
    pass


def get_case_price(case_name: str, cache: dict):
    cached = cache.get(case_name)
    if cached and (time.time() - cached["ts"]) < CACHE_TTL:
        print(f"(cached) {case_name}: {cached['price']:.2f}€")
        return cached["price"]

    url = "https://steamcommunity.com/market/priceoverview/"
    params = {"appid": 730, "currency": 3, "market_hash_name": case_name}

    try:
        response = session.get(url, params=params, timeout=10)
    except requests.RequestException as e:
        print(f"Request error for {case_name}: {e}")
        return None

    if response.status_code == 429:
        raise RateLimited(case_name)

    try:
        response.raise_for_status()
    except requests.RequestException as e:
        print(f"Request error for {case_name}: {e}")
        return None

    try:
        data = response.json()
    except ValueError:
        print(f"Invalid JSON response for {case_name}")
        return None

    if not data.get("success"):
        print(f"No price data for {case_name}")
        return None

    price = parse_price(data.get("lowest_price", ""))
    if price is None:
        print(f"Warning: could not parse price '{data.get('lowest_price')}' for {case_name}")
        return None

    cache[case_name] = {"price": price, "ts": time.time()}
    save_cache(cache)
    return price


cases = {
    "Fracture Case": 40,
    "Snakebite Case": 4,
    "Clutch Case": 13,
    "Prisma Case": 5,
    "Prisma 2 Case": 5,
    "Danger Zone Case": 9,
    "Revolver Case": 1,
    "Spectrum Case": 6,
    "Spectrum 2 Case": 6,
    "Horizon Case": 1,
    "CS20 Case": 2,
    "Glove Case": 13,
    "Chroma Case": 20,
    "Chroma 2 Case": 3,
    "Chroma 3 Case": 6,
    "Gamma Case": 7,
    "Gamma 2 Case": 7,
    "Operation Breakout Weapon Case": 29,
    "Operation Phoenix Weapon Case": 16,
    "Falchion Case": 8,
    "Recoil Case": 78,
    "Dreams & Nightmares Case": 12,
    "Kilowatt Case": 9,
    "Revolution Case": 13,
    "Sealed Genesis Terminal": 4,
    "Sealed Dead Hand Terminal": 1
}


def main():
    cache = load_cache()
    total_value = 0.0
    priced_count = 0

    for case, amount in cases.items():
        try:
            price = get_case_price(case, cache)
        except RateLimited:
            print(f"\nHit a 429 on '{case}'. This is an IP-wide rate limit from Steam, "
                  "not something specific to this item.")
            print("Keeping going would only send more requests and likely extend the ban, so stopping now.")
            print(f"Anything already priced is saved in {CACHE_FILE.resolve()} - re-running later")
            print("will reuse those and only fetch what's still missing.")
            break

        if price is not None:
            priced_count += 1
            case_total = price * amount
            total_value += case_total
            print(f"{case}: {amount} x {price:.2f}€ = {case_total:.2f}€")
        else:
            print(f"Could not fetch price for {case}")

        time.sleep(random.uniform(8, 14))

    print(f"\nPriced {priced_count}/{len(cases)} cases.")
    print(f"Total Inventory Value (partial if interrupted): {total_value:.2f}€")


if __name__ == "__main__":
    main()
