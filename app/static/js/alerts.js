const TYPE_LABELS = {
  unknown_face: "Visage inconnu",
  liveness_failed: "Échec de vivacité",
  recognition_failed: "Échec de reconnaissance",
  multiple_failed_attempts: "Tentatives multiples",
};
const STATUS_BADGES = {
  new: { label: "Nouvelle", cls: "bg-danger" },
  reviewed: { label: "Vue", cls: "bg-warning text-dark" },
  resolved: { label: "Résolue", cls: "bg-success" },
};
const COLUMN_COUNT = 7;

const state = { page: 1, perPage: 10, status: "", type: "", dateFrom: "", dateTo: "" };
let requestCounter = 0; // pour ignorer les réponses périmées

function setText(id, value) {
  const el = document.getElementById(id);
  if (el) el.textContent = value;
}

function buildParams() {
  const p = new URLSearchParams();
  if (state.status) p.set("status", state.status);
  if (state.type) p.set("type", state.type);
  if (state.dateFrom) p.set("date_from", state.dateFrom);
  if (state.dateTo) p.set("date_to", state.dateTo);
  return p;
}

function hasFilters() {
  return Boolean(state.status || state.type || state.dateFrom || state.dateTo);
}

async function loadAlerts() {
  const myRequest = ++requestCounter;
  const body = document.getElementById("alerts-body");

  const params = buildParams();
  params.set("page", state.page);
  params.set("per_page", state.perPage);

  try {
    const { ok, data } = await apiJson("/api/alerts?" + params.toString());
    if (myRequest !== requestCounter) return;

    if (!ok) {
      body.replaceChildren(messageRow(COLUMN_COUNT, data.message || "Erreur de chargement"));
      document.getElementById("pagination").replaceChildren();
      setText("page-info", "");
      setText("alerts-count", 0);
      return;
    }
    state.page = data.page;
    renderCounts(data.counts);
    renderRows(data);
    renderPagination(data);
    setText("last-update", "Mis à jour à " + new Date().toLocaleTimeString("fr-FR"));
  } catch (err) {
    if (myRequest !== requestCounter) return;
    body.replaceChildren(messageRow(COLUMN_COUNT, "Impossible de joindre le serveur"));
  }
}

function renderCounts(counts) {
  setText("count-new", counts.new);
  setText("count-reviewed", counts.reviewed);
  setText("count-resolved", counts.resolved);
}

function renderRows(data) {
  const body = document.getElementById("alerts-body");
  body.replaceChildren();
  setText("alerts-count", data.total);

  if (data.alerts.length === 0) {
    body.append(messageRow(COLUMN_COUNT,
      hasFilters() ? "Aucun résultat" : "Aucune alerte pour le moment"));
    setText("page-info", "0 résultat");
    return;
  }

  for (const a of data.alerts) body.append(buildRow(a));

  const start = (data.page - 1) * data.per_page + 1;
  const end = start + data.alerts.length - 1;
  setText("page-info", `Affichage de ${start} à ${end} sur ${data.total}`);
}

function buildRow(a) {
  const tr = document.createElement("tr");

  const studentTd = document.createElement("td");
  if (a.student_name) {
    const name = document.createElement("div");
    name.className = "fw-semibold";
    name.textContent = a.student_name;
    const code = document.createElement("small");
    code.className = "text-muted";
    code.textContent = a.student_code;
    studentTd.append(name, code);
  } else {
    studentTd.textContent = "Inconnu";
  }

  const badgeInfo = STATUS_BADGES[a.alert_status] || { label: a.alert_status, cls: "bg-secondary" };
  const badge = document.createElement("span");
  badge.className = "badge " + badgeInfo.cls;
  badge.textContent = badgeInfo.label;
  const statusTd = document.createElement("td");
  statusTd.append(badge);

  const actions = document.createElement("div");
  actions.className = "d-flex justify-content-end gap-1";
  if (a.alert_status === "new") {
    actions.append(actionButton("bi-eye", "Marquer comme vue", "btn-outline-warning",
      () => setStatus(a.alert_id, "reviewed", "Alerte marquée comme vue")));
  }
  if (a.alert_status !== "resolved") {
    actions.append(actionButton("bi-check2-circle", "Marquer comme résolue", "btn-outline-success",
      () => setStatus(a.alert_id, "resolved", "Alerte résolue")));
  } else {
    actions.append(actionButton("bi-arrow-counterclockwise", "Rouvrir", "btn-outline-secondary",
      () => setStatus(a.alert_id, "new", "Alerte rouverte")));
  }
  const actionsTd = document.createElement("td");
  actionsTd.append(actions);

  tr.append(
    cell(a.alert_time),
    cell(TYPE_LABELS[a.alert_type] || a.alert_type),
    studentTd,
    cell(a.confidence !== null ? (a.confidence * 100).toFixed(1) + " %" : "—"),
    cell(a.alert_description || "—"),
    statusTd,
    actionsTd
  );
  return tr;
}

