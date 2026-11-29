// VaniFin frontend — no build step. Voice uses the browser's free Web Speech API.
const $ = (s) => document.querySelector(s);
const api = async (path, body) => {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || `HTTP ${r.status}`);
  return data;
};

const LOCALE = { hi: "hi-IN", mr: "mr-IN", en: "en-IN" };
const HINTS = {
  hi: "Try: “दिवाली के लिए स्टॉक लेना है” · “40 हज़ार, 9 महीने” · “अगर किसी दिन सेल नहीं हुई तो?” · “समझ गया”",
  mr: "Try: “दुकानाची दुरुस्ती करायची आहे” · “50 हजार, 6 महिने” · “प्रोसेसिंग फी किती आहे?” · “समजलं”",
  en: "Try: “I need stock for Diwali” · “40 thousand, 9 months” · “What if I have no sales one day?” · “Understood”",
};
const STEPS = [["purpose", "Offer"], ["amount", "Amount"], ["details", "Details"], ["kfs", "Terms"], ["consent", "Consent"], ["done", "Done"]];
const inr = (n) => "₹" + Number(n).toLocaleString("en-IN");

let cfg = {}, merchants = [], kfs = null, S = null, engine = "rules", busy = false;
let lastQuote = null;

// ------------------------------------------------------------ boot
(async function init() {
  [cfg, merchants, kfs] = await Promise.all([api("/api/config"), api("/api/merchants"), api("/api/kfs")]);
  $("#demoOtp").textContent = cfg.demo_otp;
  $("#kfsVer").textContent = kfs.version;
  const L = cfg.lender || {};
  $("#lenderName").textContent = L.name || "—";
  $("#lenderSub").textContent = `${L.type || ""} · Reg. ${L.reg_no || "—"} · via ${cfg.lsp || "Paytm"}`;
  $("#lenderDemo").classList.toggle("hidden", !L.fictional);
  $("#merchant").innerHTML = merchants.map((m) =>
    `<option value="${m.id}">${m.name} — ${m.shop.en}${m.eligible ? "" : " (not eligible)"}</option>`).join("");
  $("#lang").value = merchants[0].default_lang;
  engine = cfg.llm_available ? "llm" : "rules";
  const aiBtn = document.querySelector('#engine [data-e="llm"]');
  if (!cfg.llm_available) { aiBtn.disabled = true; aiBtn.title = "Add a free LLM key in app/.env to enable (see README)"; }
  renderKfs();
  bindUi();
  setupSpeech();
  start();
})();

function bindUi() {
  $("#merchant").onchange = () => {
    const m = merchants.find((x) => x.id === $("#merchant").value);
    $("#lang").value = m.default_lang;
    start();
  };
  $("#lang").onchange = start;
  $("#restart").onclick = start;
  document.querySelectorAll("#engine button").forEach((b) => (b.onclick = () => { engine = b.dataset.e; start(); }));
  $("#send").onclick = () => sendText($("#text").value);
  $("#text").onkeydown = (e) => { if (e.key === "Enter") sendText($("#text").value); };
  $("#esign").onclick = esign;
  $("#otp").onkeydown = (e) => { if (e.key === "Enter") esign(); };
  $("#recapBtn").onclick = async () => { try { render(await api("/api/recap", { session_id: S.session_id })); } catch (e) { note(e.message); } };
  $("#sbPlay").onclick = playNudge;
  bindSchedule();
  $("#lenderCite").onclick = () => highlight(["C10"], true);
  document.querySelectorAll("#freqSeg button").forEach((b) => (b.onclick = async () => {
    if (!S || !S.quote || b.dataset.f === S.quote.freq) return;
    $("#freqErr").textContent = "";
    try { render(await api("/api/frequency", { session_id: S.session_id, freq: b.dataset.f })); }
    catch (e) { $("#freqErr").textContent = e.message; }
  }));
}

