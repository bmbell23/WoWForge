// Inline level entry for slots whose character isn't on the armory yet.
document.querySelectorAll(".manual-level").forEach((input) => {
  const roster = document.querySelector("[data-roster]")?.dataset.roster;
  input.addEventListener("change", async () => {
    const raw = input.value.trim();
    const level = raw === "" ? null : Number(raw);
    if (level !== null && (!Number.isInteger(level) || level < 1 || level > 60)) {
      input.setCustomValidity("Levels run 1 to 60");
      input.reportValidity();
      return;
    }
    input.setCustomValidity("");
    input.disabled = true;
    try {
      const res = await fetch(`/api/v1/rosters/${roster}/slots/${input.dataset.slot}`, {
        method: "PATCH", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ manual_level: level }),
      });
      if (!res.ok) throw new Error(`Error ${res.status}`);
      location.reload();
    } catch (err) {
      input.disabled = false;
      alert(err.message);
    }
  });
});
