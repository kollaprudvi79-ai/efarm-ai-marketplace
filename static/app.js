// eFarm single-page frontend (no build step).
"use strict";

const STATES = ["Andhra Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana",
  "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Odisha",
  "Punjab", "Rajasthan", "Tamil Nadu", "Telangana", "Uttar Pradesh", "Uttarakhand", "West Bengal"];
const CATEGORIES = ["vegetables", "fruits", "grains", "pulses", "dairy", "spices", "other"];

const state = {
  token: load("efarm_token"),
  user: load("efarm_user", true),
  chat: load("efarm_chat", true) || [],
  aiEnabled: true, // replaced by /api/ai/status at startup
};

// ---------------------------------------------------------------- utils
function load(key, json) {
  try { const v = localStorage.getItem(key); return json ? JSON.parse(v) : v; } catch { return null; }
}
function save(key, val) {
  try { val == null ? localStorage.removeItem(key) : localStorage.setItem(key, typeof val === "string" ? val : JSON.stringify(val)); } catch {}
}
const $ = (sel, root = document) => root.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const acres = (n) => `${n} acre${n == 1 ? "" : "s"}`;
const rupees = (n) => "₹" + Number(n).toLocaleString("en-IN");
const opts = (list, sel = "") => list.map((x) => `<option ${x === sel ? "selected" : ""}>${esc(x)}</option>`).join("");

function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.classList.remove("hidden");
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.add("hidden"), 3200);
}
function openModal(html) { $("#modalBody").innerHTML = html; $("#modal").classList.remove("hidden"); }
function closeModal() { $("#modal").classList.add("hidden"); }
$("#modal").addEventListener("click", (e) => { if (e.target.id === "modal") closeModal(); });

async function api(path, { method = "GET", body } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (state.token) headers.Authorization = "Bearer " + state.token;
  const res = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  let data = null;
  try { data = await res.json(); } catch {}
  if (res.status === 401 && state.token && path !== "/api/auth/login") { setSession(null, null); }
  if (!res.ok) {
    let msg = data?.detail || `Something went wrong (${res.status})`;
    if (Array.isArray(msg)) msg = msg.map((d) => `${d.loc?.slice(-1)[0]}: ${d.msg}`).join("; ");
    throw new Error(msg);
  }
  return data;
}

function formData(form) {
  const out = {};
  for (const el of form.elements) {
    if (!el.name) continue;
    if (el.type === "checkbox") out[el.name] = el.checked;
    else if (el.type === "number") out[el.name] = el.value === "" ? null : Number(el.value);
    else out[el.name] = el.value.trim();
  }
  return out;
}

async function withBusy(btn, fn) {
  const label = btn.innerHTML; btn.disabled = true; btn.innerHTML = "Please wait…";
  try { await fn(); } catch (e) { toast(e.message); } finally { btn.disabled = false; btn.innerHTML = label; }
}