async function setStatus(id, status, message) {
  try {
    const { ok, data } = await apiJson(`/api/alerts/${id}/status`, "PUT", { status });
    if (ok) {
      showToast(message);
      await loadAlerts();
    } else {
      showToast(data.message || "Action impossible", "danger");
    }
  } catch (err) {
    showToast("Impossible de joindre le serveur", "danger");
  }
}

function renderPagination({ page, total_pages: totalPages }) {
  const ul = document.getElementById("pagination");
  ul.replaceChildren();
  if (totalPages <= 1) return;

  const addItem = (label, target, opts = {}) => {
    const li = document.createElement("li");
    li.className =
      "page-item" + (opts.disabled ? " disabled" : "") + (opts.active ? " active" : "");
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "page-link";
    btn.textContent = label;
    btn.disabled = !!opts.disabled;
    if (opts.ariaLabel) btn.setAttribute("aria-label", opts.ariaLabel);
    if (opts.active) btn.setAttribute("aria-current", "page");
    if (!opts.disabled && !opts.active) {
      btn.addEventListener("click", () => {
        state.page = target;
        loadAlerts();
      });
    }
    li.append(btn);
    ul.append(li);
  };

  addItem("«", page - 1, { disabled: page === 1, ariaLabel: "Page précédente" });
  const first = Math.max(1, page - 2);
  const last = Math.min(totalPages, page + 2);
  if (first > 1) {
    addItem("1", 1);
    if (first > 2) addItem("…", 0, { disabled: true });
  }
  for (let p = first; p <= last; p++) addItem(String(p), p, { active: p === page });
  if (last < totalPages) {
    if (last < totalPages - 1) addItem("…", 0, { disabled: true });
    addItem(String(totalPages), totalPages);
  }
  addItem("»", page + 1, { disabled: page === totalPages, ariaLabel: "Page suivante" });
}

document.addEventListener("DOMContentLoaded", () => {
  // Filtres : on revient à la page 1 à chaque changement
  const refilter = () => {
    state.page = 1;
    loadAlerts();
  };
  document.getElementById("filter-status").addEventListener("change", (e) => {
    state.status = e.target.value;
    refilter();
  });
  document.getElementById("filter-type").addEventListener("change", (e) => {
    state.type = e.target.value;
    refilter();
  });
  document.getElementById("date-from").addEventListener("change", (e) => {
    state.dateFrom = e.target.value;
    refilter();
  });
  document.getElementById("date-to").addEventListener("change", (e) => {
    state.dateTo = e.target.value;
    refilter();
  });
  document.getElementById("per-page").addEventListener("change", (e) => {
    state.perPage = parseInt(e.target.value, 10);
    refilter();
  });
  document.getElementById("reset-btn").addEventListener("click", () => {
    for (const id of ["filter-status", "filter-type", "date-from", "date-to"]) {
      document.getElementById(id).value = "";
    }
    state.status = state.type = state.dateFrom = state.dateTo = "";
    refilter();
  });

  loadAlerts();
  setInterval(loadAlerts, 30000); // rafraîchissement automatique
});