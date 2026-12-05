const DAYS = [
  ["Monday", "Lundi"],
  ["Tuesday", "Mardi"],
  ["Wednesday", "Mercredi"],
  ["Thursday", "Jeudi"],
  ["Friday", "Vendredi"],
  ["Saturday", "Samedi"],
  ["Sunday", "Dimanche"],
];
const DAY_LABELS = Object.fromEntries(DAYS);

const filters = { groupId: "", moduleId: "", day: "" };

let canEdit = false;
let columnCount = 6;
let groups = [];
let modules = [];
let editingId = null;
let deletingId = null;
let scheduleModal = null;
let deleteModal = null;
let requestCounter = 0; // pour ignorer les réponses périmées

// ---------- Listes déroulantes ----------

function groupLabel(g) {
  return `${g.group_name} (${g.academic_year})`;
}

function moduleLabel(m) {
  return `${m.module_code} - ${m.module_name}`;
}

function fillSelect(select, placeholder, items, valueOf, labelOf) {
  select.replaceChildren(new Option(placeholder, ""));
  for (const item of items) {
    select.append(new Option(labelOf(item), valueOf(item)));
  }
}

async function loadReferences() {
  const [g, m] = await Promise.all([apiJson("/api/groups"), apiJson("/api/modules")]);
  if (!g.ok || !m.ok) {
    showToast("Impossible de charger les groupes ou les modules", "danger");
  }
  groups = g.ok ? g.data.groups : [];
  modules = m.ok ? m.data.modules : [];

  fillSelect(document.getElementById("filter-group"), "Tous les groupes",
    groups, (x) => x.group_id, groupLabel);
  fillSelect(document.getElementById("filter-module"), "Tous les modules",
    modules, (x) => x.module_id, moduleLabel);
  fillSelect(document.getElementById("filter-day"), "Tous les jours",
    DAYS, (d) => d[0], (d) => d[1]);

  if (canEdit) {
    fillSelect(document.getElementById("schedule-group"), "Choisir un groupe…",
      groups, (x) => x.group_id, groupLabel);
    fillSelect(document.getElementById("schedule-module"), "Choisir un module…",
      modules, (x) => x.module_id, moduleLabel);
    fillSelect(document.getElementById("schedule-day"), "Choisir un jour…",
      DAYS, (d) => d[0], (d) => d[1]);

    // Il faut au moins un groupe et un module pour créer une séance
    const missing = [];
    if (groups.length === 0) missing.push('un groupe (page <a href="/groups" class="alert-link">Groupes</a>)');
    if (modules.length === 0) missing.push('un module (page <a href="/modules" class="alert-link">Modules</a>)');

    const alertBox = document.getElementById("missing-data-alert");
    if (missing.length > 0) {
      alertBox.innerHTML = "Pour programmer une séance, crée d'abord " + missing.join(" et ") + ".";
      alertBox.classList.remove("d-none");
    } else {
      alertBox.classList.add("d-none");
    }
    document.getElementById("add-schedule-btn").disabled = missing.length > 0;
  }
}

// ---------- Liste ----------

async function loadSchedules() {
  const myRequest = ++requestCounter;
  const body = document.getElementById("schedules-body");

  const params = new URLSearchParams();
  if (filters.groupId) params.set("group_id", filters.groupId);
  if (filters.moduleId) params.set("module_id", filters.moduleId);
  if (filters.day) params.set("day", filters.day);

  try {
    const { ok, data } = await apiJson("/api/schedules?" + params.toString());
    if (myRequest !== requestCounter) return;
    if (!ok) {
      body.replaceChildren(messageRow(columnCount, data.message || "Erreur de chargement"));
      return;
    }
    renderSchedules(data.schedules);
  } catch (err) {
    if (myRequest !== requestCounter) return;
    body.replaceChildren(messageRow(columnCount, "Impossible de joindre le serveur"));
  }
}

function renderSchedules(rows) {
  document.getElementById("schedules-count").textContent = rows.length;

  const body = document.getElementById("schedules-body");
  body.replaceChildren();

  if (rows.length === 0) {
    const filtered = filters.groupId || filters.moduleId || filters.day;
    body.append(
      messageRow(columnCount, filtered ? "Aucun résultat" : "Aucune séance programmée pour le moment")
    );
    return;
  }

  for (const s of rows) body.append(buildRow(s));
}

function buildRow(s) {
  const tr = document.createElement("tr");

  const dayTd = cell(DAY_LABELS[s.day_of_week] || s.day_of_week);
  dayTd.className = "fw-semibold";

  const moduleTd = document.createElement("td");
  const code = document.createElement("span");
  code.className = "fw-semibold";
  code.textContent = s.module_code;
  const name = document.createElement("span");
  name.className = "text-muted";
  name.textContent = " " + s.module_name;
  moduleTd.append(code, name);

  tr.append(
    dayTd,
    cell(`${s.start_time} – ${s.end_time}`),
    cell(s.group_name),
    moduleTd,
    cell(s.classroom || "—"),
    cell(s.academic_year)
  );

  if (canEdit) {
    const actions = document.createElement("div");
    actions.className = "d-flex justify-content-end gap-1";
    actions.append(
      actionButton("bi-pencil", "Modifier", "btn-outline-primary", () => openEdit(s)),
      actionButton("bi-trash", "Supprimer", "btn-outline-danger", () => openDelete(s))
    );
    const actionsTd = document.createElement("td");
    actionsTd.append(actions);
    tr.append(actionsTd);
  }
  return tr;
}