// Minimal, safe Markdown -> HTML (escape first, then format).
function md(src) {
  const lines = esc(src).split("\n");
  let html = "", list = null;
  const inline = (s) => s
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*(?!\s)(.+?)\*/g, "$1<em>$2</em>")
    .replace(/`(.+?)`/g, "<code>$1</code>")
    .replace(/\((Land|Plot|Product) #(\d+)\)/g, (m, k, id) =>
      `(<a href="#/${k === "Land" ? "land" : k === "Plot" ? "plots" : "market"}/${id}">${k} #${id}</a>)`);
  const close = () => { if (list) { html += `</${list}>`; list = null; } };
  for (const raw of lines) {
    const line = raw.trimEnd();
    let m;
    if ((m = line.match(/^(#{1,4})\s+(.*)/))) { close(); const n = Math.min(m[1].length + 1, 4); html += `<h${n}>${inline(m[2])}</h${n}>`; }
    else if ((m = line.match(/^\s*[-*•]\s+(.*)/))) { if (list !== "ul") { close(); html += "<ul>"; list = "ul"; } html += `<li>${inline(m[1])}</li>`; }
    else if ((m = line.match(/^\s*\d+[.)]\s+(.*)/))) { if (list !== "ol") { close(); html += "<ol>"; list = "ol"; } html += `<li>${inline(m[1])}</li>`; }
    else if (/^-{3,}$/.test(line.trim())) { close(); html += "<hr>"; }
    else if (!line.trim()) { close(); }
    else { close(); html += `<p>${inline(line)}</p>`; }
  }
  close();
  return html;
}

// ---------------------------------------------------------------- session
function setSession(token, user) {
  state.token = token; state.user = user;
  save("efarm_token", token); save("efarm_user", user);
  renderAccountBtn();
}
function renderAccountBtn() {
  const b = $("#accountBtn");
  b.textContent = state.user ? `👤 ${state.user.name.split(" ")[0]}` : "Log in";
  b.href = state.user ? "#/dashboard" : "#/account";
}
function requireLogin(next) {
  if (state.user) return true;
  save("efarm_next", next || location.hash);
  location.hash = "#/account";
  toast("Please log in or create a free account first");
  return false;
}

// ---------------------------------------------------------------- views
const view = $("#view");

function renderHome() {
  view.innerHTML = `
    <section class="hero">
      <h1>Farm without owning land.<br>Sell without middlemen.</h1>
      <p>eFarm connects landowners, farmers and people who love farming. Lease a field, share a farm plot, or buy fresh produce straight from the farmer.</p>
      <div class="btn-row">
        <a class="btn" href="#/land">Find land to lease</a>
        <a class="btn secondary" href="#/sell">List your land or produce</a>
      </div>
    </section>
    <div class="pillars">
      <a class="pillar" href="#/land"><div class="card"><div class="emoji">🗺️</div><h3>Lease farmland</h3>
        <p class="muted small">Landowners list idle fields. Farmers and new growers send an enquiry, agree terms and get an AI-drafted lease.</p></div></a>
      <a class="pillar" href="#/plots"><div class="card"><div class="emoji">🌱</div><h3>Shared farming</h3>
        <p class="muted small">Rent a small plot on a real farm. The farmer grows it, you visit on weekends and take home the harvest.</p></div></a>
      <a class="pillar" href="#/market"><div class="card"><div class="emoji">🧺</div><h3>Farmer's market</h3>
        <p class="muted small">Buy rice, dal, vegetables, fruit and oils directly from the people who grow them.</p></div></a>
      <a class="pillar" href="#/coach"><div class="card"><div class="emoji">💬</div><h3>Krishi Mitra AI${state.aiEnabled ? "" : ' <span class="tag amber">Coming soon</span>'}</h3>
        <p class="muted small">Ask what to grow, how to treat a pest, or "find me 2 acres near Hyderabad with a borewell" - in your language.</p></div></a>
    </div>
    <div class="section"><h2>Fresh from farmers</h2><div class="grid" id="homeProducts"></div></div>
    <div class="section"><h2>Land available for lease</h2><div class="grid" id="homeLand"></div></div>`;
  api("/api/products").then((p) => { $("#homeProducts").innerHTML = p.slice(0, 4).map(productCard).join("") || empty("No produce listed yet."); });
  api("/api/land").then((l) => { $("#homeLand").innerHTML = l.slice(0, 3).map(landCard).join("") || empty("No land listed yet."); });
}

const empty = (msg) => `<div class="empty card">${esc(msg)}</div>`;

// ----- land
function landCard(l) {
  return `<div class="card clickable" onclick="location.hash='#/land/${l.id}'">
    <h3>${esc(l.title)}</h3>
    <div class="muted small">📍 ${esc([l.village, l.district, l.state].filter(Boolean).join(", "))}</div>
    <div class="tags"><span class="tag green">${acres(l.acres)}</span>${l.soil ? `<span class="tag">${esc(l.soil)}</span>` : ""}${l.water ? `<span class="tag">💧 ${esc(l.water)}</span>` : ""}<span class="tag">min ${l.min_years} yr</span></div>
    <div class="price">${rupees(l.price_per_acre_year)} <span class="muted small">/ acre / year</span></div>
  </div>`;
}

function renderLand(id) {
  view.innerHTML = `<h1>Farmland for lease</h1>
    <p class="muted">Landowners list fields they aren't using. Send an enquiry to start a conversation.</p>
    <form class="filters" id="landFilters">
      <select name="state"><option value="">All states</option>${opts(STATES)}</select>
      <input name="district" placeholder="District">
      <input name="q" placeholder="Soil, crop, village…">
      <input name="max_price" type="number" placeholder="Max ₹/acre/yr">
      <input name="min_acres" type="number" step="0.1" placeholder="Min acres">
      <button class="btn">Search</button>
    </form>
    <div class="grid" id="landList"></div>`;
  const run = async () => {
    const f = formData($("#landFilters"));
    const qs = new URLSearchParams(Object.entries(f).filter(([, v]) => v !== null && v !== ""));
    const list = await api("/api/land?" + qs);
    $("#landList").innerHTML = list.map(landCard).join("") || empty("No land matches. Try fewer filters.");
  };
  $("#landFilters").addEventListener("submit", (e) => { e.preventDefault(); run().catch((e) => toast(e.message)); });
  run().catch((e) => toast(e.message));
  if (id) showLand(id);
}

async function showLand(id) {
  try {
    const l = await api(`/api/land/${id}`);
    openModal(`<h2>${esc(l.title)}</h2>
      <div class="muted">📍 ${esc([l.village, l.district, l.state].filter(Boolean).join(", "))} · Listed by ${esc(l.owner_name)}</div>
      <dl class="kv">
        <dt>Area</dt><dd>${acres(l.acres)}</dd>
        <dt>Soil</dt><dd>${esc(l.soil || "—")}</dd>
        <dt>Water</dt><dd>${esc(l.water || "—")}</dd>
        <dt>Lease rent</dt><dd>${rupees(l.price_per_acre_year)} per acre per year (≈ ${rupees(l.price_per_acre_year * l.acres)}/yr total)</dd>
        <dt>Minimum term</dt><dd>${l.min_years} year(s)</dd>
      </dl>
      <p>${esc(l.description)}</p>
      ${enquiryForm("land", l.id, `Hi, I'm interested in leasing your land for ${l.min_years} year(s). I plan to grow…`)}`);
  } catch (e) { toast(e.message); }
}

function enquiryForm(kind, id, placeholder) {
  return `<h3>Send an enquiry</h3>
    <p class="muted small">The owner sees your message. Phone numbers are shared only after they accept.</p>
    <textarea id="enqMsg" placeholder="${esc(placeholder)}"></textarea>
    <div class="btn-row"><button class="btn" onclick="sendEnquiry(this, '${kind}', ${id})">Send enquiry</button>
    ${state.aiEnabled ? `<a class="btn ghost" href="#/coach" onclick="closeModal()">Ask Krishi Mitra first</a>` : ""}</div>`;
}

async function sendEnquiry(btn, kind, id) {
  if (!requireLogin()) { closeModal(); return; }
  await withBusy(btn, async () => {
    const message = $("#enqMsg").value.trim();
    if (message.length < 5) throw new Error("Please write a short message to the owner");
    await api("/api/enquiries", { method: "POST", body: { kind, item_id: id, message } });
    closeModal(); toast("Enquiry sent! Track it in your dashboard.");
  });
}

// ----- plots
function plotCard(p) {
  return `<div class="card">
    <h3>${esc(p.title)}</h3>
    <div class="muted small">📍 ${esc(p.district)}, ${esc(p.state)} · by ${esc(p.farmer_name)}</div>
    <div class="tags"><span class="tag green">${p.size_sqft.toLocaleString("en-IN")} sq ft</span><span class="tag amber">${p.slots} slots left</span></div>
    ${p.crops ? `<p class="small"><strong>Crops:</strong> ${esc(p.crops)}</p>` : ""}
    ${p.includes ? `<p class="small"><strong>Included:</strong> ${esc(p.includes)}</p>` : ""}
    ${p.description ? `<p class="small muted">${esc(p.description)}</p>` : ""}
    <div class="list-item"><div class="price">${rupees(p.monthly_fee)} <span class="muted small">/ month</span></div>
    <button class="btn small" onclick="showPlot(${p.id})">Join this farm</button></div>
  </div>`;
}

let plotCache = [];
function renderPlots(id) {
  view.innerHTML = `<h1>Shared farming</h1>
    <p class="muted">Rent a plot on a working farm. The farmer does the daily work, you visit, learn and take home the harvest.</p>
    <form class="filters" id="plotFilters">
      <select name="state"><option value="">All states</option>${opts(STATES)}</select>
      <input name="q" placeholder="Crop, e.g. tomato">
      <input name="max_fee" type="number" placeholder="Max ₹/month">
      <button class="btn">Search</button>
    </form>
    <div class="grid" id="plotList"></div>`;
  const run = async () => {
    const qs = new URLSearchParams(Object.entries(formData($("#plotFilters"))).filter(([, v]) => v !== null && v !== ""));
    plotCache = await api("/api/plots?" + qs);
    $("#plotList").innerHTML = plotCache.map(plotCard).join("") || empty("No shared farms match yet.");
    if (id) { showPlot(Number(id)); id = null; }
  };
  $("#plotFilters").addEventListener("submit", (e) => { e.preventDefault(); run().catch((e) => toast(e.message)); });
  run().catch((e) => toast(e.message));
}

function showPlot(id) {
  const p = plotCache.find((x) => x.id === id);
  if (!p) return;
  openModal(`<h2>${esc(p.title)}</h2>
    <div class="muted">📍 ${esc(p.district)}, ${esc(p.state)} · Farmer: ${esc(p.farmer_name)}</div>
    <dl class="kv"><dt>Plot size</dt><dd>${p.size_sqft} sq ft</dd><dt>Fee</dt><dd>${rupees(p.monthly_fee)} / month</dd>
    <dt>Crops</dt><dd>${esc(p.crops || "—")}</dd><dt>Included</dt><dd>${esc(p.includes || "—")}</dd></dl>
    ${enquiryForm("plot", p.id, "Hi, my family would like to join. We can visit on…")}`);
}

// ----- market
function productCard(p) {
  return `<div class="card">
    <h3>${esc(p.name)}</h3>
    <div class="muted small">👨‍🌾 ${esc(p.farmer_name)} · ${esc(p.district)}, ${esc(p.state)}</div>
    <div class="tags"><span class="tag">${esc(p.category)}</span>${p.organic ? '<span class="tag green">Organic</span>' : ""}<span class="tag">${p.quantity.toLocaleString("en-IN")} ${esc(p.unit)} left</span></div>
    ${p.description ? `<p class="small muted">${esc(p.description)}</p>` : ""}
    <div class="list-item"><div class="price">${rupees(p.price)} <span class="muted small">/ ${esc(p.unit)}</span></div>
    <button class="btn small" onclick='orderDialog(${JSON.stringify({ id: p.id, name: p.name, price: p.price, unit: p.unit, quantity: p.quantity }).replace(/'/g, "&#39;")})'>Buy</button></div>
  </div>`;
}

function renderMarket() {
  view.innerHTML = `<h1>Farmer's market</h1>
    <p class="muted">Every item is listed by the farmer who grew it. You pay the farmer on delivery.</p>
    <form class="filters" id="mktFilters">
      <input name="q" placeholder="Search tomato, rice, mango…">
      <select name="category"><option value="">All categories</option>${opts(CATEGORIES)}</select>
      <select name="state"><option value="">All states</option>${opts(STATES)}</select>
      <label class="check"><input type="checkbox" name="organic"> Organic only</label>
      <button class="btn">Search</button>
    </form>
    <div class="grid" id="mktList"></div>`;
  const run = async () => {
    const f = formData($("#mktFilters"));
    const qs = new URLSearchParams(Object.entries(f).filter(([, v]) => v !== null && v !== "" && v !== false));
    const list = await api("/api/products?" + qs);
    $("#mktList").innerHTML = list.map(productCard).join("") || empty("Nothing found. Try another search.");
  };
  $("#mktFilters").addEventListener("submit", (e) => { e.preventDefault(); run().catch((e) => toast(e.message)); });
  run().catch((e) => toast(e.message));
}

function orderDialog(p) {
  if (!requireLogin("#/market")) return;
  openModal(`<h2>Buy ${esc(p.name)}</h2>
    <p class="muted">${rupees(p.price)} per ${esc(p.unit)} · ${p.quantity} ${esc(p.unit)} available</p>
    <form id="orderForm">
      <label>Quantity (${esc(p.unit)})</label><input name="qty" type="number" min="0.5" step="0.5" max="${p.quantity}" value="1" required>
      <label>Delivery address</label><textarea name="address" required placeholder="House no, street, area, city, PIN"></textarea>
      <p><strong>Total: <span id="orderTotal">${rupees(p.price)}</span></strong> <span class="muted small">· Cash / UPI on delivery</span></p>
      <button class="btn">Place order</button>
    </form>`);
  const f = $("#orderForm");
  f.qty.addEventListener("input", () => { $("#orderTotal").textContent = rupees(Math.round((Number(f.qty.value) || 0) * p.price)); });
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    withBusy(f.querySelector("button"), async () => {
      const d = formData(f);
      const r = await api("/api/orders", { method: "POST", body: { product_id: p.id, qty: d.qty, address: d.address } });
      closeModal(); toast(`Order placed! Total ${rupees(r.total)}. The farmer will confirm.`);
      if (location.hash.startsWith("#/market")) renderMarket();
    });
  });
}

// ----- AI coach
const SUGGESTIONS = [
  "I have 1 acre of red soil in Telangana. What should I grow this rabi season?",
  "Find me land under ₹20,000 per acre with a borewell",
  "My tomato leaves have brown spots with rings. What is it?",
  "मुझे जैविक खेती कैसे शुरू करनी चाहिए?",
  "Show organic vegetables available in Karnataka",
];

function renderCoach() {
  if (!state.aiEnabled) {
    view.innerHTML = `<div class="card" style="max-width:560px;margin:12px auto;text-align:center">
      <div style="font-size:2.5rem">🌾</div><h1>Krishi Mitra is coming soon</h1>
      <p class="muted">Our AI farming assistant will answer crop, soil and pest questions in your language,
      and help you find land and shared farms. It isn't switched on yet.</p>
      <div class="btn-row" style="justify-content:center"><a class="btn" href="#/land">Browse land</a>
      <a class="btn secondary" href="#/market">Visit the market</a></div></div>`;
    return;
  }
  view.innerHTML = `<div class="chat">
    <div class="list-item"><div><h1>Krishi Mitra 🌾</h1>
      <p class="muted small">Your AI farming friend. Ask in English, Hindi, Telugu, Tamil or any language.</p></div>
      <button class="btn ghost small" onclick="clearChat()">New chat</button></div>
    <div class="chat-log" id="chatLog"></div>
    <div class="suggestions" id="chatSuggest"></div>
    <form class="chat-input" id="chatForm">
      <textarea name="q" placeholder="Ask about crops, pests, land…" required></textarea>
      <button class="btn">Send</button>
    </form></div>`;
  drawChat();
  const f = $("#chatForm");
  f.q.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); f.requestSubmit(); } });
  f.addEventListener("submit", (e) => { e.preventDefault(); askCoach(f.q.value.trim()); f.q.value = ""; });
}

