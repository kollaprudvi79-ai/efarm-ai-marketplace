# eFarm 🌾

**Farm without owning land. Sell without middlemen.**

eFarm is a marketplace that connects landowners, farmers and people who love farming, with an AI farming assistant built in.

| Feature | What it does |
|---|---|
| 🗺️ **Land leasing** | Landowners list idle farmland. Anyone can browse by state, soil, water and price and send an enquiry. When the owner accepts, both sides see each other's phone numbers and can generate an AI-drafted lease agreement. |
| 🌱 **Shared farming** | Farmers offer small plots for a monthly fee. The farmer does the daily work; city members visit and take the harvest home. |
| 🧺 **Farmer's market** | Farmers sell produce directly to buyers (cash or UPI on delivery). Orders go placed → confirmed → delivered, and stock is tracked. |
| 💬 **Krishi Mitra AI** | A farming assistant that answers in the user's language (English, Hindi, Telugu, Tamil…). It suggests crops by soil, season and state, diagnoses pests, searches live eFarm listings ("find me land under ₹20k with a borewell"), and uses web search for things that change, like mandi prices and government schemes. |
| ✨ **AI helpers** | Lease agreement drafting and fair-price suggestions for produce listings. |

## Run it

```bash
pip install -r requirements.txt
```

```bash
python seed.py
```

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

```bash
uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000. Running `seed.py` loads demo data. Demo login: phone `9000000001` (landowner) or `9000000002` (farmer), password `demo1234`.

The marketplace works without an API key. The AI features show a "not configured" message until `ANTHROPIC_API_KEY` is set.

## Deploy on Render (one click)

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/kollaprudvi79-ai/Taskpilot.ai/tree/efarm)

`render.yaml` is a Render Blueprint. It creates the web app and a Postgres database and connects them.

1. Click the button above and sign in to Render with GitHub. Or open the Render dashboard, click **New → Blueprint**, and pick this repository and branch.
3. When asked, paste your **ANTHROPIC_API_KEY** (create one at https://console.anthropic.com). It's stored in Render, not in git. You can leave it empty and add it later; everything except the AI features works without it.
4. Click **Apply**. In a few minutes you get a live `https://efarm-xxxx.onrender.com` link.

**Notes:**
- `SEED_DEMO=true` loads demo accounts and listings on the first start. Before real users arrive, set it to `false` in Render → efarm → Environment. Otherwise anyone can log in with the demo password.
- Free tier limits: the web app sleeps after about 15 minutes idle, so the first visit after that takes 30–60 seconds. Render's free Postgres databases expire after a limited time; check Render's current free-tier terms. Upgrade the database to a paid plan before launch so data is kept.
- Local development needs no setup: without `DATABASE_URL`, the app uses a SQLite file (`efarm.db`).

## How it's built

- `app/main.py`: FastAPI REST API (auth, land, plots, products, enquiries, orders, AI endpoints)
- `app/db.py`: schema and search queries, shared by the API and the AI agent's tools. Uses Postgres when `DATABASE_URL` is set, otherwise SQLite
- `app/ai.py`: Claude integration
  - **Krishi Mitra agent**: a tool-use loop with `search_land`, `search_plots` and `search_products` (strict schemas, querying the real database) plus server-side web search
  - **Lease drafting**: produces a plain-language agreement with a disclaimer that it must be reviewed by a local lawyer
  - **Price suggestion**: returns structured output validated with Pydantic
  - Uses `claude-opus-5-5` with adaptive thinking and server-side refusal fallback. Change the model with `EFARM_MODEL`.
- `static/`: a mobile-first single-page frontend with no build step

## Roadmap to a real business

1. **Launch in one district.** Onboard 20–30 landowners and farmers in person, since marketplaces need both sides.
2. **Trust:** verify land records (e.g. Dharani / Bhoomi / 7-12 extracts), KYC through Aadhaar or DigiLocker, ratings and reviews.
3. **Payments:** UPI via Razorpay or Cashfree, with escrow for lease deposits. Platform fee: 5–10% on produce, 1 month's commission on leases.
4. **Voice and vernacular:** WhatsApp bot and voice input for Krishi Mitra (many farmers prefer voice to typing).
5. **Photo diagnosis:** upload a leaf photo for a pest or disease diagnosis.
6. **Legal:** state-specific lease templates (tenancy laws differ by state; Model Agricultural Land Leasing Act 2016), and stamp-paper and registration guidance.
7. **Production hardening:** OTP login, image uploads, rate limiting, admin moderation.