// ------------------------------------------------------------ session
async function start() {
  stopSpeaking(); stopListening();
  $("#log").innerHTML = "";
  lastQuote = null;
  lastPlan = null; lastPrepayKey = "null"; lastQuoteKey = ""; schedKind = "none";
  $("#dailyWrap").classList.add("hidden"); $("#dailyToggle").textContent = "Show full schedule";
  document.querySelectorAll("#engine button").forEach((b) => b.classList.toggle("on", b.dataset.e === engine));
  $("#enginePill").textContent = engine === "llm" ? `AI · ${cfg.llm_model}` : "Offline engine";
  $("#hint").textContent = HINTS[$("#lang").value];
  $("#otpErr").textContent = ""; $("#otp").value = "";
  document.querySelectorAll(".clause").forEach((c) => c.classList.remove("hit", "seen"));
  const m = merchants.find((x) => x.id === $("#merchant").value);
  $("#sbPlay").disabled = !m.eligible;
  $("#sbText").innerHTML = m.eligible
    ? `<b>Soundbox nudge</b><br>Proactive offer spoken on ${m.first.en}'s Soundbox.`
    : `<b>No nudge</b><br>${m.first.en} isn't eligible yet — the Rejection Coach takes over.`;
  try {
    render(await api("/api/session", { merchant_id: m.id, lang: $("#lang").value, engine }));
  } catch (e) { note(e.message); }
}

async function sendText(text) {
  text = (text || "").trim();
  if (!text || busy || !S) return;
  $("#text").value = "";
  addMsg("me", text);
  busy = true; setBusy(true);
  const typing = el("div", "typing", "…");
  $("#log").append(typing); scrollLog();
  try {
    render(await api("/api/chat", { session_id: S.session_id, text }));
  } catch (e) { note(e.message); }
  typing.remove();
  busy = false; setBusy(false);
}

async function esign() {
  $("#otpErr").textContent = "";
  try {
    const r = await api("/api/consent", { session_id: S.session_id, otp: $("#otp").value });
    render(r);
    $("#doneInfo").innerHTML = `Consent log #${r.consent_id} · KFS ${kfs.version} · ${r.seconds_to_consent}s from first word to signed consent.`;
    $("#quizLink").href = `quiz.html?mode=vanifin&sid=${S.session_id}&lang=${S.lang}&seconds=${r.seconds_to_consent}`;
  } catch (e) { $("#otpErr").textContent = e.message; }
}

async function playNudge() {
  const m = $("#merchant").value, lang = $("#lang").value;
  const r = await api(`/api/nudge/${m}?lang=${lang}`);
  if (!r.text) return;
  $("#sbText").innerHTML = `<b>🔊 Soundbox:</b> ${esc(r.text)}`;
  speak(r.text, lang, $("#sbDevice"));
}

// ------------------------------------------------------------ rendering
function render(p) {
  S = p.state;
  if (p.note) note(p.note);
  addMsg("bot", p.reply, p.engine_used);
  updateState(S);
  highlight(p.citations || []);
  if (p.trace) $("#trace").textContent = p.trace.length ? JSON.stringify(p.trace, null, 2) : `(${p.engine_used} engine — no tool calls this turn)`;
  if ($("#autoSpeak").checked) speak(p.reply, S.lang);
  syncSchedule();
}

// ------------------------------------------------------------ repayment schedule & extra payments
let lastPlan = null, lastPrepayKey = "null", lastQuoteKey = "", schedTimer = null, schedKind = "none";