function drawChat(pending) {
  const log = $("#chatLog"); if (!log) return;
  const intro = `<div class="msg assistant">Namaste! 🙏 I'm Krishi Mitra. I can suggest crops for your soil and season, help diagnose plant problems, and search eFarm for land, shared farms and produce. What would you like to know?</div>`;
  log.innerHTML = intro + state.chat.map((m) =>
    m.role === "user" ? `<div class="msg user">${esc(m.content)}</div>` : `<div class="msg assistant md">${md(m.content)}</div>`).join("")
    + (pending ? `<div class="msg assistant typing">Krishi Mitra is thinking…</div>` : "");
  $("#chatSuggest").innerHTML = state.chat.length ? "" :
    SUGGESTIONS.map((s) => `<button type="button" onclick="askCoach(this.textContent)">${esc(s)}</button>`).join("");
  log.scrollTop = log.scrollHeight;
}

let coachBusy = false;
async function askCoach(q) {
  if (!q || coachBusy) return;
  coachBusy = true;
  state.chat.push({ role: "user", content: q });
  drawChat(true);
  try {
    const r = await api("/api/ai/chat", { method: "POST", body: { messages: state.chat.slice(-20) } });
    state.chat.push({ role: "assistant", content: r.reply });
  } catch (e) {
    state.chat.pop(); toast(e.message);
  } finally {
    coachBusy = false; save("efarm_chat", state.chat); drawChat();
  }
}
function clearChat() { state.chat = []; save("efarm_chat", null); drawChat(); }

