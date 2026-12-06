// Wrapped so `$` here never clobbers jQuery's global `$` (the 3D viewer needs it).
(() => {
const $ = (s) => document.querySelector(s);
const api = async (url, opts = {}) => {
  const res = await fetch(url, { headers: { "Content-Type": "application/json" }, ...opts });
  const data = res.status === 204 ? null : await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data && data.detail;
    throw new Error(typeof d === "string" ? d
      : Array.isArray(d) ? "Names are a first name and a surname, letters only." : `Error ${res.status}`);
  }
  return data;
};

// "Flintt Fireforge" -> {name, surname}
const splitName = (full) => {
  const parts = full.trim().split(/\s+/);
  return parts.length === 2 ? { name: parts[0], surname: parts[1] } : null;
};

// --- find --------------------------------------------------------------
$("#finder")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = Object.fromEntries(new FormData(e.target));
  const status = $("#find-status");
  const isUrl = /^https?:\/\//i.test(f.full.trim());
  const n = isUrl ? { url: f.full.trim() } : splitName(f.full);
  if (!n) { status.textContent = "Type the first name and surname, e.g. Flintt Fireforge, or paste an armory link."; return; }
  const btn = e.target.querySelector("button");
  btn.disabled = true;
  status.textContent = `Asking the armory for ${n.url ? "that hero" : n.name + " " + n.surname}…`;
  try {
    await api("/api/v1/characters/lookup", { method: "POST", body: JSON.stringify({ ...n, region: f.region }) });
    location.reload();
  } catch (err) {
    status.textContent = err.message;
    btn.disabled = false;
  }
});

// --- card actions ------------------------------------------------------
document.querySelectorAll(".hero").forEach((card) => {
  const id = card.dataset.id, name = card.querySelector("h2").textContent.trim();
  card.querySelector(".refresh")?.addEventListener("click", async (e) => {
    e.target.classList.add("spin");
    try { await api(`/api/v1/characters/${id}/refresh`, { method: "POST" }); location.reload(); }
    catch (err) { e.target.classList.remove("spin"); alert(err.message); }
  });
  card.querySelector(".remove")?.addEventListener("click", async () => {
    if (!confirm(`Remove ${name} from the roster?`)) return;
    await api(`/api/v1/characters/${id}`, { method: "DELETE" });
    card.remove();
  });
});

// --- manual add --------------------------------------------------------
$("#add-character")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/v1/characters", { method: "POST", body: JSON.stringify(Object.fromEntries([...new FormData(e.target)].filter(([, v]) => v !== ""))) });
    location.reload();
  } catch (err) {
    $("#add-error").textContent = err.message;
  }
});

})();
