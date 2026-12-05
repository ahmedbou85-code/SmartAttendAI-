const state = { page: 1, perPage: 10, q: "", groupId: "" };

let canEdit = false;
let columnCount = 6;
let groups = [];
let editingId = null;
let deletingId = null;
let studentModal = null;
let deleteModal = null;
let requestCounter = 0; // pour ignorer les réponses périmées
let searchTimer = null;

// ---------- Groupes (filtre + formulaire) ----------

function groupLabel(g) {
  return `${g.group_name} (${g.academic_year})`;
}

async function loadGroups() {
  const { ok, data } = await apiJson("/api/groups");
  if (!ok) {
    showToast(data.message || "Impossible de charger les groupes", "danger");
    return;
  }
  groups = data.groups;

  const filter = document.getElementById("filter-group");
  filter.replaceChildren(new Option("Tous les groupes", ""));
  for (const g of groups) filter.append(new Option(groupLabel(g), g.group_id));

  if (canEdit) {
    const select = document.getElementById("student-group");
    select.replaceChildren(new Option("Choisir un groupe…", ""));
    for (const g of groups) select.append(new Option(groupLabel(g), g.group_id));

    const noGroups = groups.length === 0;
    document.getElementById("no-groups-alert").classList.toggle("d-none", !noGroups);
    document.getElementById("add-student-btn").disabled = noGroups;
  }
}

// ---------- Liste ----------

async function loadStudents() {
  const myRequest = ++requestCounter;
  const body = document.getElementById("students-body");

  const params = new URLSearchParams({ page: state.page, per_page: state.perPage });
  if (state.q) params.set("q", state.q);
  if (state.groupId) params.set("group_id", state.groupId);

  try {
    const { ok, data } = await apiJson("/api/students?" + params.toString());
    if (myRequest !== requestCounter) return; // une requête plus récente est partie
    if (!ok) {
      body.replaceChildren(messageRow(columnCount, data.message || "Erreur de chargement"));
      return;
    }
    state.page = data.page;
    renderStudents(data);
    renderPagination(data);
  } catch (err) {
    if (myRequest !== requestCounter) return;
    body.replaceChildren(messageRow(columnCount, "Impossible de joindre le serveur"));
  }
}

function renderStudents(data) {
  const body = document.getElementById("students-body");
  body.replaceChildren();

  document.getElementById("students-count").textContent = data.total;

  if (data.students.length === 0) {
    const filtered = state.q || state.groupId;
    body.append(
      messageRow(columnCount, filtered ? "Aucun résultat" : "Aucun étudiant pour le moment")
    );
    document.getElementById("page-info").textContent = "0 résultat";
    return;
  }

  for (const s of data.students) body.append(buildRow(s));

  const start = (data.page - 1) * data.per_page + 1;
  const end = start + data.students.length - 1;
  document.getElementById("page-info").textContent =
    `Affichage de ${start} à ${end} sur ${data.total}`;
}

