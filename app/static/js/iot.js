const REFRESH_MS = 5000;
let requestCounter = 0; // pour ignorer les réponses périmées

function setText(id, value) {
  const el = document.getElementById(id);
  if (el) el.textContent = value;
}

async function loadStatus() {
  const myRequest = ++requestCounter;
  try {
    const { ok, data } = await apiJson("/api/iot/status");
    if (myRequest !== requestCounter) return;

    if (!ok) {
      const message = data.message || "Erreur de chargement";
      document.getElementById("devices-body").replaceChildren(messageRow(4, message));
      document.getElementById("events-body").replaceChildren(messageRow(3, message));
      return;
    }
    renderCounters(data);
    renderDevices(data);
    renderEvents(data);
    setText("last-update", "Mis à jour à " + new Date().toLocaleTimeString("fr-FR"));
  } catch (err) {
    if (myRequest !== requestCounter) return;
    document.getElementById("devices-body")
      .replaceChildren(messageRow(4, "Impossible de joindre le serveur"));
    document.getElementById("events-body")
      .replaceChildren(messageRow(3, "Impossible de joindre le serveur"));
  }
}

function renderCounters(data) {
  setText("count-online", `${data.online_count} / ${data.devices.length}`);
  setText("count-today", data.today_count);
  setText("last-detection", data.events.length ? data.events[0].detected_at : "Aucune");
  setText("offline-hint",
    `Un appareil est « hors ligne » sans signal depuis ${data.offline_after_seconds} secondes.`);
}

function renderDevices(data) {
  const body = document.getElementById("devices-body");
  body.replaceChildren();
  setText("devices-count", data.devices.length);

  if (data.devices.length === 0) {
    body.append(messageRow(4, "Aucun appareil : il apparaît dès son premier signal"));
    return;
  }

  for (const d of data.devices) {
    const nameTd = document.createElement("td");
    const name = document.createElement("div");
    name.className = "fw-semibold";
    name.textContent = d.device_name;
    nameTd.append(name);
    if (d.device_name !== d.device_code) {
      const code = document.createElement("small");
      code.className = "text-muted";
      code.textContent = d.device_code;
      nameTd.append(code);
    }

    const badge = document.createElement("span");
    badge.className = "badge " + (d.online ? "bg-success" : "bg-secondary");
    badge.textContent = d.online ? "En ligne" : "Hors ligne";
    const statusTd = document.createElement("td");
    statusTd.append(badge);

    const tr = document.createElement("tr");
    tr.append(nameTd, cell(d.location || "—"), cell(d.last_seen || "Jamais"), statusTd);
    body.append(tr);
  }
}

function renderEvents(data) {
  const body = document.getElementById("events-body");
  body.replaceChildren();

  if (data.events.length === 0) {
    body.append(messageRow(3, "Aucune détection pour le moment"));
    return;
  }

  for (const e of data.events) {
    const tr = document.createElement("tr");
    tr.append(
      cell(e.detected_at),
      cell(e.device_name),
      cell(e.distance_m !== null ? e.distance_m.toFixed(2) + " m" : "—")
    );
    body.append(tr);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  loadStatus();
  setInterval(loadStatus, REFRESH_MS); // rafraîchissement automatique
});
