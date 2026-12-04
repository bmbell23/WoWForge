document.getElementById("add-character")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const body = Object.fromEntries(new FormData(e.target));
  const res = await fetch("/api/v1/characters", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (res.ok) return location.reload();
  const err = await res.json().catch(() => ({}));
  document.getElementById("add-error").textContent =
    typeof err.detail === "string" ? err.detail : "Couldn't add that hero.";
});