function syncSchedule() {
  const show = !!(S && S.quote && S.merchant.eligible);
  $("#schedCard").classList.toggle("hidden", !show);
  if (!show) { lastPlan = null; return; }
  const pKey = JSON.stringify(S.prepay || null), qKey = JSON.stringify(S.quote);
  const changedByChat = pKey !== lastPrepayKey && S.prepay;
  if (pKey === lastPrepayKey && qKey === lastQuoteKey && lastPlan) return;
  lastPrepayKey = pKey; lastQuoteKey = qKey;
  loadSchedule(false).then(() => {
    if (changedByChat) {
      const c = $("#schedCard");
      c.classList.remove("flash"); void c.offsetWidth; c.classList.add("flash");
      c.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  });
}

async function loadSchedule(fromUi) {
  const body = { session_id: S.session_id };
  if (fromUi) Object.assign(body, {
    kind: schedKind, extra: Number($("#extraAmt").value) || 0,
    after_day: Number($("#afterDay").value), mode: $("#schedMode").value,
  });
  $("#schedErr").textContent = "";
  try {
    const plan = await api("/api/schedule", body);
    renderSchedule(plan, fromUi);
    if (fromUi) { S.prepay = plan.kind === "none" ? null : { kind: plan.kind, extra: plan.extra, after_day: plan.after_day, mode: plan.mode }; lastPrepayKey = JSON.stringify(S.prepay); }
  } catch (e) { $("#schedErr").textContent = e.message; }
}

function bindSchedule() {
  document.querySelectorAll("#schedKind button").forEach((b) => (b.onclick = () => {
    schedKind = b.dataset.k;
    if (schedKind === "close" && Number($("#afterDay").value) < 31) $("#afterDay").value = 90;
    loadSchedule(true);
  }));
  const later = () => { clearTimeout(schedTimer); afterLabel(); schedTimer = setTimeout(() => loadSchedule(true), 250); };
  ["#extraAmt", "#afterDay", "#schedMode"].forEach((id) => ($(id).oninput = later));
  $("#dailyToggle").onclick = () => {
    const w = $("#dailyWrap");
    w.classList.toggle("hidden");
    $("#dailyToggle").textContent = w.classList.contains("hidden") ? "Show full schedule" : "Hide full schedule";
    if (!w.classList.contains("hidden")) renderDaily();
  };
  $("#csvBtn").onclick = downloadCsv;
}

function afterLabel() {
  const d = Number($("#afterDay").value);
  $("#afterLbl").textContent = `after day ${d}` + (d >= 30 ? ` (≈ ${(d / 30).toFixed(d % 30 ? 1 : 0)} months)` : "");
}

function renderSchedule(p, fromUi) {
  lastPlan = p;
  schedKind = p.kind;
  document.querySelectorAll("#schedKind button").forEach((b) => b.classList.toggle("on", b.dataset.k === p.kind));
  $("#afterDay").max = p.tenure_days - 1;
  if (p.kind !== "none" && !fromUi) {
    $("#afterDay").value = p.after_day;
    if (p.kind === "part") $("#extraAmt").value = p.extra;
    $("#schedMode").value = p.mode;
  }
  afterLabel();
  $("#schedControls").classList.toggle("hidden", p.kind === "none");
  $("#extraWrap").classList.toggle("hidden", p.kind !== "part");
  $("#modeWrap").classList.toggle("hidden", p.kind !== "part");

  const tile = (l, n, cls = "") => `<div class="tile ${cls}"><div class="l">${l}</div><div class="n">${n}</div></div>`;
  let tiles = "";
  const monthly = p.freq === "monthly";
  const instName = monthly ? "Monthly EMI" : "Daily deduction";
  if (p.kind === "none") {
    tiles = tile(instName, inr(p.instalment)) + tile("Total interest", inr(p.base.interest)) +
      tile("Total repayable", inr(p.base.paid)) + tile(monthly ? "Last EMI" : "Last deduction", `day ${p.base.days}`);
  } else if (p.kind === "part") {
    tiles = tile("Interest saved", inr(p.interest_saved), "good") + tile("Charges", "₹0", "good") +
      (p.mode === "emi"
        ? tile(monthly ? "New monthly EMI" : "New daily deduction", `${inr(p.instalment)} → ${inr(p.scenario.inst_after)}`, "good")
        : tile("Loan ends", `${p.days_saved} days sooner`, "good")) +
      tile("Total interest now", inr(p.scenario.interest));
  } else {
    tiles = tile(`Pay-off on day ${p.after_day + 1}`, inr(p.payoff)) + tile("Closure charge", inr(p.foreclosure_fee), "cost") +
      tile("Interest saved", inr(p.interest_saved), "good") +
      tile(p.net_saving > 0 ? "Net saving" : "Net loss", inr(Math.abs(p.net_saving)), p.net_saving > 0 ? "good" : "bad");
  }
  $("#schedTiles").innerHTML = tiles;
  $("#schedNote").innerHTML = `Processing fee ${inr(p.processing_fee)} is deducted upfront <span class="cite">C3</span>. Interest 24% a year on the reducing balance, charged ${monthly ? "monthly" : "daily"} <span class="cite">C2</span>. ` +
    (monthly ? `EMIs are auto-debited every 30 days <span class="cite">C4</span>. ` : "") +
    (p.kind === "part" ? `Extra payments have no charge${monthly ? " and are applied with the next EMI" : ""} <span class="cite">C6</span>.` : "") +
    (p.kind === "close" ? `Closure charge = 2% of remaining principal + 18% GST, allowed after day 30 <span class="cite">C6</span>.${p.converted_to_close ? " Your extra amount covers the whole balance, so this is a full closure." : ""}` : "");

  const baseClose = Object.fromEntries(p.base.monthly.map((m) => [m.month, m.closing]));
  const cmp = p.kind !== "none";
  const head = `<tr><th>Month</th><th>Days</th><th>Instalments</th><th>Interest</th><th>Principal</th><th>${p.kind === "close" ? "Pay-off" : "Extra"}</th><th>Charges</th><th>Balance left</th>${cmp ? "<th>Original plan</th>" : ""}</tr>`;
  const rows = p.monthly.map((m) => `<tr class="${m.extra || m.fee ? "ev" : ""}"><td>${m.month}</td><td>${m.from_day}–${m.to_day}</td>
    <td>${inr(m.instalments)}</td><td>${inr(m.interest)}</td><td>${inr(m.principal)}</td><td>${m.extra ? inr(m.extra) : "—"}</td>
    <td>${m.fee ? inr(m.fee) : "—"}</td><td>${inr(m.closing)}</td>${cmp ? `<td class="muted">${inr(baseClose[m.month] ?? 0)}</td>` : ""}</tr>`).join("");
  const sum = (k) => p.monthly.reduce((a, m) => a + m[k], 0);
  const tot = `<tr class="tot"><td>Total</td><td></td><td>${inr(sum("instalments"))}</td><td>${inr(cmp ? p.scenario.interest : p.base.interest)}</td><td>${inr(sum("principal"))}</td>
    <td>${sum("extra") ? inr(sum("extra")) : "—"}</td><td>${sum("fee") ? inr(sum("fee")) : "—"}</td><td></td>${cmp ? `<td class="muted">${inr(p.base.paid)} total</td>` : ""}</tr>`;
  $("#schedTable").innerHTML = head + rows + tot;
  if (!$("#dailyWrap").classList.contains("hidden")) renderDaily();
}

function renderDaily() {
  if (!lastPlan) return;
  const r2 = (n) => inr(Math.round(n));
  const monthly = lastPlan.freq === "monthly";
  $("#dailyTable").innerHTML = `<tr><th>${monthly ? "EMI # (day)" : "Day"}</th><th>Opening</th><th>${monthly ? "EMI" : "Instalment"}</th><th>Interest</th><th>Principal</th><th>Extra / pay-off</th><th>Charge</th><th>Closing</th></tr>` +
    lastPlan.rows.map((x) => `<tr class="${x.extra || x.fee ? "ev" : ""}"><td>${monthly ? `${x.period} (day ${x.day})` : x.day}</td><td>${r2(x.opening)}</td><td>${r2(x.instalment)}</td>
      <td>${r2(x.interest)}</td><td>${r2(x.principal)}</td><td>${x.extra ? r2(x.extra) : "—"}</td><td>${x.fee ? r2(x.fee) : "—"}</td><td>${r2(x.closing)}</td></tr>`).join("");
}

function downloadCsv() {
  if (!lastPlan) return;
  const cols = ["period", "day", "opening", "instalment", "interest", "principal", "extra", "fee", "closing"];
  const csv = [cols.join(",")].concat(lastPlan.rows.map((x) => cols.map((c) => x[c]).join(","))).join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  a.download = `vanifin-schedule-${lastPlan.amount}-${lastPlan.freq}-${lastPlan.kind}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
}

function addMsg(who, text, engineUsed) {
  const d = el("div", `msg ${who}`);
  d.innerHTML = who === "bot" ? withCites(text) : esc(text);
  if (who === "bot") {
    const meta = el("div", "meta");
    meta.innerHTML = `<span class="tag ${engineUsed === "llm" ? "llm" : ""}">${engineUsed === "llm" ? "AI" : "deterministic"}</span>`;
    const replay = el("button", "", "🔊 replay");
    replay.onclick = () => speak(text, S.lang);
    meta.append(replay);
    d.append(meta);
    d.querySelectorAll(".cite").forEach((c) => (c.onclick = () => highlight([c.dataset.c], true)));
  }
  $("#log").append(d);
  scrollLog();
}

function updateState(s) {
  const m = s.merchant;
  // stepper
  const idx = STEPS.findIndex(([k]) => k === s.stage);
  $("#stepper").innerHTML = s.stage === "rejected"
    ? `<div class="step now" style="color:var(--bad)">Not eligible today → Rejection Coach</div>`
    : STEPS.map(([k, label], i) => `<div class="step ${i < idx || s.stage === "done" ? "done" : i === idx ? "now" : ""}">${label}</div>`).join("");

  // profile
  const prof = [
    ["Name", m.name], ["Shop", m.shop[s.lang] || m.shop.en], ["City", m.city], ["Mobile", m.phone],
    ["PAN", m.pan], ["Payout bank", m.bank], ["KYC", m.kyc], ["On Paytm", `${m.vintage_months} months`],
    ["Avg daily UPI sales", inr(m.avg_daily_sales)], ["Active days (last 30)", `${m.active_days_30} / 30`],
  ];
  $("#profile").innerHTML = prof.map(([l, v]) => `<div class="field"><label>${l}</label><div class="v">${esc(String(v))} <span class="chk">✓</span></div></div>`).join("");

  // rejection coach
  $("#rejectCard").classList.toggle("hidden", m.eligible);
  $("#loanCard").classList.toggle("hidden", !m.eligible);
  if (!m.eligible) renderRejection(m);

  // loan
  const q = s.quote;
  $("#purposePill").textContent = s.purpose ? `Purpose: ${s.purpose}` : "Live from conversation";
  const canSwitch = !!q && ["amount", "details", "kfs"].includes(s.stage);
  document.querySelectorAll("#freqSeg button").forEach((b) => {
    b.classList.toggle("on", b.dataset.f === ((q && q.freq) || "daily"));
    b.disabled = !canSwitch;
    b.title = canSwitch ? "" : (q ? "Locked after consent" : "Set a loan amount first");
  });
  if (q) {
    const set = (k, v) => {
      const f = document.querySelector(`#loanCard [data-k="${k}"]`);
      const changed = !lastQuote || f.querySelector(".v").textContent !== v;
      f.querySelector(".v").textContent = v;
      if (changed) { f.classList.remove("flash"); void f.offsetWidth; f.classList.add("flash"); }
    };
    const monthly = q.freq === "monthly";
    $("#instLbl").textContent = monthly ? "Monthly EMI" : "Daily deduction";
    set("amount", inr(q.amount)); set("inst", inr(q.instalment));
    set("tenure", monthly ? `${q.months} months (${q.periods} EMIs)` : `${q.months} months (${q.tenure_days} days)`);
    set("pct", `${q.pct}%`); set("fee", inr(q.fee)); set("net", inr(q.net)); set("total", inr(q.total)); set("apr", `${q.apr}%`);
    const meter = $("#pctMeter");
    meter.className = "meter" + (q.pct > 15 ? " bad" : q.pct > 8 ? " warn" : "");
    meter.firstElementChild.style.width = Math.min(100, q.pct * 4) + "%";
    lastQuote = q;
  } else {
    document.querySelectorAll("#loanCard .field .v").forEach((v, i) => (v.innerHTML = `<span class="empty">${i === 0 ? "Waiting for conversation…" : "—"}</span>`));
    $("#pctMeter").firstElementChild.style.width = "0";
  }

  $("#handoffCard").classList.toggle("hidden", !s.handoff);
  $("#consentCard").classList.toggle("hidden", s.stage !== "consent");
  $("#ackQuote").textContent = s.verbal_ack ? `“${s.verbal_ack}”` : "";
  if (s.stage === "consent") setTimeout(() => $("#otp").focus(), 50);
  $("#doneCard").classList.toggle("hidden", s.stage !== "done");
}

