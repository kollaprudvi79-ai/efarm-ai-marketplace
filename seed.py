"""Load demo users and listings so the app doesn't start empty.

Run: python seed.py
On a server, the start command runs this only when SEED_DEMO=true (see render.yaml).
It does nothing if the database already has users, so it is safe to run on every start.
"""
import os
import sys

from app import db

USERS = [  # name, phone, role, state, district
    ("Ramesh Reddy", "9000000001", "landowner", "Telangana", "Rangareddy"),
    ("Lakshmi Devi", "9000000002", "farmer", "Andhra Pradesh", "Guntur"),
    ("Suresh Patil", "9000000003", "landowner", "Maharashtra", "Pune"),
    ("Anita Sharma", "9000000004", "farmer", "Karnataka", "Bengaluru Rural"),
    ("Gurpreet Singh", "9000000005", "farmer", "Punjab", "Ludhiana"),
]

LAND = [  # owner idx, title, state, district, village, acres, soil, water, price/acre/yr, min years, desc
    (0, "5 acres fertile land near Chevella", "Telangana", "Rangareddy", "Chevella", 5, "Red loamy",
     "Borewell + drip", 18000, 3, "Flat land, electricity connection, 30 km from Hyderabad. Good for vegetables and fruit."),
    (0, "2 acres with mango trees", "Telangana", "Rangareddy", "Shankarpally", 2, "Red sandy", "Borewell",
     25000, 5, "40 grown mango trees (Banganapalli). Tenant keeps the harvest. Fenced."),
    (2, "10 acres black soil, canal water", "Maharashtra", "Pune", "Baramati", 10, "Black cotton",
     "Canal", 22000, 2, "Suitable for sugarcane, soybean, onion. Road access, storage shed."),
    (2, "1 acre plot for organic farming", "Maharashtra", "Pune", "Mulshi", 1, "Laterite", "Well + rainwater",
     15000, 1, "Never used chemicals. Ideal for a beginner trying organic vegetables."),
]

PLOTS = [  # farmer idx, title, state, district, sqft, fee, crops, includes, desc, slots
    (1, "Family veggie plot near Guntur", "Andhra Pradesh", "Guntur", 600, 2500,
     "Tomato, brinjal, okra, leafy greens", "Seeds, water, daily care, monthly visit",
     "We grow, you visit on weekends and take home the harvest. Photos every week on WhatsApp.", 12),
    (3, "Weekend organic farm, Bengaluru", "Karnataka", "Bengaluru Rural", 400, 3000,
     "Greens, beans, carrots, herbs", "Organic inputs, drip water, farmer support, tools",
     "45 minutes from the city. Kids love it. Harvest boxes delivered twice a month.", 8),
    (4, "Wheat & mustard share, Ludhiana", "Punjab", "Ludhiana", 2000, 1800,
     "Wheat (rabi), mustard", "Everything - you get 60 kg wheat + 8 L mustard oil per season",
     "Own a share of a real Punjab farm season.", 20),
]

PRODUCTS = [  # farmer idx, name, category, unit, price, qty, state, district, organic, desc
    (1, "Guntur red chillies", "spices", "kg", 260, 150, "Andhra Pradesh", "Guntur", 0, "Sun-dried, this season's crop."),
    (1, "Fresh tomatoes", "vegetables", "kg", 30, 300, "Andhra Pradesh", "Guntur", 0, "Picked the same morning."),
    (3, "Organic spinach", "vegetables", "bunch", 25, 120, "Karnataka", "Bengaluru Rural", 1, "Certified organic farm."),
    (3, "Organic carrots", "vegetables", "kg", 70, 80, "Karnataka", "Bengaluru Rural", 1, ""),
    (4, "Sharbati wheat", "grains", "kg", 42, 2000, "Punjab", "Ludhiana", 0, "Stone-ground atta also available."),
    (4, "Cold-pressed mustard oil", "other", "litre", 220, 200, "Punjab", "Ludhiana", 1, "Kachi ghani, from our own mustard."),
    (0, "Banganapalli mangoes", "fruits", "kg", 120, 400, "Telangana", "Rangareddy", 0, "Naturally ripened, no carbide."),
    (2, "Toor dal", "pulses", "kg", 140, 500, "Maharashtra", "Pune", 0, "Unpolished."),
]


def main():
    db.init_db()
    with db.connect() as conn:
        if conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]:
            print("Database already has data; skipping seed.")
            return
        ids = []
        for name, phone, role, state, district in USERS:
            pw_hash, salt = db.hash_password("demo1234")
            cur = conn.execute("INSERT INTO users (name, phone, pw_hash, salt, role, state, district) "
                               "VALUES (?,?,?,?,?,?,?)", (name, phone, pw_hash, salt, role, state, district))
            ids.append(cur.lastrowid)
        for o, *rest in LAND:
            conn.execute("INSERT INTO land (owner_id, title, state, district, village, acres, soil, water, "
                         "price_per_acre_year, min_years, description) VALUES (?,?,?,?,?,?,?,?,?,?,?)", (ids[o], *rest))
        for f, *rest in PLOTS:
            conn.execute("INSERT INTO plots (farmer_id, title, state, district, size_sqft, monthly_fee, crops, "
                         "includes, description, slots) VALUES (?,?,?,?,?,?,?,?,?,?)", (ids[f], *rest))
        for f, *rest in PRODUCTS:
            conn.execute("INSERT INTO products (farmer_id, name, category, unit, price, quantity, state, district, "
                         "organic, description) VALUES (?,?,?,?,?,?,?,?,?,?)", (ids[f], *rest))
    print(f"Seeded {len(USERS)} demo users (password: demo1234), {len(LAND)} land, {len(PLOTS)} plots, "
          f"{len(PRODUCTS)} products.")


if __name__ == "__main__":
    if "--if-enabled" in sys.argv and os.environ.get("SEED_DEMO", "").lower() != "true":
        db.init_db()
        print("SEED_DEMO is not 'true'; skipping demo data.")
    else:
        main()
