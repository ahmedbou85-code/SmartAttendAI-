let allModules = [];
let canEdit = false;
let columnCount = 6;
let editingId = null;
let deletingId = null;
let moduleModal = null;
let deleteModal = null;

// ---------- Liste ----------

async function loadModules() {
  const body = document.getElementById("modules-body");
  try {
    const { ok, data } = await apiJson("/api/modules");
    if (!ok) {
      body.replaceChildren(messageRow(columnCount, data.message || "Erreur de chargement"));
      return;
    }
    allModules = data.modules;
    fillSemesterFilter();
    renderModules();
  } catch (err) {
    body.replaceChildren(messageRow(columnCount, "Impossible de joindre le serveur"));
  }
}

function fillSemesterFilter() {
  const select = document.getElementById("filter-semester");
  const current = select.value;
  const semesters = [
    ...new Set(allModules.map((m) => m.semester).filter(Boolean)),
  ].sort((a, b) => a.localeCompare(b, "fr", { numeric: true }));

  select.replaceChildren(new Option("Tous les semestres", ""));
  for (const s of semesters) select.append(new Option(s, s));
  select.value = semesters.includes(current) ? current : "";
}

function renderModules() {
  const q = document.getElementById("search-input").value.trim().toLowerCase();
  const semester = document.getElementById("filter-semester").value;

  const rows = allModules.filter(
    (m) =>
      (!q ||
        m.module_code.toLowerCase().includes(q) ||
        m.module_name.toLowerCase().includes(q)) &&
      (!semester || m.semester === semester)
  );

  document.getElementById("modules-count").textContent = rows.length;

  const body = document.getElementById("modules-body");
  body.replaceChildren();

  if (rows.length === 0) {
    body.append(
      messageRow(columnCount, allModules.length === 0 ? "Aucun module pour le moment" : "Aucun résultat")
    );
    return;
  }

  for (const m of rows) body.append(buildRow(m));
}

function buildRow(m) {
  const tr = document.createElement("tr");

  const codeTd = cell(m.module_code);
  codeTd.className = "fw-semibold";

  const descTd = cell(m.description || "—");
  descTd.className = "text-truncate text-muted";
  descTd.style.maxWidth = "260px";
  if (m.description) descTd.title = m.description;

  const badge = document.createElement("span");
  badge.className = "badge " + (m.schedule_count > 0 ? "bg-primary" : "bg-secondary");
  badge.textContent = m.schedule_count;
  const countTd = document.createElement("td");
  countTd.className = "text-center";
  countTd.append(badge);

  tr.append(
    codeTd,
    cell(m.module_name),
    cell(m.semester || "—"),
    descTd,
    countTd,
    cell(m.created_at)
  );

  if (canEdit) {
    const actions = document.createElement("div");
    actions.className = "d-flex justify-content-end gap-1";
    actions.append(
      actionButton("bi-pencil", "Modifier", "btn-outline-primary", () => openEdit(m)),
      actionButton("bi-trash", "Supprimer", "btn-outline-danger", () => openDelete(m))
    );
    const actionsTd = document.createElement("td");
    actionsTd.append(actions);
    tr.append(actionsTd);
  }
  return tr;
}

// ---------- Ajouter / modifier ----------

function showFormError(message) {
  const box = document.getElementById("module-form-error");
  box.textContent = message;
  box.classList.remove("d-none");
}

function fillForm(m) {
  document.getElementById("module-form-error").classList.add("d-none");
  document.getElementById("module-code").value = m ? m.module_code : "";
  document.getElementById("module-name").value = m ? m.module_name : "";
  document.getElementById("module-semester").value = m && m.semester ? m.semester : "";
  document.getElementById("module-description").value =
    m && m.description ? m.description : "";
}

function openCreate() {
  editingId = null;
  document.getElementById("module-modal-title").textContent = "Ajouter un module";
  fillForm(null);
  moduleModal.show();
}

function openEdit(m) {
  editingId = m.module_id;
  document.getElementById("module-modal-title").textContent = "Modifier le module";
  fillForm(m);
  moduleModal.show();
}

async function saveModule(e) {
  e.preventDefault();
  document.getElementById("module-form-error").classList.add("d-none");

  const wasEditing = editingId !== null;
  const payload = {
    module_code: document.getElementById("module-code").value,
    module_name: document.getElementById("module-name").value,
    semester: document.getElementById("module-semester").value,
    description: document.getElementById("module-description").value,
  };
  const url = wasEditing ? `/api/modules/${editingId}` : "/api/modules";
  const method = wasEditing ? "PUT" : "POST";

  const saveBtn = document.getElementById("module-save-btn");
  saveBtn.disabled = true;
  try {
    const { ok, data } = await apiJson(url, method, payload);
    if (ok) {
      moduleModal.hide();
      showToast(wasEditing ? "Module modifié" : "Module ajouté");
      await loadModules();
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

function openDelete(m) {
  deletingId = m.module_id;
  document.getElementById("delete-module-name").textContent =
    `${m.module_code} - ${m.module_name}`;
  deleteModal.show();
}

async function confirmDelete() {
  if (deletingId === null) return;

  const btn = document.getElementById("confirm-delete-btn");
  btn.disabled = true;
  try {
    const { ok, data } = await apiJson(`/api/modules/${deletingId}`, "DELETE");
    deleteModal.hide();
    if (ok) {
      showToast("Module supprimé");
      await loadModules();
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

document.addEventListener("DOMContentLoaded", () => {
  canEdit = document.getElementById("modules-app").dataset.canEdit === "true";
  columnCount = canEdit ? 7 : 6;

  document.getElementById("search-input").addEventListener("input", renderModules);
  document.getElementById("filter-semester").addEventListener("change", renderModules);

  if (canEdit) {
    const modalEl = document.getElementById("module-modal");
    moduleModal = new bootstrap.Modal(modalEl);
    deleteModal = new bootstrap.Modal(document.getElementById("delete-modal"));

    modalEl.addEventListener("shown.bs.modal", () =>
      document.getElementById("module-code").focus()
    );
    document.getElementById("add-module-btn").addEventListener("click", openCreate);
    document.getElementById("module-form").addEventListener("submit", saveModule);
    document.getElementById("confirm-delete-btn").addEventListener("click", confirmDelete);
  }

  loadModules();
});