/* global document, fetch, location, navigator, URL, Blob, setInterval */
const $ = (s) => document.querySelector(s),
  esc = (s) =>
    String(s ?? "").replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    );
let library = [],
  tab = "all",
  achievements = [];
async function api(path, options) {
  const r = await fetch(path, options);
  if (r.status === 401) {
    location.href = "login";
    throw Error("Sesión caducada");
  }
  if (!r.ok) throw Error("No se pudo completar la consulta");
  return r.json();
}
const date = (t) =>
  t ? new Date(t * 1000).toLocaleString("es-ES") : "No disponible";
function render() {
  let gs = library.filter((g) =>
    g.name.toLowerCase().includes($("#search").value.toLowerCase()),
  );
  const f = tab === "completed" ? "completed" : $("#filter").value;
  gs = gs.filter(
    (g) =>
      f === "all" ||
      (f === "completed" && g.progress === 100) ||
      (f === "started" && g.progress > 0 && g.progress < 100) ||
      (f === "new" && !g.playtime_forever) ||
      f === g.status ||
      (f === "unavailable" && g.status === "pending"),
  );
  if (tab === "recent") gs = gs.filter((g) => g.playtime_2weeks > 0);
  if (tab === "near")
    gs = gs
      .filter((g) => g.progress > 0 && g.progress < 100)
      .sort((a, b) => a.missing - b.missing);
  else {
    const s = $("#sort").value;
    gs.sort((a, b) =>
      s === "name"
        ? a.name.localeCompare(b.name)
        : s === "hours"
          ? b.playtime_forever - a.playtime_forever
          : s === "progress"
            ? (b.progress ?? -1) - (a.progress ?? -1)
            : s === "missing"
              ? (a.missing ?? Infinity) - (b.missing ?? Infinity)
              : s === "mostMissing"
                ? (b.missing ?? -1) - (a.missing ?? -1)
                : (b.rtime_last_played || 0) - (a.rtime_last_played || 0),
    );
  }
  $("#games").innerHTML =
    gs
      .map(
        (g) =>
          `<button class="game" data-id="${g.appid}"><img loading="lazy" src="${esc(g.cover)}" alt=""><div><h3>${esc(g.name)}</h3><p>AppID ${g.appid} · ${(g.playtime_forever / 60).toFixed(1)} h</p><p>${g.status === "no_achievements" ? "Sin sistema de logros" : g.status === "ok" ? `${g.unlocked}/${g.total} · ${g.missing} pendientes · ${g.progress} %` : "Datos no disponibles / pendientes"}</p><progress max="100" value="${g.progress ?? 0}"></progress><p>Última partida: ${date(g.rtime_last_played)}</p>${g.progress === 100 ? `<p>Último logro: ${date(g.lastAchievement)}</p>` : ""}</div></button>`,
      )
      .join("") || "<p>No hay juegos disponibles con este filtro.</p>";
  document
    .querySelectorAll("[data-id]")
    .forEach((b) => (b.onclick = () => openGame(Number(b.dataset.id))));
}
async function openGame(id) {
  $("#library").hidden = true;
  $("#detail").hidden = false;
  $("#detail").textContent = "Cargando logros…";
  const g = library.find((x) => x.appid === id),
    p = await api(`api/games/${id}/achievements`);
  achievements = p.achievements;
  $("#detail").innerHTML =
    `<button id="back">← Biblioteca</button><h1>${esc(g.name)}</h1><img src="${esc(g.cover)}" alt=""><p>Actualizado: ${date(p.updated)} · Estado: ${esc(p.status)}</p>${p.error ? `<p class="notice">${esc(p.error)}</p>` : ""}<div class="toolbar"><select id="af" aria-label="Filtrar logros"><option value="all">Todos</option><option value="missing">Pendientes</option><option value="completed">Completados</option><option value="hidden">Ocultos</option><option value="rare">Más raros</option><option value="common">Más comunes</option></select><button id="refresh">Actualizar este juego</button><button id="copy">Copiar pendientes</button><button data-export="txt">Texto</button><button data-export="md">Markdown</button><button data-export="json">JSON</button></div><p id="action" role="status"></p><div id="achievements"></div>`;
  $("#back").onclick = () => {
    $("#detail").hidden = true;
    $("#library").hidden = false;
  };
  $("#af").onchange = renderAchievements;
  $("#refresh").onclick = async () => {
    await api(`sync/${id}`, { method: "POST" });
    $("#action").textContent =
      "Actualización solicitada. Vuelve a abrir el juego en unos instantes.";
  };
  $("#copy").onclick = async () => {
    try {
      await navigator.clipboard.writeText(exportText("txt"));
      $("#action").textContent = "Pendientes copiados.";
    } catch {
      $("#action").textContent =
        "El navegador no permitió copiar. Usa la exportación.";
    }
  };
  document.querySelectorAll("[data-export]").forEach(
    (b) =>
      (b.onclick = () => {
        const format = b.dataset.export,
          url = URL.createObjectURL(
            new Blob([exportText(format)], {
              type:
                format === "json"
                  ? "application/json"
                  : "text/plain;charset=utf-8",
            }),
          ),
          a = document.createElement("a");
        a.href = url;
        a.download = `steam-${id}-pendientes.${format}`;
        a.click();
        URL.revokeObjectURL(url);
      }),
  );
  renderAchievements();
}
function exportText(format) {
  const missing = achievements.filter((a) => !a.unlocked);
  return format === "json"
    ? JSON.stringify(missing, null, 2)
    : missing
        .map(
          (a) =>
            `${format === "md" ? "- [ ] " : ""}${a.name} (${a.id})${a.description ? " — " + a.description : ""}`,
        )
        .join("\n");
}
function renderAchievements() {
  const f = $("#af").value;
  let a = achievements.filter((a) =>
    f === "missing"
      ? !a.unlocked
      : f === "completed"
        ? a.unlocked
        : f === "hidden"
          ? a.hidden
          : true,
  );
  if (f === "rare" || f === "common")
    a.sort((x, y) =>
      f === "rare"
        ? (x.globalPercent ?? 101) - (y.globalPercent ?? 101)
        : (y.globalPercent ?? -1) - (x.globalPercent ?? -1),
    );
  $("#achievements").innerHTML =
    a
      .map(
        (a) =>
          `<article class="achievement ${a.unlocked ? "" : "locked"}"><img loading="lazy" src="${esc(a.unlocked ? a.icon : a.iconGray)}" alt=""><div><h3>${esc(a.name)}</h3><p>${esc(a.description || "Steam no proporciona descripción.")}</p><small>${esc(a.id)} · ${a.unlocked ? "Desbloqueado " + date(a.unlockedAt) : "Pendiente"}${a.hidden ? " · Oculto" : ""} · Mundial: ${a.globalPercent == null ? "No disponible" : Number(a.globalPercent).toFixed(1) + " %"}</small></div></article>`,
      )
      .join("") || "<p>No hay logros disponibles con este filtro.</p>";
}
async function load() {
  try {
    const [p, s, gs, recent] = await Promise.all(
      ["profile", "stats", "games", "recent-achievements"].map((x) =>
        api("api/" + x),
      ),
    );
    library = gs;
    $("#profile").innerHTML = p
      ? `<img src="${esc(p.avatarfull)}" alt=""><h1>${esc(p.personaname)}</h1>`
      : "<h1>Tu biblioteca privada</h1>";
    $("#status").textContent = !s.configured
      ? "Falta configurar la Steam Web API Key en el servidor. No hay datos de demostración."
      : `${s.sync.running ? "Sincronizando… " : ""}${s.sync.error || ""} Última sincronización: ${date(s.lastSync)}. Progreso consultado en ${s.coverage} juegos; ${s.unavailable} pendientes o no disponibles.`;
    $("#stats").innerHTML = [
      ["Juegos", s.games],
      ["Horas", s.hours],
      ["Logros", s.unlocked],
      ["Pendientes", s.missing],
      ["100 %", s.completed],
      ["Progreso medio", s.average == null ? "—" : s.average + " %"],
    ]
      .map(
        ([label, n]) =>
          `<div class="metric"><strong>${n}</strong>${label}</div>`,
      )
      .join("");
    $("#recent").innerHTML =
      recent
        .slice(0, 8)
        .map(
          (a) =>
            `<article class="achievement"><div><strong>${esc(a.name)}</strong><p>${esc(a.game)} · ${date(a.unlockedAt)}</p></div></article>`,
        )
        .join("") || "<p>Todavía no hay logros sincronizados.</p>";
    render();
  } catch (e) {
    $("#status").textContent = e.message;
  }
}
$("#search").oninput = render;
$("#filter").onchange = render;
$("#sort").onchange = render;
document.querySelectorAll("[data-tab]").forEach(
  (b) =>
    (b.onclick = () => {
      tab = b.dataset.tab;
      $("#detail").hidden = true;
      $("#library").hidden = false;
      render();
    }),
);
$("#logout").onclick = async () => {
  await api("logout", { method: "POST" });
  location.href = "login";
};
load();
setInterval(() => {
  if ($("#detail").hidden) load();
}, 60000);