// ----- sell / list
function renderSell(tab = "land") {
  if (!requireLogin("#/sell")) return;
  const u = state.user;
  const tabs = [["land", "🗺️ Lease out land"], ["plot", "🌱 Offer shared farm"], ["product", "🧺 Sell produce"]];
  view.innerHTML = `<h1>List on eFarm</h1>
    <div class="tabs">${tabs.map(([k, t]) => `<button class="${k === tab ? "active" : ""}" onclick="renderSell('${k}')">${t}</button>`).join("")}</div>
    <div class="card"><form id="sellForm">${sellFields(tab, u)}<div class="btn-row"><button class="btn">Publish listing</button></div></form></div>`;
  const f = $("#sellForm");
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    withBusy(f.querySelector(".btn-row .btn"), async () => {
      const path = { land: "/api/land", plot: "/api/plots", product: "/api/products" }[tab];
      await api(path, { method: "POST", body: formData(f) });
      toast("Published! 🎉");
      location.hash = { land: "#/land", plot: "#/plots", product: "#/market" }[tab];
    });
  });
}

function sellFields(tab, u) {
  const loc = `<div class="row2"><div><label>State</label><select name="state" required>${opts(STATES, u.state)}</select></div>
    <div><label>District</label><input name="district" required value="${esc(u.district)}"></div></div>`;
  if (tab === "land") return `
    <label>Title</label><input name="title" required placeholder="e.g. 3 acres red soil with borewell">
    ${loc}<label>Village</label><input name="village">
    <div class="row2"><div><label>Area (acres)</label><input name="acres" type="number" step="0.1" min="0.1" required></div>
    <div><label>Rent (₹ / acre / year)</label><input name="price_per_acre_year" type="number" min="1" required></div></div>
    <div class="row2"><div><label>Soil type</label><input name="soil" placeholder="Red, black, alluvial…"></div>
    <div><label>Water source</label><input name="water" placeholder="Borewell, canal, rain-fed…"></div></div>
    <label>Minimum lease (years)</label><input name="min_years" type="number" min="1" max="30" value="1">
    <label>Description</label><textarea name="description" placeholder="Road access, electricity, fencing, past crops…"></textarea>`;
  if (tab === "plot") return `
    <label>Title</label><input name="title" required placeholder="e.g. Weekend veggie plot near Mysuru">
    ${loc}
    <div class="row2"><div><label>Plot size (sq ft)</label><input name="size_sqft" type="number" min="1" required></div>
    <div><label>Monthly fee (₹)</label><input name="monthly_fee" type="number" min="1" required></div></div>
    <label>Crops you will grow</label><input name="crops" placeholder="Tomato, greens, beans…">
    <label>What's included</label><input name="includes" placeholder="Seeds, water, daily care, delivery…">
    <label>Number of plots available</label><input name="slots" type="number" min="1" value="5">
    <label>Description</label><textarea name="description"></textarea>`;
  return `
    <label>Product name</label><input name="name" required placeholder="e.g. Sona Masuri rice">
    <div class="row2"><div><label>Category</label><select name="category">${opts(CATEGORIES)}</select></div>
    <div><label>Unit</label><select name="unit">${opts(["kg", "quintal", "dozen", "bunch", "litre", "piece"])}</select></div></div>
    <div class="row2"><div><label>Price (₹ per unit)</label><input name="price" type="number" min="1" required></div>
    <div><label>Quantity available</label><input name="quantity" type="number" min="0.5" step="0.5" required></div></div>
    ${state.aiEnabled ? `<button type="button" class="btn secondary small" onclick="suggestPrice(this)">✨ Suggest a fair price with AI</button>
    <div id="priceHint"></div>` : ""}
    ${loc}<label class="check"><input type="checkbox" name="organic"> Grown organically</label>
    <label>Description</label><textarea name="description" placeholder="Variety, harvest date, how it's grown…"></textarea>`;
}

