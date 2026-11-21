"""eFarm API server: land leasing, shared farming, a farmer-to-buyer market, and AI help."""
from pathlib import Path
from typing import Literal, Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import ai, db

app = FastAPI(title="eFarm")
STATIC = Path(__file__).resolve().parent.parent / "static"


@app.on_event("startup")
def _startup():
    db.init_db()


@app.get("/api/health")
def health():
    with db.connect() as conn:
        conn.execute("SELECT 1").fetchone()
    return {"ok": True, "database": "postgres" if db.USE_PG else "sqlite"}


# ------------------------------------------------------------------ auth

def current_user(authorization: str = Header(default="")) -> dict:
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(401, "Please log in first")
    with db.connect() as conn:
        row = conn.execute("SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ?",
                           (token,)).fetchone()
    if not row:
        raise HTTPException(401, "Session expired, please log in again")
    return dict(row)


def public_user(u: dict) -> dict:
    return {k: u[k] for k in ("id", "name", "phone", "role", "state", "district")}


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    phone: str = Field(pattern=r"^\+?[0-9]{10,13}$")
    password: str = Field(min_length=6, max_length=128)
    role: Literal["landowner", "farmer", "buyer", "member"] = "member"
    state: str = ""
    district: str = ""


class LoginIn(BaseModel):
    phone: str
    password: str


@app.post("/api/auth/register")
def register(body: RegisterIn):
    pw_hash, salt = db.hash_password(body.password)
    with db.connect() as conn:
        if conn.execute("SELECT 1 FROM users WHERE phone = ?", (body.phone,)).fetchone():
            raise HTTPException(400, "This phone number is already registered. Please log in.")
        cur = conn.execute(
            "INSERT INTO users (name, phone, pw_hash, salt, role, state, district) VALUES (?,?,?,?,?,?,?)",
            (body.name.strip(), body.phone, pw_hash, salt, body.role, body.state.strip(), body.district.strip()))
        token = db.new_session(conn, cur.lastrowid)
        user = dict(conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone())
    return {"token": token, "user": public_user(user)}


@app.post("/api/auth/login")
def login(body: LoginIn):
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE phone = ?", (body.phone,)).fetchone()
        if not row or not db.verify_password(body.password, row["pw_hash"], row["salt"]):
            raise HTTPException(401, "Wrong phone number or password")
        token = db.new_session(conn, row["id"])
    return {"token": token, "user": public_user(dict(row))}


@app.post("/api/auth/logout")
def logout(authorization: str = Header(default="")):
    with db.connect() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (authorization.removeprefix("Bearer ").strip(),))
    return {"ok": True}


@app.get("/api/me")
def me(user=Depends(current_user)):
    return public_user(user)


# ------------------------------------------------------------------ land for lease

