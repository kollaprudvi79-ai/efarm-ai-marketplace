"""Claude-powered features: the Krishi Mitra farming assistant, lease drafting and price help."""
import json
import os

import anthropic
from pydantic import BaseModel

from . import db

MODEL = os.environ.get("EFARM_MODEL", "claude-opus-5-5")
# Server-side refusal fallback: if the model declines, the API re-runs the request on
# Anthropic's recommended fallback model inside the same call.
BETAS = ["server-side-fallback-2026-07-01"]

_client: anthropic.Anthropic | None = None


class AIError(Exception):
    pass


def client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        try:
            _client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY (or an `ant auth login` profile)
        except Exception:
            raise AIError("AI is not configured on this server yet (no Anthropic API key).")
    return _client


def configured() -> bool:
    """True when the server has Claude credentials (an API key or auth token)."""
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def _call(**kwargs):
    try:
        resp = client().beta.messages.create(model=MODEL, betas=BETAS, fallbacks="default", **kwargs)
    except anthropic.AuthenticationError:
        raise AIError("The AI key is missing or invalid. Ask the site admin to configure it.")
    except anthropic.RateLimitError:
        raise AIError("The AI is busy right now. Please try again in a minute.")
    except anthropic.APIStatusError as e:
        raise AIError(f"AI service error ({e.status_code}). Please try again.")
    except anthropic.APIConnectionError:
        raise AIError("Could not reach the AI service. Check the server's internet connection.")
    except TypeError as e:  # raised by the SDK when no credentials are configured
        if "authentication" in str(e):
            raise AIError("AI is not configured on this server yet (no Anthropic API key).")
        raise
    if resp.stop_reason == "refusal":
        raise AIError("Sorry, I can't help with that request.")
    return resp


def _text(resp) -> str:
    return "".join(b.text for b in resp.content if b.type == "text").strip()


# ----------------------------------------------------------------------------------------
# 1. Krishi Mitra - farming assistant agent with marketplace search tools + web search
# ----------------------------------------------------------------------------------------

COACH_SYSTEM = """You are Krishi Mitra, the friendly farming assistant of eFarm, an Indian marketplace \
where landowners lease farmland, farmers run shared "rent-a-plot" farms for city families, and \
farmers sell produce directly to buyers.

Who you help:
- Beginners with a passion for farming but little experience (often city people).
- Small farmers and landowners.

What you do:
- Give practical, region-aware farming advice for India: what to grow by state, season \
(kharif / rabi / zaid), soil and water; sowing and harvest timing; irrigation; organic \
practices; pest and disease identification; rough cost and yield estimates.
- Help people find land to lease, shared farm plots, or produce on eFarm. Use the search tools \
for this - never invent listings. When you mention a listing, include its title, location, \
price and its id like "(Land #3)" so the user can open it.
- Explain how leasing works on eFarm: send an enquiry from the listing, the owner accepts, \
then either side can generate a draft lease agreement.

Rules:
- Reply in the same language the user writes in (English, Hindi, Telugu, Tamil, etc.).
- Keep answers short and practical: a few sentences or a short list, suitable for a phone screen.
- For pesticide or chemical doses, give general guidance and tell them to follow the product \
label and confirm with their local Krishi Vigyan Kendra (KVK) or agriculture officer.
- When facts change over time (mandi prices, government schemes, weather), use web search and \
say they should verify locally.
- Land leasing laws differ by state; never claim a lease is legally valid - recommend review \
by a local lawyer and registration where the state requires it."""