async function suggestPrice(btn) {
  const f = $("#sellForm"); const d = formData(f);
  if (!d.name) { toast("Enter the product name first"); return; }
  await withBusy(btn, async () => {
    const r = await api("/api/ai/price", { method: "POST", body: { name: d.name, unit: d.unit, state: d.state, organic: d.organic, notes: d.description } });
    $("#priceHint").innerHTML = `<div class="card" style="margin-top:8px">
      <strong>Suggested: ${rupees(r.suggested)} / ${esc(r.unit)}</strong> <span class="muted small">(range ${rupees(r.low)}–${rupees(r.high)})</span>
      <p class="small">${esc(r.reasoning)}</p><ul class="small">${r.tips.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>
      <button type="button" class="btn small" onclick="document.querySelector('#sellForm [name=price]').value=${Number(r.suggested)}">Use this price</button>
      <p class="muted small">AI estimate - check today's rates at your local mandi.</p></div>`;
  });
}

// ----- account
function renderAccount(mode = "login") {
  if (state.user) { location.hash = "#/dashboard"; return; }
  view.innerHTML = `<div class="card" style="max-width:460px;margin:12px auto">
    <div class="tabs"><button class="${mode === "login" ? "active" : ""}" onclick="renderAccount('login')">Log in</button>
    <button class="${mode === "register" ? "active" : ""}" onclick="renderAccount('register')">Create account</button></div>
    <form id="authForm">
      ${mode === "register" ? `<label>Full name</label><input name="name" required>
        <label>I am a…</label><select name="role"><option value="member">Farming enthusiast (want to lease or share a farm)</option>
        <option value="landowner">Landowner</option><option value="farmer">Farmer</option><option value="buyer">Buyer</option></select>` : ""}
      <label>Mobile number</label><input name="phone" type="tel" inputmode="numeric" required placeholder="10-digit mobile">
      <label>Password</label><input name="password" type="password" required minlength="6">
      ${mode === "register" ? `<div class="row2"><div><label>State</label><select name="state">${opts(STATES)}</select></div>
        <div><label>District</label><input name="district"></div></div>` : ""}
      <div class="btn-row"><button class="btn">${mode === "login" ? "Log in" : "Create account"}</button></div>
      ${mode === "login" ? `<p class="muted small" style="margin-top:12px">Demo: phone 9000000001, password demo1234</p>` : ""}
    </form></div>`;
  const f = $("#authForm");
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    withBusy(f.querySelector(".btn"), async () => {
      const r = await api(`/api/auth/${mode}`, { method: "POST", body: formData(f) });
      setSession(r.token, r.user);
      toast(`Welcome, ${r.user.name.split(" ")[0]}!`);
      const next = load("efarm_next"); save("efarm_next", null);
      location.hash = next && next !== "#/account" ? next : "#/dashboard";
    });
  });
}

