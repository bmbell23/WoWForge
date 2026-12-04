const $ = (s) => document.querySelector(s);
const api = async (url, opts = {}) => {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  const data = res.status === 204 ? null : await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data && data.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? "Check the name and realm." : `Error ${res.status}`);
  }
  return data;
};
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const slug = (s) => (s || "none").toLowerCase().replace(/ /g, "-");

// --- search ------------------------------------------------------------
const find = $("#find"), results = $("#results"), status = $("#find-status");
let timer, seq = 0;

find?.addEventListener("input", () => {
  clearTimeout(timer);
  const q = find.value.trim();
  if (q.length < 2) { results.hidden = true; status.textContent = ""; return; }
  timer = setTimeout(() => search(q), 300);
});

async function search(q) {
  const mine = ++seq;
  status.textContent = "Searching…";
  try {
    const hits = await api(`/api/v1/lookup/search?q=${encodeURIComponent(q)}`);
    if (mine !== seq) return;
    status.textContent = hits.length ? "" : `No Alliance heroes called “${q}” on Raider.IO. Try "Add by hand" below.`;
    results.innerHTML = hits.map((h, i) => `
      <li data-i="${i}" class="cls-${slug(h.character_class)}">
        ${h.thumbnail_url ? `<img src="${esc(h.thumbnail_url)}" alt="">` : `<span class="avatar blank sm">${esc(h.name[0])}</span>`}
        <span><b>${esc(h.name)}</b> <span class="clsline">${esc(h.character_class || "")}</span><br>
        <span class="muted small">${esc(h.realm)} · ${esc(h.region.toUpperCase())}</span></span>
      </li>`).join("");
    results.hidden = !hits.length;
    results.querySelectorAll("li").forEach((li) =>
      li.addEventListener("click", () => importHero(hits[li.dataset.i], li)));
  } catch (e) {
    if (mine === seq) status.textContent = e.message;
  }
}

async function importHero(h, li) {
  li.classList.add("busy");
  status.textContent = `Fetching ${h.name}…`;
  try {
    await api("/api/v1/characters/import", {
      method: "POST",
      body: JSON.stringify({ name: h.name, realm: h.realm_slug, region: h.region }),
    });
    location.reload();
  } catch (e) {
    li.classList.remove("busy");
    status.textContent = e.message;
  }
}

// --- card actions ------------------------------------------------------
document.querySelectorAll(".hero").forEach((card) => {
  const id = card.dataset.id, name = card.querySelector("h2").textContent;
  card.querySelector(".refresh").addEventListener("click", async (e) => {
    e.target.classList.add("spin");
    try { await api(`/api/v1/characters/${id}/refresh`, { method: "POST" }); location.reload(); }
    catch (err) { e.target.classList.remove("spin"); alert(err.message); }
  });
  card.querySelector(".remove").addEventListener("click", async () => {
    if (!confirm(`Remove ${name} from the roster?`)) return;
    await api(`/api/v1/characters/${id}`, { method: "DELETE" });
    card.remove();
  });
});

// --- manual add --------------------------------------------------------
$("#add-character")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const body = Object.fromEntries(new FormData(e.target));
  const mode = e.submitter?.value || "import";
  try {
    await api(mode === "import" ? "/api/v1/characters/import" : "/api/v1/characters",
      { method: "POST", body: JSON.stringify(body) });
    location.reload();
  } catch (err) {
    $("#add-error").textContent = err.message;
  }
});