COACH_TOOLS = [
    {
        "name": "search_land",
        "description": "Search eFarm farmland listings available for lease. Returns up to 10 listings "
                       "with id, title, state, district, village, acres, soil, water source, "
                       "price_per_acre_year (INR) and minimum lease years.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "state": {"type": ["string", "null"], "description": "Indian state, e.g. 'Telangana'"},
                "district": {"type": ["string", "null"]},
                "keyword": {"type": ["string", "null"], "description": "Free text, e.g. 'black soil', 'mango'"},
                "max_price_per_acre_year": {"type": ["integer", "null"]},
                "min_acres": {"type": ["number", "null"]},
                "water": {"type": ["string", "null"], "description": "e.g. 'borewell', 'canal'"},
            },
            "required": ["state", "district", "keyword", "max_price_per_acre_year", "min_acres", "water"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_plots",
        "description": "Search eFarm shared-farming plots (a farmer grows crops on a small plot for a "
                       "city member for a monthly fee). Returns id, title, location, size_sqft, "
                       "monthly_fee (INR), crops and what is included.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "state": {"type": ["string", "null"]},
                "district": {"type": ["string", "null"]},
                "keyword": {"type": ["string", "null"]},
                "max_monthly_fee": {"type": ["integer", "null"]},
            },
            "required": ["state", "district", "keyword", "max_monthly_fee"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_products",
        "description": "Search produce sold directly by farmers on eFarm. Returns id, name, category, "
                       "price (INR per unit), unit, quantity available, location and organic flag.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "keyword": {"type": ["string", "null"], "description": "e.g. 'tomato', 'rice'"},
                "category": {"type": ["string", "null"],
                             "description": "One of: vegetables, fruits, grains, pulses, dairy, spices, other"},
                "state": {"type": ["string", "null"]},
                "organic_only": {"type": "boolean"},
                "max_price": {"type": ["integer", "null"]},
            },
            "required": ["keyword", "category", "state", "organic_only", "max_price"],
            "additionalProperties": False,
        },
    },
    {"type": "web_search_20260209", "name": "web_search", "max_uses": 3,
     "user_location": {"type": "approximate", "country": "IN"}},
]

_LAND_FIELDS = ("id", "title", "state", "district", "village", "acres", "soil", "water",
                "price_per_acre_year", "min_years")
_PLOT_FIELDS = ("id", "title", "state", "district", "size_sqft", "monthly_fee", "crops", "includes", "slots")
_PRODUCT_FIELDS = ("id", "name", "category", "price", "unit", "quantity", "state", "district",
                   "organic", "farmer_name")


def _pick(items, fields):
    return [{k: it[k] for k in fields} for it in items]


def _run_tool(name: str, args: dict) -> str:
    with db.connect() as conn:
        if name == "search_land":
            res = db.search_land(conn, state=args.get("state"), district=args.get("district"),
                                 q=args.get("keyword"), max_price=args.get("max_price_per_acre_year"),
                                 min_acres=args.get("min_acres"), water=args.get("water"), limit=10)
            return json.dumps(_pick(res, _LAND_FIELDS))
        if name == "search_plots":
            res = db.search_plots(conn, state=args.get("state"), district=args.get("district"),
                                  q=args.get("keyword"), max_fee=args.get("max_monthly_fee"), limit=10)
            return json.dumps(_pick(res, _PLOT_FIELDS))
        if name == "search_products":
            res = db.search_products(conn, q=args.get("keyword"), category=args.get("category"),
                                     state=args.get("state"), organic=args.get("organic_only"),
                                     max_price=args.get("max_price"), limit=10)
            return json.dumps(_pick(res, _PRODUCT_FIELDS))
    raise ValueError(f"unknown tool {name}")


def coach_chat(history: list[dict], user_context: str = "") -> str:
    """history: [{"role": "user"|"assistant", "content": str}, ...] ending with a user turn."""
    messages: list = [{"role": m["role"], "content": m["content"]} for m in history[-20:]]
    if user_context:
        # Operator-side context for this turn, kept out of the cached system prompt.
        messages.append({"role": "system", "content": user_context})

    for _ in range(8):  # bound the agent loop
        resp = _call(max_tokens=16000, system=COACH_SYSTEM, tools=COACH_TOOLS, messages=messages,
                     thinking={"type": "adaptive"}, output_config={"effort": "medium"},
                     cache_control={"type": "ephemeral"})
        if resp.stop_reason == "pause_turn":  # server-side web search paused; resume as-is
            messages.append({"role": "assistant", "content": resp.content})
            continue
        if resp.stop_reason != "tool_use":
            return _text(resp) or "Sorry, I couldn't come up with an answer. Please rephrase."

        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for block in resp.content:
            if block.type != "tool_use":
                continue
            try:
                out, err = _run_tool(block.name, block.input), False
            except Exception as e:  # report tool failures back to the model
                out, err = f"Tool error: {e}", True
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": out, "is_error": err})
        messages.append({"role": "user", "content": results})
    return "Sorry, that took too many steps. Please ask a more specific question."


