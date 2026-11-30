/* Read-only list of all questions and answers.
   Leak protection: nothing is fetched until the operator presses "Show"; hiding (button, Esc, inactivity,
   tab switch) removes the content from the page AND drops the data, so it is not left in the DOM or memory. */
const $ = id => document.getElementById(id);
const AUTOHIDE_S = Math.min(600, Math.max(3, parseInt(Q.get("autohide") || "60", 10) || 60));
let DATA = null, shown = false, idleLeft = 0, tick = null, contentLang = "", tab = null;   // tab: round shown

$("back").href = "/control" + (TOKEN ? `?token=${encodeURIComponent(TOKEN)}` : "");

async function fetchQuestions(lang) {
  const r = await fetch("/api/questions" + (lang ? `?lang=${encodeURIComponent(lang)}` : "") + (TOKEN ? `${lang ? "&" : "?"}token=${encodeURIComponent(TOKEN)}` : ""), { cache: "no-store" });
  if (!r.ok) throw new Error(r.status === 401 ? "err.unauthorized" : "err.network");
  return r.json();
}
function render() {
  if (!shown || !DATA) return;
  $("p-opts").textContent = t("ctl.options", { n: DATA.max_options });
  const sel = $("lang");
  sel.innerHTML = DATA.languages.map(l => `<option value="${esc(l)}" ${l === DATA.lang ? "selected" : ""}>${esc(l)}</option>`).join("");
  sel.disabled = false;
  // one tab per round (opens on the round being played); a quiz without rounds is a plain list
  const rounds = [];
  DATA.questions.forEach(q => { if (!rounds[q.round]) rounds[q.round] = { name: q.round_name, n: 0 }; rounds[q.round].n++; });
  const multi = rounds.length > 1;
  if (tab === null || !rounds[tab]) {
    const now = DATA.questions[Math.max(0, DATA.cursor)];
    tab = now ? now.round : 0;
  }
  const tabs = multi ? `<div class="tabs" role="tablist">${rounds.map((r, i) => `<button class="tab" role="tab" data-tab="${i}" aria-selected="${i === tab}">${esc(r.name)} <span class="muted">(${r.n})</span></button>`).join("")}</div>` : "";
  $("list").innerHTML = tabs + DATA.questions.filter(q => !multi || q.round === tab).map(q => {
    const meta = [q.category, t("q.meta", { s: q.time_s, p: q.points, n: q.penalty })].filter(Boolean).join(" · ");
    const ans = q.answers.map((a, i) => `<li class="${i === q.correct ? "right" : ""}"><span class="key">${LETTERS[i]}</span><span>${esc(a)}</span>${i === q.correct ? `<b class="tick" title="${esc(t("q.correct"))}">✓ ${esc(t("q.correct"))}</b>` : ""}</li>`).join("");
    return `<article class="qcard ${q.too_many_options ? "toomany" : ""}">
      <div class="qhead"><span class="qnum">${q.index + 1}</span><span class="muted">${esc(meta)}</span>${q.too_many_options ? `<span class="pill bad">${esc(t("q.too_many", { n: DATA.max_options }))}</span>` : ""}</div>
      <h2>${esc(q.text)}</h2><ol class="qans">${ans}</ol>${q.explanation ? `<p class="muted">${esc(q.explanation)}</p>` : ""}</article>`;
  }).join("");
}
$("list").addEventListener("click", ev => {
  const b = ev.target.closest("[data-tab]");
  if (b) { tab = +b.dataset.tab; render(); }
});
function paintState() {
  $("toggle").textContent = t(shown ? "q.hide" : "q.show");
  $("toggle").classList.toggle("primary", !shown);
  $("list").classList.toggle("hidden", !shown);
  $("veil").classList.toggle("hidden", shown);
  $("note").textContent = shown ? t("q.autohide", { s: idleLeft }) : t("q.warning");
}
function hide() {
  shown = false; DATA = null;
  clearInterval(tick); tick = null;
  $("list").innerHTML = "";                       // content gone from the DOM, not just invisible
  const sel = $("lang"); sel.innerHTML = ""; sel.disabled = true;
  $("p-opts").textContent = "";
  paintState();
}
function touch() { if (shown) { idleLeft = AUTOHIDE_S; paintState(); } }
async function show(lang) {
  try {
    DATA = await fetchQuestions(lang);
  } catch (e) { $("note").textContent = t(e.message); return; }
  shown = true; idleLeft = AUTOHIDE_S;
  if (DATA.lang !== CUR_LANG) await loadLang(DATA.lang);
  render(); paintState();
  clearInterval(tick);
  tick = setInterval(() => { idleLeft--; if (idleLeft <= 0) hide(); else paintState(); }, 1000);
}
$("toggle").onclick = () => (shown ? hide() : show());
$("lang").onchange = () => show($("lang").value);
["mousemove", "keydown", "scroll", "touchstart", "click", "wheel"].forEach(ev => window.addEventListener(ev, touch, { passive: true }));
window.addEventListener("keydown", e => { if (e.key === "Escape") hide(); });
document.addEventListener("visibilitychange", () => { if (document.hidden) hide(); });
(async function () { await loadLang("it"); paintState(); })();
