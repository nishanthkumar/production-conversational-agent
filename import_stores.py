#!/usr/bin/env python3
"""
Import scraped TPS store data into ninar.ai's local_businesses table.
Each store becomes a LocalBusiness entry owned by the TPS demo user.
"""
import json
import os
import psycopg2
from datetime import datetime, timezone

DB_URL = os.environ.get("IMPORT_STORES_DB_URL") or os.environ.get("DATABASE_URL")
STORES_FILE = os.environ.get("TPS_STORES_FILE", "/tmp/tps_stores_data.json")
TPS_EMAIL = os.environ.get("TPS_DEMO_EMAIL", "demo@theperfumeshop.com")

# Business fields for local discovery
CATEGORY = "Fragrance Retail"
WEBSITE = "https://www.theperfumeshop.com"
BUSINESS_TYPE = "national"  # national chain


def main():
    if not DB_URL:
        raise SystemExit("Set IMPORT_STORES_DB_URL or DATABASE_URL before running import_stores.py")

    with open(STORES_FILE) as f:
        stores = json.load(f)

    conn = psycopg2.connect(DB_URL)
    cur = conn.cursor()

    # Find or create the TPS demo user
    cur.execute("SELECT id FROM users WHERE email = %s", (TPS_EMAIL,))
    row = cur.fetchone()
    if not row:
        print(f"User {TPS_EMAIL} not found in ninar.ai DB. Creating...")
        cur.execute(
            "INSERT INTO users (email, name, plan, created_at) VALUES (%s, %s, %s, %s) RETURNING id",
            (TPS_EMAIL, "TPS Demo", "business", datetime.now(timezone.utc)),
        )
        row = cur.fetchone()
        conn.commit()
    user_id = row[0]
    print(f"User ID: {user_id}")

    # Check existing TPS businesses for this user
    cur.execute(
        "SELECT name FROM local_businesses WHERE user_id = %s AND is_active = true",
        (user_id,),
    )
    existing = {r[0] for r in cur.fetchall()}
    print(f"Existing businesses: {len(existing)}")

    inserted = 0
    skipped = 0
    now = datetime.now(timezone.utc)

    for store in stores:
        name = store["name"]
        if name in existing:
            skipped += 1
            continue

        # Build service areas from postal code prefix (e.g. AB10 -> AB)
        postal_prefix = store["postal_code"].split(" ")[0][:2] if store["postal_code"] else ""
        service_areas = [store["city"]]
        if postal_prefix:
            service_areas.append(postal_prefix)

        # Store address + location as extra context
        extra_parts = []
        if store["street_address"]:
            extra_parts.append(f"Address: {store['street_address']}")
        if store["postal_code"]:
            extra_parts.append(f"Postcode: {store['postal_code']}")
        if store["phone"]:
            extra_parts.append(f"Phone: {store['phone']}")
        if store["latitude"] and store["longitude"]:
            extra_parts.append(f"Coordinates: {store['latitude']}, {store['longitude']}")
        extra_parts.append(f"Store page: {store['url']}")
        extra_context = "\n".join(extra_parts)

        cur.execute(
            """INSERT INTO local_businesses
               (user_id, name, category, website, business_type,
                primary_city, service_areas, aliases, competitors,
                specialization, extra_context, is_active, created_at, updated_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, true, %s, %s)""",
            (
                user_id,
                name,
                CATEGORY,
                f"{WEBSITE}/store/{store['slug']}",
                BUSINESS_TYPE,
                store["city"],
                json.dumps(service_areas),
                json.dumps([]),  # aliases
                json.dumps([]),  # competitors — can be set later
                "Perfume & Fragrance",
                extra_context,
                now,
                now,
            ),
        )
        inserted += 1

    conn.commit()
    cur.close()
    conn.close()

    print(f"\nDone! Inserted: {inserted}, Skipped (already exists): {skipped}")
    print(f"Total TPS stores in local discovery: {inserted + skipped + len(existing)}")


if __name__ == "__main__":
    main()