class LandIn(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    state: str = Field(min_length=2)
    district: str = Field(min_length=2)
    village: str = ""
    acres: float = Field(gt=0, le=10000)
    soil: str = ""
    water: str = ""
    price_per_acre_year: int = Field(gt=0)
    min_years: int = Field(default=1, ge=1, le=30)
    description: str = Field(default="", max_length=2000)


@app.get("/api/land")
def list_land(state: str = "", district: str = "", q: str = "", max_price: Optional[int] = None,
              min_acres: Optional[float] = None, water: str = ""):
    with db.connect() as conn:
        return db.search_land(conn, state or None, district or None, q or None, max_price, min_acres, water or None)


@app.get("/api/land/{land_id}")
def get_land(land_id: int):
    with db.connect() as conn:
        row = conn.execute("SELECT l.*, u.name AS owner_name FROM land l JOIN users u ON u.id = l.owner_id "
                           "WHERE l.id = ?", (land_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Listing not found")
    return dict(row)


@app.post("/api/land")
def create_land(body: LandIn, user=Depends(current_user)):
    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO land (owner_id, title, state, district, village, acres, soil, water, "
            "price_per_acre_year, min_years, description) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (user["id"], body.title, body.state, body.district, body.village, body.acres, body.soil,
             body.water, body.price_per_acre_year, body.min_years, body.description))
    return {"id": cur.lastrowid}


# ------------------------------------------------------------------ shared farming plots

class PlotIn(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    state: str = Field(min_length=2)
    district: str = Field(min_length=2)
    size_sqft: int = Field(gt=0)
    monthly_fee: int = Field(gt=0)
    crops: str = ""
    includes: str = ""
    description: str = Field(default="", max_length=2000)
    slots: int = Field(default=1, ge=1, le=500)


@app.get("/api/plots")
def list_plots(state: str = "", district: str = "", q: str = "", max_fee: Optional[int] = None):
    with db.connect() as conn:
        return db.search_plots(conn, state or None, district or None, q or None, max_fee)


@app.post("/api/plots")
def create_plot(body: PlotIn, user=Depends(current_user)):
    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO plots (farmer_id, title, state, district, size_sqft, monthly_fee, crops, includes, "
            "description, slots) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (user["id"], body.title, body.state, body.district, body.size_sqft, body.monthly_fee, body.crops,
             body.includes, body.description, body.slots))
    return {"id": cur.lastrowid}


# ------------------------------------------------------------------ produce market

CATEGORIES = ("vegetables", "fruits", "grains", "pulses", "dairy", "spices", "other")


class ProductIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    category: Literal["vegetables", "fruits", "grains", "pulses", "dairy", "spices", "other"]
    unit: str = "kg"
    price: int = Field(gt=0)
    quantity: float = Field(gt=0)
    state: str = Field(min_length=2)
    district: str = Field(min_length=2)
    organic: bool = False
    description: str = Field(default="", max_length=2000)


@app.get("/api/products")
def list_products(q: str = "", category: str = "", state: str = "", organic: bool = False,
                  max_price: Optional[int] = None):
    with db.connect() as conn:
        return db.search_products(conn, q or None, category or None, state or None, organic, max_price)


@app.post("/api/products")
def create_product(body: ProductIn, user=Depends(current_user)):
    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO products (farmer_id, name, category, unit, price, quantity, state, district, organic, "
            "description) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (user["id"], body.name, body.category, body.unit, body.price, body.quantity, body.state,
             body.district, int(body.organic), body.description))
    return {"id": cur.lastrowid}


# ------------------------------------------------------------------ enquiries (lease / plot requests)

class EnquiryIn(BaseModel):
    kind: Literal["land", "plot"]
    item_id: int
    message: str = Field(min_length=5, max_length=2000)


def _item_owner(conn, kind: str, item_id: int) -> tuple[dict, int]:
    if kind == "land":
        row = conn.execute("SELECT * FROM land WHERE id = ?", (item_id,)).fetchone()
        return (dict(row), row["owner_id"]) if row else (None, None)
    row = conn.execute("SELECT * FROM plots WHERE id = ?", (item_id,)).fetchone()
    return (dict(row), row["farmer_id"]) if row else (None, None)


@app.post("/api/enquiries")
def create_enquiry(body: EnquiryIn, user=Depends(current_user)):
    with db.connect() as conn:
        item, owner_id = _item_owner(conn, body.kind, body.item_id)
        if not item:
            raise HTTPException(404, "Listing not found")
        if owner_id == user["id"]:
            raise HTTPException(400, "This is your own listing")
        cur = conn.execute("INSERT INTO enquiries (kind, item_id, from_user, to_user, message) VALUES (?,?,?,?,?)",
                           (body.kind, body.item_id, user["id"], owner_id, body.message))
    return {"id": cur.lastrowid}


ENQ_SELECT = """
SELECT e.*, f.name AS from_name, f.phone AS from_phone, t.name AS to_name, t.phone AS to_phone,
       COALESCE(l.title, p.title) AS item_title
FROM enquiries e
JOIN users f ON f.id = e.from_user JOIN users t ON t.id = e.to_user
LEFT JOIN land l ON e.kind = 'land' AND l.id = e.item_id
LEFT JOIN plots p ON e.kind = 'plot' AND p.id = e.item_id
"""


def _hide_phones(e: dict) -> dict:
    # Phone numbers are shared only after the owner accepts the enquiry.
    if e["status"] != "accepted":
        e["from_phone"] = e["to_phone"] = None
    return e


@app.get("/api/enquiries")
def my_enquiries(user=Depends(current_user)):
    with db.connect() as conn:
        incoming = db.rows(conn.execute(ENQ_SELECT + " WHERE e.to_user = ? ORDER BY e.id DESC", (user["id"],)))
        outgoing = db.rows(conn.execute(ENQ_SELECT + " WHERE e.from_user = ? ORDER BY e.id DESC", (user["id"],)))
    return {"incoming": [_hide_phones(e) for e in incoming], "outgoing": [_hide_phones(e) for e in outgoing]}


class StatusIn(BaseModel):
    status: str


@app.post("/api/enquiries/{enq_id}/status")
def set_enquiry_status(enq_id: int, body: StatusIn, user=Depends(current_user)):
    if body.status not in ("accepted", "declined"):
        raise HTTPException(400, "Status must be accepted or declined")
    with db.connect() as conn:
        e = conn.execute("SELECT * FROM enquiries WHERE id = ?", (enq_id,)).fetchone()
        if not e or e["to_user"] != user["id"]:
            raise HTTPException(404, "Enquiry not found")
        conn.execute("UPDATE enquiries SET status = ? WHERE id = ?", (body.status, enq_id))
    return {"ok": True}


class LeaseIn(BaseModel):
    terms: str = Field(default="", max_length=3000)


@app.post("/api/enquiries/{enq_id}/lease")
def generate_lease(enq_id: int, body: LeaseIn, user=Depends(current_user)):
    with db.connect() as conn:
        e = conn.execute("SELECT * FROM enquiries WHERE id = ?", (enq_id,)).fetchone()
        if not e or user["id"] not in (e["from_user"], e["to_user"]):
            raise HTTPException(404, "Enquiry not found")
        if e["kind"] != "land":
            raise HTTPException(400, "Lease drafts are for land enquiries")
        if e["status"] != "accepted":
            raise HTTPException(400, "The landowner must accept the enquiry first")
        land = dict(conn.execute("SELECT * FROM land WHERE id = ?", (e["item_id"],)).fetchone())
        owner = dict(conn.execute("SELECT * FROM users WHERE id = ?", (e["to_user"],)).fetchone())
        tenant = dict(conn.execute("SELECT * FROM users WHERE id = ?", (e["from_user"],)).fetchone())
    terms = f"Tenant's enquiry: {e['message']}\nAdditional terms: {body.terms or 'none'}"
    try:
        draft = ai.draft_lease(land, owner, tenant, terms)
    except ai.AIError as err:
        raise HTTPException(503, str(err))
    with db.connect() as conn:
        conn.execute("UPDATE enquiries SET lease_draft = ? WHERE id = ?", (draft, enq_id))
    return {"draft": draft}


# ------------------------------------------------------------------ orders

class OrderIn(BaseModel):
    product_id: int
    qty: float = Field(gt=0)
    address: str = Field(min_length=5, max_length=500)


@app.post("/api/orders")
def place_order(body: OrderIn, user=Depends(current_user)):
    with db.connect() as conn:
        p = conn.execute("SELECT * FROM products WHERE id = ?", (body.product_id,)).fetchone()
        if not p:
            raise HTTPException(404, "Product not found")
        if p["farmer_id"] == user["id"]:
            raise HTTPException(400, "You can't order your own product")
        if body.qty > p["quantity"]:
            raise HTTPException(400, f"Only {p['quantity']:g} {p['unit']} available")
        total = round(body.qty * p["price"])
        conn.execute("UPDATE products SET quantity = quantity - ? WHERE id = ?", (body.qty, p["id"]))
        cur = conn.execute("INSERT INTO orders (product_id, buyer_id, farmer_id, qty, total, address) "
                           "VALUES (?,?,?,?,?,?)", (p["id"], user["id"], p["farmer_id"], body.qty, total, body.address))
    return {"id": cur.lastrowid, "total": total}


ORDER_SELECT = """
SELECT o.*, p.name AS product_name, p.unit, b.name AS buyer_name, b.phone AS buyer_phone,
       f.name AS farmer_name, f.phone AS farmer_phone
FROM orders o JOIN products p ON p.id = o.product_id
JOIN users b ON b.id = o.buyer_id JOIN users f ON f.id = o.farmer_id
"""


@app.get("/api/orders")
def my_orders(user=Depends(current_user)):
    with db.connect() as conn:
        bought = db.rows(conn.execute(ORDER_SELECT + " WHERE o.buyer_id = ? ORDER BY o.id DESC", (user["id"],)))
        sold = db.rows(conn.execute(ORDER_SELECT + " WHERE o.farmer_id = ? ORDER BY o.id DESC", (user["id"],)))
    return {"bought": bought, "sold": sold}


ORDER_FLOW = {"confirmed": ("placed",), "delivered": ("confirmed",), "cancelled": ("placed", "confirmed")}


@app.post("/api/orders/{order_id}/status")
def set_order_status(order_id: int, body: StatusIn, user=Depends(current_user)):
    with db.connect() as conn:
        o = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not o or user["id"] not in (o["buyer_id"], o["farmer_id"]):
            raise HTTPException(404, "Order not found")
        if body.status not in ORDER_FLOW or o["status"] not in ORDER_FLOW[body.status]:
            raise HTTPException(400, f"Can't change a {o['status']} order to {body.status}")
        if body.status in ("confirmed", "delivered") and user["id"] != o["farmer_id"]:
            raise HTTPException(403, "Only the farmer can update delivery")
        conn.execute("UPDATE orders SET status = ? WHERE id = ?", (body.status, order_id))
        if body.status == "cancelled":
            conn.execute("UPDATE products SET quantity = quantity + ? WHERE id = ?", (o["qty"], o["product_id"]))
    return {"ok": True}


# ------------------------------------------------------------------ my listings

@app.get("/api/my/listings")
def my_listings(user=Depends(current_user)):
    with db.connect() as conn:
        return {
            "land": db.rows(conn.execute("SELECT * FROM land WHERE owner_id = ? ORDER BY id DESC", (user["id"],))),
            "plots": db.rows(conn.execute("SELECT * FROM plots WHERE farmer_id = ? ORDER BY id DESC", (user["id"],))),
            "products": db.rows(conn.execute("SELECT * FROM products WHERE farmer_id = ? ORDER BY id DESC",
                                             (user["id"],))),
        }


# ------------------------------------------------------------------ AI

@app.get("/api/ai/status")
def ai_status():
    return {"enabled": ai.configured()}


class ChatMsg(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatIn(BaseModel):
    messages: list[ChatMsg] = Field(min_length=1, max_length=40)


@app.post("/api/ai/chat")
def ai_chat(body: ChatIn, authorization: str = Header(default="")):
    if body.messages[-1].role != "user":
        raise HTTPException(400, "Last message must be from the user")
    context = ""
    try:
        u = current_user(authorization)
        context = (f"The user is {u['name']}, a {u['role']} from "
                   f"{u['district'] or 'an unknown district'}, {u['state'] or 'India'}.")
    except HTTPException:
        pass  # the assistant works for guests too
    try:
        reply = ai.coach_chat([m.model_dump() for m in body.messages], context)
    except ai.AIError as err:
        raise HTTPException(503, str(err))
    return {"reply": reply}


class PriceIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    unit: str = "kg"
    state: str = ""
    organic: bool = False
    notes: str = Field(default="", max_length=500)


@app.post("/api/ai/price")
def ai_price(body: PriceIn, user=Depends(current_user)):
    try:
        return ai.suggest_price(body.name, body.unit, body.state, body.organic, body.notes)
    except ai.AIError as err:
        raise HTTPException(503, str(err))


# ------------------------------------------------------------------ frontend

app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")