function buildRow(s) {
  const tr = document.createElement("tr");

  const codeTd = cell(s.student_code);
  codeTd.className = "fw-semibold";

  const faceBadge = document.createElement("span");
  faceBadge.className = "badge " + (s.has_face ? "bg-success" : "bg-secondary");
  faceBadge.textContent = s.has_face ? "Enregistré" : "Non enregistré";
  const faceTd = document.createElement("td");
  faceTd.append(faceBadge);

  tr.append(
    codeTd,
    cell(s.last_name),
    cell(s.first_name),
    cell(s.email || "—"),
    cell(s.group_name),
    faceTd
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

// ---------- Pagination ----------

function goToPage(page) {
  state.page = page;
  loadStudents();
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
      btn.addEventListener("click", () => goToPage(target));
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
  for (let p = first; p <= last; p++) {
    addItem(String(p), p, { active: p === page });
  }
  if (last < totalPages) {
    if (last < totalPages - 1) addItem("…", 0, { disabled: true });
    addItem(String(totalPages), totalPages);
  }

  addItem("»", page + 1, { disabled: page === totalPages, ariaLabel: "Page suivante" });
}

// ---------- Ajouter / modifier ----------

function showFormError(message) {
  const box = document.getElementById("student-form-error");
  box.textContent = message;
  box.classList.remove("d-none");
}

function fillForm(s) {
  document.getElementById("student-form-error").classList.add("d-none");
  document.getElementById("student-code").value = s ? s.student_code : "";
  document.getElementById("student-last-name").value = s ? s.last_name : "";
  document.getElementById("student-first-name").value = s ? s.first_name : "";
  document.getElementById("student-email").value = s && s.email ? s.email : "";
  // À l'ajout, on présélectionne le groupe du filtre s'il y en a un
  document.getElementById("student-group").value = s
    ? String(s.group_id)
    : state.groupId;
}

function openCreate() {
  editingId = null;
  document.getElementById("student-modal-title").textContent = "Ajouter un étudiant";
  fillForm(null);
  studentModal.show();
}

function openEdit(s) {
  editingId = s.student_id;
  document.getElementById("student-modal-title").textContent = "Modifier l'étudiant";
  fillForm(s);
  studentModal.show();
}

async function saveStudent(e) {
  e.preventDefault();
  document.getElementById("student-form-error").classList.add("d-none");

  const wasEditing = editingId !== null;
  const payload = {
    student_code: document.getElementById("student-code").value,
    last_name: document.getElementById("student-last-name").value,
    first_name: document.getElementById("student-first-name").value,
    email: document.getElementById("student-email").value,
    group_id: document.getElementById("student-group").value,
  };
  const url = wasEditing ? `/api/students/${editingId}` : "/api/students";
  const method = wasEditing ? "PUT" : "POST";

  const saveBtn = document.getElementById("student-save-btn");
  saveBtn.disabled = true;
  try {
    const { ok, data } = await apiJson(url, method, payload);
    if (ok) {
      studentModal.hide();
      showToast(wasEditing ? "Étudiant modifié" : "Étudiant ajouté");
      await loadStudents();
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
  deletingId = s.student_id;
  document.getElementById("delete-student-name").textContent =
    `${s.first_name} ${s.last_name} (${s.student_code})`;
  deleteModal.show();
}

async function confirmDelete() {
  if (deletingId === null) return;

  const btn = document.getElementById("confirm-delete-btn");
  btn.disabled = true;
  try {
    const { ok, data } = await apiJson(`/api/students/${deletingId}`, "DELETE");
    deleteModal.hide();
    if (ok) {
      showToast("Étudiant supprimé");
      await loadStudents();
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
  canEdit = document.getElementById("students-app").dataset.canEdit === "true";
  columnCount = canEdit ? 7 : 6;

  // Recherche : on attend 300 ms après la dernière frappe
  document.getElementById("search-input").addEventListener("input", (e) => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      state.q = e.target.value.trim();
      state.page = 1;
      loadStudents();
    }, 300);
  });

  document.getElementById("filter-group").addEventListener("change", (e) => {
    state.groupId = e.target.value;
    state.page = 1;
    loadStudents();
  });

  document.getElementById("per-page").addEventListener("change", (e) => {
    state.perPage = parseInt(e.target.value, 10);
    state.page = 1;
    loadStudents();
  });

  if (canEdit) {
    const modalEl = document.getElementById("student-modal");
    studentModal = new bootstrap.Modal(modalEl);
    deleteModal = new bootstrap.Modal(document.getElementById("delete-modal"));

    modalEl.addEventListener("shown.bs.modal", () =>
      document.getElementById("student-code").focus()
    );
    document.getElementById("add-student-btn").addEventListener("click", openCreate);
    document.getElementById("student-form").addEventListener("submit", saveStudent);
    document.getElementById("confirm-delete-btn").addEventListener("click", confirmDelete);
  }

  try {
    await loadGroups();
  } catch (err) {
    showToast("Impossible de charger les groupes", "danger");
  }
  loadStudents();
});