async function logout() {
  try { await api("/api/auth/logout", { method: "POST" }); } catch {}
  setSession(null, null); location.hash = "#/";
}

// ----- dashboard
async function renderDashboard() {
  if (!requireLogin("#/dashboard")) return;
  view.innerHTML = `<div class="list-item"><div><h1>Hi, ${esc(state.user.name)}</h1>
    <p class="muted">${esc(state.user.role)} · ${esc([state.user.district, state.user.state].filter(Boolean).join(", "))}</p></div>
    <div class="btn-row" style="margin:0"><a class="btn" href="#/sell">+ New listing</a><button class="btn ghost" onclick="logout()">Log out</button></div></div>
    <div id="dash"><p class="muted">Loading…</p></div>`;
  try {
    const [enq, ord, mine] = await Promise.all([api("/api/enquiries"), api("/api/orders"), api("/api/my/listings")]);
    $("#dash").innerHTML = `
      <div class="section"><h2>Enquiries you received</h2>${enq.incoming.map((e) => enquiryRow(e, true)).join("") || empty("No enquiries yet.")}</div>
      <div class="section"><h2>Enquiries you sent</h2>${enq.outgoing.map((e) => enquiryRow(e, false)).join("") || empty("You haven't contacted anyone yet.")}</div>
      <div class="section"><h2>Orders to fulfil</h2>${ord.sold.map((o) => orderRow(o, true)).join("") || empty("No orders yet.")}</div>
      <div class="section"><h2>Your purchases</h2>${ord.bought.map((o) => orderRow(o, false)).join("") || empty("No purchases yet.")}</div>
      <div class="section"><h2>Your listings</h2><div class="grid">${[
        ...mine.land.map((l) => `<div class="card"><span class="tag green">Land</span><h3>${esc(l.title)}</h3><p class="small muted">${acres(l.acres)} · ${rupees(l.price_per_acre_year)}/acre/yr</p></div>`),
        ...mine.plots.map((p) => `<div class="card"><span class="tag green">Shared farm</span><h3>${esc(p.title)}</h3><p class="small muted">${p.slots} slots · ${rupees(p.monthly_fee)}/month</p></div>`),
        ...mine.products.map((p) => `<div class="card"><span class="tag green">Produce</span><h3>${esc(p.name)}</h3><p class="small muted">${p.quantity} ${esc(p.unit)} left · ${rupees(p.price)}/${esc(p.unit)}</p></div>`),
      ].join("") || empty("Nothing listed yet.")}</div></div>`;
  } catch (e) { $("#dash").innerHTML = empty(e.message); }
}

