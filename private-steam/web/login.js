/* global document, fetch, FormData, location */
document.querySelector("form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const out = document.querySelector("#error");
  out.textContent = "Comprobando…";
  try {
    const r = await fetch("login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        password: new FormData(e.target).get("password"),
      }),
    });
    const j = await r.json();
    if (r.ok) location.href = "./";
    else out.textContent = j.error;
  } catch {
    out.textContent = "No se pudo conectar.";
  }
});
