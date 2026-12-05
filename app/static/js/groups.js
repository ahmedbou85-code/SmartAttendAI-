let allGroups = [];
let canEdit = false;
let editingId = null;
let deletingId = null;
let groupModal = null;
let deleteModal = null;
let studentsModal = null;

// ---------- Utilitaires d'affichage ----------

function cell(text) {
  const td = document.createElement("td");
  td.textContent = text;
  return td;
}

function messageRow(colspan, text) {
  const tr = document.createElement("tr");
  const td = document.createElement("td");
  td.colSpan = colspan;
  td.className = "text-center text-muted py-4";
  td.textContent = text;
  tr.append(td);
  return tr;
}

function actionButton(icon, title, cls, onClick) {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "btn btn-sm " + cls;
  btn.title = title;
  btn.setAttribute("aria-label", title);
  const i = document.createElement("i");
  i.className = "bi " + icon;
  btn.append(i);
  btn.addEventListener("click", onClick);
  return btn;
}

// Année universitaire en cours : à partir de septembre, la nouvelle année commence
function defaultAcademicYear() {
  const now = new Date();
  const y = now.getFullYear();
  return now.getMonth() >= 8 ? `${y}/${y + 1}` : `${y - 1}/${y}`;
}

// ---------- Liste ----------

async function loadGroups() {
  const body = document.getElementById("groups-body");
  try {
    const { ok, data } = await apiJson("/api/groups");
    if (!ok) {
      body.replaceChildren(messageRow(5, data.message || "Erreur de chargement"));
      return;
    }
    allGroups = data.groups;
    fillYearFilter();
    renderGroups();
  } catch (err) {
    body.replaceChildren(messageRow(5, "Impossible de joindre le serveur"));
  }
}

function fillYearFilter() {
  const select = document.getElementById("filter-year");
  const current = select.value;
  const years = [...new Set(allGroups.map((g) => g.academic_year))].sort().reverse();

  select.replaceChildren(new Option("Toutes les années", ""));
  for (const y of years) select.append(new Option(y, y));
  select.value = years.includes(current) ? current : "";
}

function renderGroups() {
  const q = document.getElementById("search-input").value.trim().toLowerCase();
  const year = document.getElementById("filter-year").value;

  const rows = allGroups.filter(
    (g) =>
      (!q || g.group_name.toLowerCase().includes(q)) &&
      (!year || g.academic_year === year)
  );

  document.getElementById("groups-count").textContent = rows.length;

  const body = document.getElementById("groups-body");
  body.replaceChildren();

  if (rows.length === 0) {
    body.append(
      messageRow(5, allGroups.length === 0 ? "Aucun groupe pour le moment" : "Aucun résultat")
    );
    return;
  }

  for (const g of rows) body.append(buildRow(g));
}

function buildRow(g) {
  const tr = document.createElement("tr");

  const nameTd = cell(g.group_name);
  nameTd.className = "fw-semibold";

  const badge = document.createElement("span");
  badge.className = "badge bg-primary";
  badge.textContent = g.student_count;
  const countTd = document.createElement("td");
  countTd.className = "text-center";
  countTd.append(badge);

  const actions = document.createElement("div");
  actions.className = "d-flex justify-content-end gap-1";
  actions.append(
    actionButton("bi-people", "Voir les étudiants", "btn-outline-secondary", () => openStudents(g))
  );
  if (canEdit) {
    actions.append(
      actionButton("bi-pencil", "Modifier", "btn-outline-primary", () => openEdit(g)),
      actionButton("bi-trash", "Supprimer", "btn-outline-danger", () => openDelete(g))
    );
  }
  const actionsTd = document.createElement("td");
  actionsTd.append(actions);

  tr.append(nameTd, cell(g.academic_year), countTd, cell(g.created_at), actionsTd);
  return tr;
}

// ---------- Ajouter / modifier ----------

function showFormError(message) {
  const box = document.getElementById("group-form-error");
  box.textContent = message;
  box.classList.remove("d-none");
}

