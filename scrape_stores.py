#!/usr/bin/env python3
"""
Scrape all 208 TPS store pages and extract structured data (JSON-LD).
Outputs a JSON file with store details ready for import.
"""
import json
import re
import subprocess
import time
import sys

STORE_URLS_FILE = "/tmp/tps_store_urls.txt"
OUTPUT_FILE = "/tmp/tps_stores_data.json"

CURL_HEADERS = [
    "-H", "User-Agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "-H", "Accept: text/html,application/xhtml+xml",
    "-H", "Accept-Encoding: gzip, deflate, br",
    "-H", "Accept-Language: en-GB,en-US;q=0.9,en;q=0.8",
    "-H", "Sec-Fetch-Dest: document",
    "-H", "Sec-Fetch-Mode: navigate",
    "-H", "Referer: https://www.theperfumeshop.com/all-stores",
    "--compressed",
    "-s",
]


def fetch_store_page(path: str) -> str:
    url = f"https://www.theperfumeshop.com{path}"
    result = subprocess.run(
        ["curl", url] + CURL_HEADERS,
        capture_output=True, text=True, timeout=30,
    )
    return result.stdout


def extract_json_ld(html: str) -> dict | None:
    blocks = re.findall(
        r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',
        html, re.DOTALL,
    )
    for block in blocks:
        try:
            data = json.loads(block)
            graph = data.get("@graph", [data])
            for item in graph:
                if item.get("@type") == "LocalBusiness":
                    return item
        except (json.JSONDecodeError, AttributeError):
            continue
    return None


def extract_latlng(html: str) -> tuple[float | None, float | None]:
    m = re.search(r'google\.com/maps/dir//([-\d.]+),([-\d.]+)', html)
    if m:
        return float(m.group(1)), float(m.group(2))
    return None, None


def parse_store(path: str, html: str) -> dict | None:
    ld = extract_json_ld(html)
    if not ld:
        return None

    addr = ld.get("address", {})
    lat, lng = extract_latlng(html)

    # Extract city from the slug (e.g. /store/aberdeen-the-perfume-shop -> Aberdeen)
    slug = path.split("/store/")[-1] if "/store/" in path else ""
    city_from_slug = slug.split("-the-perfume-shop")[0].replace("-", " ").title() if slug else ""

    return {
        "name": ld.get("name", "").strip(),
        "slug": slug,
        "street_address": addr.get("streetAddress", "").strip(),
        "city": addr.get("addressLocality", city_from_slug).strip(),
        "postal_code": addr.get("postalCode", "").strip(),
        "country": addr.get("addressCountry", "United Kingdom").strip(),
        "phone": ld.get("telephone", "").strip(),
        "latitude": lat,
        "longitude": lng,
        "image_url": ld.get("image", [""])[0] if isinstance(ld.get("image"), list) else ld.get("image", ""),
        "url": ld.get("url", f"https://www.theperfumeshop.com{path}"),
        "opening_hours": ld.get("openingHoursSpecification", []),
    }


def main():
    with open(STORE_URLS_FILE) as f:
        paths = [line.strip() for line in f if line.strip()]

    print(f"Scraping {len(paths)} stores...")
    stores = []
    errors = []

    for i, path in enumerate(paths):
        try:
            html = fetch_store_page(path)
            if "Access Denied" in html or len(html) < 1000:
                errors.append((path, "Access denied or empty"))
                print(f"  [{i+1}/{len(paths)}] FAIL: {path}")
                time.sleep(2)  # back off
                continue

            store = parse_store(path, html)
            if store:
                stores.append(store)
                print(f"  [{i+1}/{len(paths)}] OK: {store['name']} - {store['city']} {store['postal_code']}")
            else:
                errors.append((path, "No JSON-LD found"))
                print(f"  [{i+1}/{len(paths)}] NO DATA: {path}")

            # Gentle rate limiting
            if i % 10 == 9:
                time.sleep(1)

        except Exception as e:
            errors.append((path, str(e)))
            print(f"  [{i+1}/{len(paths)}] ERROR: {path} - {e}")

    with open(OUTPUT_FILE, "w") as f:
        json.dump(stores, f, indent=2)

    print(f"\nDone! {len(stores)} stores scraped, {len(errors)} errors.")
    print(f"Output: {OUTPUT_FILE}")
    if errors:
        print(f"\nFailed stores:")
        for path, err in errors:
            print(f"  {path}: {err}")


if __name__ == "__main__":
    main()