function enquiryRow(e, incoming) {
  const who = incoming ? e.from_name : e.to_name;
  const phone = incoming ? e.from_phone : e.to_phone;
  const actions = [];
  if (incoming && e.status === "pending") {
    actions.push(`<button class="btn small" onclick="setEnquiry(this, ${e.id}, 'accepted')">Accept</button>`,
      `<button class="btn danger small" onclick="setEnquiry(this, ${e.id}, 'declined')">Decline</button>`);
  }
  if (e.kind === "land" && e.status === "accepted" && (state.aiEnabled || e.lease_draft)) {
    actions.push(`<button class="btn secondary small" onclick="leaseDialog(${e.id}, ${e.lease_draft ? "true" : "false"})">📝 ${e.lease_draft ? "View" : "Draft"} lease with AI</button>`);
  }
  return `<div class="card" style="margin-bottom:8px"><div class="list-item">
    <div><span class="tag">${e.kind === "land" ? "Land lease" : "Shared farm"}</span> <strong>${esc(e.item_title)}</strong>
      <div class="small muted">${incoming ? "From" : "To"} ${esc(who)}${phone ? ` · 📞 <a href="tel:${esc(phone)}">${esc(phone)}</a>` : ""}</div></div>
    <span class="status ${e.status}">${e.status}</span></div>
    <p class="small" style="margin-top:8px">“${esc(e.message)}”</p>
    ${actions.length ? `<div class="btn-row">${actions.join("")}</div>` : ""}</div>`;
}

async function setEnquiry(btn, id, status) {
  await withBusy(btn, async () => {
    await api(`/api/enquiries/${id}/status`, { method: "POST", body: { status } });
    toast(status === "accepted" ? "Accepted - you can now see each other's phone numbers" : "Declined");
    renderDashboard();
  });
}

