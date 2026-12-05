const DAY_NAMES = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const DAY_LABELS = {
  Monday: "Lundi", Tuesday: "Mardi", Wednesday: "Mercredi", Thursday: "Jeudi",
  Friday: "Vendredi", Saturday: "Samedi", Sunday: "Dimanche",
};
const STATUS_BADGES = {
  present: { label: "Présent", cls: "bg-success" },
  late: { label: "Retard", cls: "bg-warning text-dark" },
  absent: { label: "Absent", cls: "bg-danger" },
};
const METHOD_LABELS = { face_recognition: "Reconnaissance faciale", manual: "Manuel" };

const state = {
  page: 1, perPage: 10, q: "", groupId: "", moduleId: "",
  dateFrom: "", dateTo: "", status: "",
};

let canDelete = false;
let checkoutEnabled = false;
let columnCount = 8;
let requestCounter = 0; // pour ignorer les réponses périmées
let searchTimer = null;
let editingId = null;
let deletingId = null;
let recordModal = null;
let absentModal = null;
let editModal = null;
let deleteModal = null;
let syncRecordFields = () => {};
let syncEditFields = () => {};
const sessionsCache = {}; // jour de la semaine -> séances

// ---------- Utilitaires ----------

function setText(id, value) {
  const el = document.getElementById(id);
  if (el) el.textContent = value;
}

function showFormError(id, message) {
  const box = document.getElementById(id);
  box.textContent = message;
  box.classList.remove("d-none");
}

function hideFormError(id) {
  document.getElementById(id).classList.add("d-none");
}

// Date locale du navigateur (toISOString donnerait la date UTC)
function todayISO() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function fillOptions(select, placeholder, items, valueOf, labelOf) {
  select.replaceChildren(new Option(placeholder, ""));
  for (const item of items) select.append(new Option(labelOf(item), valueOf(item)));
}

// Désactive les champs d'heure quand le statut est « Absent »
function bindAbsentToggle(statusId, inputIds) {
  const select = document.getElementById(statusId);
  const apply = () => {
    const absent = select.value === "absent";
    for (const id of inputIds) {
      const input = document.getElementById(id);
      input.disabled = absent;
      if (absent) input.value = "";
    }
  };
  select.addEventListener("change", apply);
  return apply;
}

// ---------- Filtres (groupes et modules) ----------

async function loadFilters() {
  const [g, m] = await Promise.all([apiJson("/api/groups"), apiJson("/api/modules")]);
  if (!g.ok || !m.ok) {
    showToast("Impossible de charger les groupes ou les modules", "danger");
  }
  fillOptions(document.getElementById("filter-group"), "Tous les groupes",
    g.ok ? g.data.groups : [], (x) => x.group_id,
    (x) => `${x.group_name} (${x.academic_year})`);
  fillOptions(document.getElementById("filter-module"), "Tous les modules",
    m.ok ? m.data.modules : [], (x) => x.module_id,
    (x) => `${x.module_code} - ${x.module_name}`);
}

// ---------- Liste et statistiques ----------

function buildParams() {
  const p = new URLSearchParams();
  if (state.q) p.set("q", state.q);
  if (state.groupId) p.set("group_id", state.groupId);
  if (state.moduleId) p.set("module_id", state.moduleId);
  if (state.dateFrom) p.set("date_from", state.dateFrom);
  if (state.dateTo) p.set("date_to", state.dateTo);
  if (state.status) p.set("status", state.status);
  return p;
}

function hasFilters() {
  return Boolean(state.q || state.groupId || state.moduleId ||
    state.dateFrom || state.dateTo || state.status);
}

async function loadAttendance() {
  const myRequest = ++requestCounter;
  const body = document.getElementById("attendance-body");

  const listParams = buildParams();
  listParams.set("page", state.page);
  listParams.set("per_page", state.perPage);

  try {
    const [list, stats] = await Promise.all([
      apiJson("/api/attendance?" + listParams.toString()),
      apiJson("/api/attendance/statistics?" + buildParams().toString()),
    ]);
    if (myRequest !== requestCounter) return; // une requête plus récente est partie

    if (!list.ok) {
      body.replaceChildren(messageRow(columnCount, list.data.message || "Erreur de chargement"));
      document.getElementById("pagination").replaceChildren();
      setText("page-info", "");
      setText("attendance-count", 0);
      renderStats(null);
      return;
    }
    state.page = list.data.page;
    renderRows(list.data);
    renderPagination(list.data);
    renderStats(stats.ok ? stats.data : null);
  } catch (err) {
    if (myRequest !== requestCounter) return;
    body.replaceChildren(messageRow(columnCount, "Impossible de joindre le serveur"));
  }
}