function renderRejection(m) {
  const rj = m.rejection || { reasons: [] };
  const label = { vintage: "Months on Paytm", consistency: "Active days in last 30" };
  $("#reasons").innerHTML = rj.reasons.map((r) => `
    <div class="reason"><div class="lbl"><span>${label[r.key] || r.key}</span><b>${r.have} / ${r.need} needed</b></div>
    <div class="meter bad"><i style="width:${Math.min(100, (r.have / r.need) * 100)}%"></i></div></div>`).join("");
  $("#rjDays").textContent = `~${rj.days_to_eligible} days of daily QR payments`;
  $("#rjOffer").textContent = `up to ${inr(rj.expected_offer)} (estimate)`;
}

function renderKfs() {
  $("#kfs").innerHTML = kfs.clauses.map((c) =>
    `<div class="clause" id="cl-${c.id}"><span class="cid">${c.id}</span><b>${esc(c.title)}</b><div>${esc(c.text)}</div></div>`).join("");
}

function highlight(ids, scrollOnly) {
  if (!scrollOnly) document.querySelectorAll(".clause.hit").forEach((c) => c.classList.remove("hit"));
  ids.forEach((id) => { const c = $(`#cl-${id}`); if (c) c.classList.add("hit", "seen"); });
  const first = ids[0] && $(`#cl-${ids[0]}`);
  if (first) first.parentElement.scrollTo({ top: first.offsetTop - first.parentElement.offsetTop - 4, behavior: "smooth" });
}