function openCreate() {
  editingId = null;
  document.getElementById("group-modal-title").textContent = "Ajouter un groupe";
  document.getElementById("group-form-error").classList.add("d-none");
  document.getElementById("group-name").value = "";
  document.getElementById("group-year").value = defaultAcademicYear();
  groupModal.show();
}

function openEdit(g) {
  editingId = g.group_id;
  document.getElementById("group-modal-title").textContent = "Modifier le groupe";
  document.getElementById("group-form-error").classList.add("d-none");
  document.getElementById("group-name").value = g.group_name;
  document.getElementById("group-year").value = g.academic_year;
  groupModal.show();
}

async function saveGroup(e) {
  e.preventDefault();
  document.getElementById("group-form-error").classList.add("d-none");

  const wasEditing = editingId !== null;
  const payload = {
    group_name: document.getElementById("group-name").value,
    academic_year: document.getElementById("group-year").value,
  };
  const url = wasEditing ? `/api/groups/${editingId}` : "/api/groups";
  const method = wasEditing ? "PUT" : "POST";

  const saveBtn = document.getElementById("group-save-btn");
  saveBtn.disabled = true;
  try {
    const { ok, data } = await apiJson(url, method, payload);
    if (ok) {
      groupModal.hide();
      showToast(wasEditing ? "Groupe modifié" : "Groupe ajouté");
      await loadGroups();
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

function openDelete(g) {
  deletingId = g.group_id;
  document.getElementById("delete-group-name").textContent = g.group_name;
  deleteModal.show();
}

async function confirmDelete() {
  if (deletingId === null) return;

  const btn = document.getElementById("confirm-delete-btn");
  btn.disabled = true;
  try {
    const { ok, data } = await apiJson(`/api/groups/${deletingId}`, "DELETE");
    deleteModal.hide();
    if (ok) {
      showToast("Groupe supprimé");
      await loadGroups();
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

// ---------- Étudiants du groupe ----------

async function openStudents(g) {
  document.getElementById("students-modal-title").textContent =
    "Étudiants du groupe " + g.group_name;
  document.getElementById("students-total").textContent = "";
  const body = document.getElementById("students-body");
  body.replaceChildren(messageRow(4, "Chargement…"));
  studentsModal.show();

  try {
    const { ok, data } = await apiJson(`/api/groups/${g.group_id}/students`);
    if (!ok) {
      body.replaceChildren(messageRow(4, data.message || "Erreur de chargement"));
      return;
    }

    body.replaceChildren();
    if (data.students.length === 0) {
      body.append(messageRow(4, "Aucun étudiant dans ce groupe"));
      return;
    }
    for (const s of data.students) {
      const tr = document.createElement("tr");
      tr.append(
        cell(s.student_code),
        cell(s.last_name),
        cell(s.first_name),
        cell(s.email || "—")
      );
      body.append(tr);
    }
    document.getElementById("students-total").textContent =
      data.students.length + " étudiant(s)";
  } catch (err) {
    body.replaceChildren(messageRow(4, "Impossible de joindre le serveur"));
  }
}

// ---------- Initialisation ----------

document.addEventListener("DOMContentLoaded", () => {
  canEdit = document.getElementById("groups-app").dataset.canEdit === "true";
  studentsModal = new bootstrap.Modal(document.getElementById("students-modal"));

  document.getElementById("search-input").addEventListener("input", renderGroups);
  document.getElementById("filter-year").addEventListener("change", renderGroups);

  if (canEdit) {
    const groupModalEl = document.getElementById("group-modal");
    groupModal = new bootstrap.Modal(groupModalEl);
    deleteModal = new bootstrap.Modal(document.getElementById("delete-modal"));

    groupModalEl.addEventListener("shown.bs.modal", () =>
      document.getElementById("group-name").focus()
    );
    document.getElementById("add-group-btn").addEventListener("click", openCreate);
    document.getElementById("group-form").addEventListener("submit", saveGroup);
    document.getElementById("confirm-delete-btn").addEventListener("click", confirmDelete);
  }

  loadGroups();
});