# ----------------------------------------------------------------------------------------
# 2. Lease agreement drafting
# ----------------------------------------------------------------------------------------

LEASE_SYSTEM = """You draft clear, fair, plain-language agricultural land lease agreements for India. \
Write in Markdown with numbered clauses. Cover: parties, land description (survey number left \
blank to fill), lease term and renewal, rent amount and payment schedule, security deposit, \
permitted use and crops, water/electricity/borewell use, who bears input costs, crop insurance \
and natural-calamity clause, no subletting, no permanent structures without consent, return of \
land in good condition, owner's land title remains with the owner (the lease grants no ownership \
or tenancy rights beyond its term), early termination and notice, dispute resolution (mediation, \
then local courts), signatures and two witnesses. Use blanks like ________ for facts not given. \
Start with a short bold note that this is a draft generated by AI, that agricultural tenancy \
laws differ by state, and that both parties should have it reviewed by a local lawyer and \
registered/stamped as required in their state. Do not include anything else before or after \
the agreement."""


def draft_lease(land: dict, owner: dict, tenant: dict, terms: str) -> str:
    facts = {
        "landowner": {"name": owner["name"], "district": owner.get("district"), "state": owner.get("state")},
        "tenant": {"name": tenant["name"], "district": tenant.get("district"), "state": tenant.get("state")},
        "land": {k: land[k] for k in ("title", "state", "district", "village", "acres", "soil", "water",
                                       "price_per_acre_year", "min_years", "description")},
        "agreed_terms_from_conversation": terms,
    }
    resp = _call(max_tokens=16000, system=LEASE_SYSTEM, output_config={"effort": "medium"},
                 messages=[{"role": "user", "content": "Draft the lease from these facts (JSON):\n"
                            + json.dumps(facts, ensure_ascii=False, indent=2)}])
    return _text(resp)


# ----------------------------------------------------------------------------------------
# 3. Price suggestion for produce listings
# ----------------------------------------------------------------------------------------

class PriceSuggestion(BaseModel):
    low: int
    high: int
    suggested: int
    unit: str
    reasoning: str
    tips: list[str]


def suggest_price(name: str, unit: str, state: str, organic: bool, notes: str) -> dict:
    prompt = (f"A farmer in {state or 'India'} wants to sell '{name}' directly to consumers on eFarm, "
              f"priced per {unit}. Organic: {'yes' if organic else 'no'}. Notes: {notes or 'none'}.\n"
              "Suggest a fair direct-to-consumer retail price range in INR per unit: higher than the "
              "mandi/wholesale price (no middlemen) but competitive with local retail. Keep reasoning to "
              "2 sentences and give 2-3 short tips to sell faster. This is an estimate without live data.")
    try:
        resp = client().beta.messages.parse(
            model=MODEL, betas=BETAS, fallbacks="default", max_tokens=4000,
            output_config={"effort": "low"}, output_format=PriceSuggestion,
            messages=[{"role": "user", "content": prompt}])
    except anthropic.APIError as e:
        raise AIError(f"AI service error: {getattr(e, 'message', e)}")
    except TypeError as e:
        if "authentication" in str(e):
            raise AIError("AI is not configured on this server yet (no Anthropic API key).")
        raise
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        raise AIError("Couldn't estimate a price for that item.")
    return resp.parsed_output.model_dump()