function withCites(text) {
  return esc(text).replace(/\[(C\d+)\]/g, (_, c) => `<span class="cite" data-c="${c}" title="Show clause ${c}">${c}</span>`);
}

function note(t) { const n = el("div", "note", t); $("#log").append(n); scrollLog(); }
function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; }
function esc(s) { return s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
function scrollLog() { const l = $("#log"); l.scrollTop = l.scrollHeight; }
function setBusy(b) { $("#send").disabled = b; $("#text").disabled = b; }

// ------------------------------------------------------------ speech (free, in-browser)
let recog = null, listening = false, voices = [];

function setupSpeech() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) {
    $("#mic").disabled = true;
    $("#mic").title = "Voice input needs Chrome or Edge";
    note("Voice input needs Chrome or Edge — you can still type.");
  }
  $("#mic").onclick = () => {
    if (speechSynthesis.speaking) { stopSpeaking(); return; }
    listening ? stopListening() : startListening();
  };
  const load = () => (voices = speechSynthesis.getVoices());
  load();
  speechSynthesis.onvoiceschanged = load;
}

function startListening() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR || busy) return;
  stopSpeaking();
  recog = new SR();
  recog.lang = LOCALE[$("#lang").value];
  recog.interimResults = true;
  recog.continuous = false;
  recog.maxAlternatives = 1;
  let finalText = "";
  recog.onresult = (e) => {
    let interim = "";
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const t = e.results[i][0].transcript;
      e.results[i].isFinal ? (finalText += t) : (interim += t);
    }
    $("#text").value = finalText || interim;
  };
  recog.onerror = (e) => {
    const msg = { "not-allowed": "Microphone permission denied — allow mic access for this page.", "no-speech": "Didn't hear anything — tap the mic and speak.", network: "Speech service needs internet — type instead." }[e.error];
    if (msg) note(msg);
  };
  recog.onend = () => {
    listening = false; $("#mic").classList.remove("listening");
    if (finalText.trim()) sendText(finalText);
  };
  recog.start();
  listening = true; $("#mic").classList.add("listening");
}

