"""Seed the perfume database and create demo user."""

import json
import os
from app import create_app
from app.models import db, Perfume, User

os.environ.setdefault("SCRIPT_NAME", "")
app = create_app()

DEMO_EMAIL = os.environ.get("TPS_DEMO_EMAIL", "demo@theperfumeshop.com")
DEMO_NAME = os.environ.get("TPS_DEMO_NAME", "TPS Demo User")
DEMO_PASSWORD = os.environ.get("TPS_DEMO_PASSWORD")

with app.app_context():
    db.create_all()

    # Seed perfumes if empty
    if Perfume.query.count() == 0:
        with open("data/perfumes.json") as f:
            perfumes = json.load(f)
        for p in perfumes:
            db.session.add(Perfume(
                sku=p["sku"],
                brand=p["brand"],
                range_name=p["range"],
                product=p["product"],
                top_notes=p["top_notes"],
                mid_notes=p["mid_notes"],
                base_notes=p["base_notes"],
            ))
        db.session.commit()
        print(f"Seeded {len(perfumes)} perfumes.")
    else:
        print(f"Perfumes already seeded ({Perfume.query.count()}).")

    # Create demo user if missing
    demo = User.query.filter_by(email=DEMO_EMAIL).first()
    if not demo and DEMO_PASSWORD:
        demo = User(email=DEMO_EMAIL, name=DEMO_NAME)
        demo.set_password(DEMO_PASSWORD)
        db.session.add(demo)
        db.session.commit()
        print(f"Created demo user: {DEMO_EMAIL}")
    elif not DEMO_PASSWORD:
        print("Skipping demo user creation. Set TPS_DEMO_PASSWORD to seed a demo account.")
    else:
        print(f"Demo user exists for {DEMO_EMAIL}.")