// ---------- Ajouter / modifier ----------

function showFormError(message) {
  const box = document.getElementById("schedule-form-error");
  box.textContent = message;
  box.classList.remove("d-none");
}

function fillForm(s) {
  document.getElementById("schedule-form-error").classList.add("d-none");
  // À l'ajout, on présélectionne ce qui est filtré
  document.getElementById("schedule-group").value = s ? String(s.group_id) : filters.groupId;
  document.getElementById("schedule-module").value = s ? String(s.module_id) : filters.moduleId;
  document.getElementById("schedule-day").value = s ? s.day_of_week : filters.day;
  document.getElementById("schedule-start").value = s ? s.start_time : "";
  document.getElementById("schedule-end").value = s ? s.end_time : "";
  document.getElementById("schedule-classroom").value = s && s.classroom ? s.classroom : "";
}

function openCreate() {
  editingId = null;
  document.getElementById("schedule-modal-title").textContent = "Ajouter une séance";
  fillForm(null);
  scheduleModal.show();
}

function openEdit(s) {
  editingId = s.schedule_id;
  document.getElementById("schedule-modal-title").textContent = "Modifier la séance";
  fillForm(s);
  scheduleModal.show();
}

async function saveSchedule(e) {
  e.preventDefault();
  document.getElementById("schedule-form-error").classList.add("d-none");

  const wasEditing = editingId !== null;
  const payload = {
    group_id: document.getElementById("schedule-group").value,
    module_id: document.getElementById("schedule-module").value,
    day_of_week: document.getElementById("schedule-day").value,
    start_time: document.getElementById("schedule-start").value,
    end_time: document.getElementById("schedule-end").value,
    classroom: document.getElementById("schedule-classroom").value,
  };
  const url = wasEditing ? `/api/schedules/${editingId}` : "/api/schedules";
  const method = wasEditing ? "PUT" : "POST";

  const saveBtn = document.getElementById("schedule-save-btn");
  saveBtn.disabled = true;
  try {
    const { ok, data } = await apiJson(url, method, payload);
    if (ok) {
      scheduleModal.hide();
      showToast(wasEditing ? "Séance modifiée" : "Séance ajoutée");
      await loadSchedules();
    } else {
      showFormError(data.message || "Erreur lors de l'enregistrement");
    }
  } catch (err) {
    showFormError("Impossible de joindre le serveur");
  } finally {
    saveBtn.disabled = false;
  }
}

// ---------- Supprimer ----------

function openDelete(s) {
  deletingId = s.schedule_id;
  document.getElementById("delete-schedule-name").textContent =
    `${DAY_LABELS[s.day_of_week]} ${s.start_time}–${s.end_time} · ${s.group_name} · ${s.module_code}`;
  deleteModal.show();
}

async function confirmDelete() {
  if (deletingId === null) return;

  const btn = document.getElementById("confirm-delete-btn");
  btn.disabled = true;
  try {
    const { ok, data } = await apiJson(`/api/schedules/${deletingId}`, "DELETE");
    deleteModal.hide();
    if (ok) {
      showToast("Séance supprimée");
      await loadSchedules();
    } else {
      showToast(data.message || "Suppression impossible", "danger");
    }
  } catch (err) {
    deleteModal.hide();
    showToast("Impossible de joindre le serveur", "danger");
  } finally {
    btn.disabled = false;
    deletingId = null;
  }
}

// ---------- Initialisation ----------

document.addEventListener("DOMContentLoaded", async () => {
  canEdit = document.getElementById("schedules-app").dataset.canEdit === "true";
  columnCount = canEdit ? 7 : 6;

  document.getElementById("filter-group").addEventListener("change", (e) => {
    filters.groupId = e.target.value;
    loadSchedules();
  });
  document.getElementById("filter-module").addEventListener("change", (e) => {
    filters.moduleId = e.target.value;
    loadSchedules();
  });
  document.getElementById("filter-day").addEventListener("change", (e) => {
    filters.day = e.target.value;
    loadSchedules();
  });

  if (canEdit) {
    const modalEl = document.getElementById("schedule-modal");
    scheduleModal = new bootstrap.Modal(modalEl);
    deleteModal = new bootstrap.Modal(document.getElementById("delete-modal"));

    document.getElementById("add-schedule-btn").addEventListener("click", openCreate);
    document.getElementById("schedule-form").addEventListener("submit", saveSchedule);
    document.getElementById("confirm-delete-btn").addEventListener("click", confirmDelete);
  }

  try {
    await loadReferences();
  } catch (err) {
    showToast("Impossible de charger les groupes ou les modules", "danger");
  }
  loadSchedules();
});