const leaseDrafts = {};
async function leaseDialog(id, hasDraft) {
  openModal(`<h2>Lease agreement</h2>
    <p class="muted small">Krishi Mitra drafts a plain-language lease from the listing and your enquiry. Add anything you've agreed on below.</p>
    <textarea id="leaseTerms" placeholder="e.g. Rent paid every 6 months. Tenant may install drip irrigation. 1 month deposit."></textarea>
    ${state.aiEnabled ? `<div class="btn-row"><button class="btn" id="leaseBtn">✨ ${hasDraft ? "Regenerate" : "Generate"} draft</button></div>` : ""}
    <div id="leaseOut"></div>`);
  const showDraft = (d) => {
    leaseDrafts[id] = d;
    $("#leaseOut").innerHTML = `<div class="lease-doc md" style="margin-top:14px">${md(d)}</div>
      <div class="btn-row"><button class="btn ghost small" onclick="downloadLease(${id})">⬇ Download</button>
      <button class="btn ghost small" onclick="navigator.clipboard.writeText(leaseDrafts[${id}]).then(()=>toast('Copied'))">Copy text</button></div>`;
  };
  if (hasDraft) {
    try {
      const enq = await api("/api/enquiries");
      const e = [...enq.incoming, ...enq.outgoing].find((x) => x.id === id);
      if (e?.lease_draft) showDraft(e.lease_draft);
    } catch {}
  }
  $("#leaseBtn")?.addEventListener("click", (ev) => withBusy(ev.currentTarget, async () => {
    $("#leaseOut").innerHTML = `<p class="typing" style="margin-top:12px">Drafting your lease… this can take up to a minute.</p>`;
    try {
      const r = await api(`/api/enquiries/${id}/lease`, { method: "POST", body: { terms: $("#leaseTerms").value } });
      showDraft(r.draft);
    } catch (e) { $("#leaseOut").innerHTML = ""; throw e; }
  }));
}

function downloadLease(id) {
  const blob = new Blob([leaseDrafts[id]], { type: "text/markdown" });
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = `efarm-lease-${id}.md`; a.click();
}

function orderRow(o, sold) {
  const actions = [];
  if (sold && o.status === "placed") actions.push(`<button class="btn small" onclick="setOrder(this, ${o.id}, 'confirmed')">Confirm</button>`);
  if (sold && o.status === "confirmed") actions.push(`<button class="btn small" onclick="setOrder(this, ${o.id}, 'delivered')">Mark delivered</button>`);
  if (["placed", "confirmed"].includes(o.status)) actions.push(`<button class="btn danger small" onclick="setOrder(this, ${o.id}, 'cancelled')">Cancel</button>`);
  const who = sold ? `${esc(o.buyer_name)} · 📞 <a href="tel:${esc(o.buyer_phone)}">${esc(o.buyer_phone)}</a>` : `from ${esc(o.farmer_name)}`;
  return `<div class="card" style="margin-bottom:8px"><div class="list-item">
    <div><strong>${o.qty} ${esc(o.unit)} ${esc(o.product_name)}</strong> · ${rupees(o.total)}
      <div class="small muted">${who}</div>${sold ? `<div class="small muted">📦 ${esc(o.address)}</div>` : ""}</div>
    <span class="status ${o.status}">${o.status}</span></div>
    ${actions.length ? `<div class="btn-row">${actions.join("")}</div>` : ""}</div>`;
}

async function setOrder(btn, id, status) {
  await withBusy(btn, async () => {
    await api(`/api/orders/${id}/status`, { method: "POST", body: { status } });
    toast(`Order ${status}`); renderDashboard();
  });
}

// ---------------------------------------------------------------- router
function route() {
  closeModal();
  const [, page = "", id] = (location.hash || "#/").split("/");
  document.querySelectorAll(".topnav a, .bottomnav a").forEach((a) => {
    const target = a.getAttribute("href").split("/")[1] || "";
    a.classList.toggle("active", target === page);
  });
  window.scrollTo(0, 0);
  ({
    "": renderHome, land: () => renderLand(id), plots: () => renderPlots(id), market: renderMarket,
    coach: renderCoach, sell: () => renderSell(), account: () => renderAccount(), dashboard: renderDashboard,
  }[page] || renderHome)();
}
window.addEventListener("hashchange", route);
renderAccountBtn();
fetch("/api/ai/status").then((r) => r.json()).then((d) => { state.aiEnabled = !!d.enabled; })
  .catch(() => {}).finally(route);