function renderStats(s) {
  setText("stat-total", s ? s.total : "–");
  setText("stat-present", s ? s.present : "–");
  setText("stat-late", s ? s.late : "–");
  setText("stat-absent", s ? s.absent : "–");
  setText("stat-rate", s && s.attendance_rate !== null ? s.attendance_rate + " %" : "–");
}

function renderRows(data) {
  const body = document.getElementById("attendance-body");
  body.replaceChildren();
  setText("attendance-count", data.total);

  if (data.attendance.length === 0) {
    body.append(messageRow(columnCount,
      hasFilters() ? "Aucun résultat" : "Aucune présence enregistrée pour le moment"));
    setText("page-info", "0 résultat");
    return;
  }

  for (const r of data.attendance) body.append(buildRow(r));

  const start = (data.page - 1) * data.per_page + 1;
  const end = start + data.attendance.length - 1;
  setText("page-info", `Affichage de ${start} à ${end} sur ${data.total}`);
}

function buildRow(r) {
  const tr = document.createElement("tr");

  const studentTd = document.createElement("td");
  const name = document.createElement("div");
  name.className = "fw-semibold";
  name.textContent = `${r.last_name} ${r.first_name}`;
  const code = document.createElement("small");
  code.className = "text-muted";
  code.textContent = r.student_code;
  studentTd.append(name, code);

  const sessionTd = document.createElement("td");
  const moduleLine = document.createElement("div");
  moduleLine.textContent = r.module_code;
  moduleLine.title = r.module_name;
  const time = document.createElement("small");
  time.className = "text-muted";
  time.textContent = `${r.start_time} – ${r.end_time}`;
  sessionTd.append(moduleLine, time);

  const badgeInfo = STATUS_BADGES[r.status] || { label: r.status, cls: "bg-secondary" };
  const badge = document.createElement("span");
  badge.className = "badge " + badgeInfo.cls;
  badge.textContent = badgeInfo.label;
  const statusTd = document.createElement("td");
  statusTd.append(badge);

  tr.append(cell(r.date_label), studentTd, cell(r.group_name), sessionTd,
    cell(r.check_in || "—"));
  if (checkoutEnabled) tr.append(cell(r.check_out || "—"));
  tr.append(statusTd, cell(METHOD_LABELS[r.record_method] || r.record_method || "—"));

  const actions = document.createElement("div");
  actions.className = "d-flex justify-content-end gap-1";
  actions.append(actionButton("bi-pencil", "Modifier", "btn-outline-primary", () => openEdit(r)));
  if (canDelete) {
    actions.append(actionButton("bi-trash", "Supprimer", "btn-outline-danger", () => openDelete(r)));
  }
  const actionsTd = document.createElement("td");
  actionsTd.append(actions);
  tr.append(actionsTd);
  return tr;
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
        loadAttendance();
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

// ---------- Séances d'une date (listes déroulantes) ----------

function sessionLabel(s) {
  return `${s.start_time}–${s.end_time} · ${s.group_name} · ${s.module_code}` +
    (s.classroom ? ` · ${s.classroom}` : "");
}

async function loadSessions(dateStr, select) {
  select.dataset.date = dateStr;
  if (!dateStr) {
    select.replaceChildren(new Option("Choisir d'abord une date", ""));
    return;
  }
  select.replaceChildren(new Option("Chargement…", ""));

  // Les séances sont définies par jour de la semaine : on déduit le jour de la date
  const day = DAY_NAMES[new Date(dateStr + "T00:00:00").getDay()];

  if (!sessionsCache[day]) {
    try {
      const { ok, data } = await apiJson("/api/schedules?day=" + day);
      if (!ok) {
        select.replaceChildren(new Option(data.message || "Erreur de chargement", ""));
        return;
      }
      sessionsCache[day] = data.schedules;
    } catch (err) {
      select.replaceChildren(new Option("Impossible de joindre le serveur", ""));
      return;
    }
  }
  if (select.dataset.date !== dateStr) return; // la date a changé entre-temps

  const list = sessionsCache[day];
  select.replaceChildren();
  if (list.length === 0) {
    select.append(new Option(`Aucune séance programmée le ${DAY_LABELS[day].toLowerCase()}`, ""));
    return;
  }
  select.append(new Option("Choisir une séance…", ""));
  for (const s of list) {
    const opt = new Option(sessionLabel(s), s.schedule_id);
    opt.dataset.groupId = s.group_id;
    select.append(opt);
  }
}

// ---------- Enregistrer une présence ----------

function resetStudentSelect() {
  const select = document.getElementById("record-student");
  select.dataset.group = "";
  select.replaceChildren(new Option("Choisir d'abord une séance", ""));
}

async function loadStudentsForSession() {
  const sessionSelect = document.getElementById("record-session");
  const studentSelect = document.getElementById("record-student");
  const opt = sessionSelect.selectedOptions[0];
  const groupId = opt && opt.dataset.groupId ? opt.dataset.groupId : "";

  if (!groupId) {
    resetStudentSelect();
    return;
  }
  studentSelect.dataset.group = groupId;
  studentSelect.replaceChildren(new Option("Chargement…", ""));

  try {
    const { ok, data } = await apiJson(`/api/groups/${groupId}/students`);
    if (studentSelect.dataset.group !== groupId) return;
    if (!ok) {
      studentSelect.replaceChildren(new Option(data.message || "Erreur de chargement", ""));
      return;
    }
    if (data.students.length === 0) {
      studentSelect.replaceChildren(new Option("Aucun étudiant dans ce groupe", ""));
      return;
    }
    fillOptions(studentSelect, "Choisir un étudiant…", data.students,
      (s) => s.student_id, (s) => `${s.last_name} ${s.first_name} (${s.student_code})`);
  } catch (err) {
    studentSelect.replaceChildren(new Option("Impossible de joindre le serveur", ""));
  }
}

async function openRecord() {
  hideFormError("record-form-error");
  const dateInput = document.getElementById("record-date");
  dateInput.max = todayISO();
  dateInput.value = todayISO();
  document.getElementById("record-status").value = "auto";
  document.getElementById("record-time").value = "";
  syncRecordFields();
  resetStudentSelect();
  recordModal.show();
  await loadSessions(dateInput.value, document.getElementById("record-session"));
}

async function saveRecord(e) {
  e.preventDefault();
  hideFormError("record-form-error");

  const payload = {
    student_id: document.getElementById("record-student").value,
    schedule_id: document.getElementById("record-session").value,
    attendance_date: document.getElementById("record-date").value,
    status: document.getElementById("record-status").value,
    check_in_time: document.getElementById("record-time").value,
  };

  const btn = document.getElementById("record-save-btn");
  btn.disabled = true;
  try {
    const { ok, data } = await apiJson("/api/attendance", "POST", payload);
    if (ok) {
      recordModal.hide();
      showToast(data.updated
        ? "Présence mise à jour (l'étudiant était marqué absent)"
        : "Présence enregistrée");
      state.page = 1;
      await loadAttendance();
    } else {
      showFormError("record-form-error", data.message || "Erreur lors de l'enregistrement");
    }
  } catch (err) {
    showFormError("record-form-error", "Impossible de joindre le serveur");
  } finally {
    btn.disabled = false;
  }
}

// ---------- Marquer les absents ----------

async function openAbsent() {
  hideFormError("absent-form-error");
  const dateInput = document.getElementById("absent-date");
  dateInput.max = todayISO();
  dateInput.value = todayISO();
  absentModal.show();
  await loadSessions(dateInput.value, document.getElementById("absent-session"));
}

async function saveAbsent(e) {
  e.preventDefault();
  hideFormError("absent-form-error");

  const payload = {
    schedule_id: document.getElementById("absent-session").value,
    attendance_date: document.getElementById("absent-date").value,
  };

  const btn = document.getElementById("absent-save-btn");
  btn.disabled = true;
  try {
    const { ok, data } = await apiJson("/api/attendance/mark-absent", "POST", payload);
    if (ok) {
      absentModal.hide();
      if (data.marked > 0) {
        showToast(`${data.marked} absent(s) enregistré(s)`);
      } else {
        showToast("Aucun nouvel absent : tous les étudiants ont déjà une présence", "info");
      }
      state.page = 1;
      await loadAttendance();
    } else {
      showFormError("absent-form-error", data.message || "Erreur lors de l'enregistrement");
    }
  } catch (err) {
    showFormError("absent-form-error", "Impossible de joindre le serveur");
  } finally {
    btn.disabled = false;
  }
}

// ---------- Modifier ----------

function openEdit(r) {
  editingId = r.attendance_id;
  hideFormError("edit-form-error");
  setText("edit-info",
    `${r.last_name} ${r.first_name} (${r.student_code}) · ${r.module_code} · ` +
    `${r.date_label} · ${r.start_time}–${r.end_time}`);
  document.getElementById("edit-status").value = r.status;
  document.getElementById("edit-in").value = r.check_in || "";
  if (checkoutEnabled) document.getElementById("edit-out").value = r.check_out || "";
  syncEditFields();
  editModal.show();
}

async function saveEdit(e) {
  e.preventDefault();
  hideFormError("edit-form-error");

  const payload = {
    status: document.getElementById("edit-status").value,
    check_in_time: document.getElementById("edit-in").value,
  };
  if (checkoutEnabled) payload.check_out_time = document.getElementById("edit-out").value;

  const btn = document.getElementById("edit-save-btn");
  btn.disabled = true;
  try {
    const { ok, data } = await apiJson(`/api/attendance/${editingId}`, "PUT", payload);
    if (ok) {
      editModal.hide();
      showToast("Présence modifiée");
      await loadAttendance();
    } else {
      showFormError("edit-form-error", data.message || "Erreur lors de l'enregistrement");
    }
  } catch (err) {
    showFormError("edit-form-error", "Impossible de joindre le serveur");
  } finally {
    btn.disabled = false;
  }
}

// ---------- Supprimer ----------

function openDelete(r) {
  deletingId = r.attendance_id;
  setText("delete-info", `${r.first_name} ${r.last_name} · ${r.module_code} · ${r.date_label}`);
  deleteModal.show();
}

async function confirmDelete() {
  if (deletingId === null) return;

  const btn = document.getElementById("confirm-delete-btn");
  btn.disabled = true;
  try {
    const { ok, data } = await apiJson(`/api/attendance/${deletingId}`, "DELETE");
    deleteModal.hide();
    if (ok) {
      showToast("Présence supprimée");
      await loadAttendance();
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
  const app = document.getElementById("attendance-app");
  canDelete = app.dataset.canDelete === "true";
  checkoutEnabled = app.dataset.checkout === "true";
  columnCount = checkoutEnabled ? 9 : 8;

  // Modales
  recordModal = new bootstrap.Modal(document.getElementById("record-modal"));
  absentModal = new bootstrap.Modal(document.getElementById("absent-modal"));
  editModal = new bootstrap.Modal(document.getElementById("edit-modal"));
  if (canDelete) {
    deleteModal = new bootstrap.Modal(document.getElementById("delete-modal"));
    document.getElementById("confirm-delete-btn").addEventListener("click", confirmDelete);
  }

  syncRecordFields = bindAbsentToggle("record-status", ["record-time"]);
  syncEditFields = bindAbsentToggle("edit-status",
    checkoutEnabled ? ["edit-in", "edit-out"] : ["edit-in"]);

  document.getElementById("add-attendance-btn").addEventListener("click", openRecord);
  document.getElementById("absent-btn").addEventListener("click", openAbsent);
  document.getElementById("record-form").addEventListener("submit", saveRecord);
  document.getElementById("absent-form").addEventListener("submit", saveAbsent);
  document.getElementById("edit-form").addEventListener("submit", saveEdit);

  document.getElementById("record-date").addEventListener("change", async (e) => {
    resetStudentSelect();
    await loadSessions(e.target.value, document.getElementById("record-session"));
  });
  document.getElementById("record-session").addEventListener("change", loadStudentsForSession);
  document.getElementById("absent-date").addEventListener("change", (e) =>
    loadSessions(e.target.value, document.getElementById("absent-session"))
  );

  // Filtres : on revient à la page 1 à chaque changement
  const refilter = () => {
    state.page = 1;
    loadAttendance();
  };
  document.getElementById("search-input").addEventListener("input", (e) => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      state.q = e.target.value.trim();
      refilter();
    }, 300);
  });
  document.getElementById("filter-group").addEventListener("change", (e) => {
    state.groupId = e.target.value;
    refilter();
  });
  document.getElementById("filter-module").addEventListener("change", (e) => {
    state.moduleId = e.target.value;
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
  document.getElementById("filter-status").addEventListener("change", (e) => {
    state.status = e.target.value;
    refilter();
  });
  document.getElementById("per-page").addEventListener("change", (e) => {
    state.perPage = parseInt(e.target.value, 10);
    refilter();
  });
  document.getElementById("reset-btn").addEventListener("click", () => {
    for (const id of ["search-input", "filter-group", "filter-module",
      "date-from", "date-to", "filter-status"]) {
      document.getElementById(id).value = "";
    }
    state.q = state.groupId = state.moduleId = "";
    state.dateFrom = state.dateTo = state.status = "";
    refilter();
  });

  try {
    await loadFilters();
  } catch (err) {
    showToast("Impossible de charger les filtres", "danger");
  }
  loadAttendance();
});