function stopListening() { if (recog && listening) recog.stop(); listening = false; $("#mic").classList.remove("listening"); }

function pickVoice(lang) {
  const want = LOCALE[lang];
  const score = (v) => (/(natural|online|google)/i.test(v.name) ? 1 : 0);
  const byLang = (code) => voices.filter((v) => v.lang.replace("_", "-").toLowerCase() === code.toLowerCase()).sort((a, b) => score(b) - score(a))[0];
  return byLang(want) || (lang === "mr" ? byLang("hi-IN") : null) || (lang === "en" ? voices.find((v) => v.lang.startsWith("en")) : null) || byLang("hi-IN");
}

function speak(text, lang, pulseEl) {
  if (!("speechSynthesis" in window)) return;
  stopSpeaking();
  const clean = text.replace(/\[C\d+\]/g, "").replace(/—/g, ", ");
  const parts = clean.match(/[^।.!?]+[।.!?]?/g) || [clean];   // short chunks: Chrome cuts long utterances
  const voice = pickVoice(lang);
  parts.forEach((p, i) => {
    const u = new SpeechSynthesisUtterance(p.trim());
    u.lang = voice ? voice.lang : LOCALE[lang];
    if (voice) u.voice = voice;
    u.rate = lang === "en" ? 1.0 : 0.95;
    if (pulseEl && i === 0) u.onstart = () => pulseEl.classList.add("playing");
    if (pulseEl && i === parts.length - 1) u.onend = () => pulseEl.classList.remove("playing");
    speechSynthesis.speak(u);
  });
}

function stopSpeaking() { if ("speechSynthesis" in window) speechSynthesis.cancel(); $("#sbDevice").classList.remove("playing"); }
