// Appel API : redirige vers /login si la session a expiré
async function apiFetch(url, options = {}) {
  const res = await fetch(url, options);
  if (res.status === 401) {
    window.location.href = "/login";
    throw new Error("Session expirée");
  }
  return res;
}

// Requête JSON simplifiée. Retourne { ok, status, data }
async function apiJson(url, method = "GET", body = null) {
  const options = { method, headers: {} };
  if (body !== null) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const res = await apiFetch(url, options);
  let data = {};
  try {
    data = await res.json();
  } catch (e) {
    // réponse non JSON : on garde un objet vide
  }
  return { ok: res.ok, status: res.status, data };
}

// Notification en haut à droite (type : success, danger, warning, info)
function showToast(message, type = "success") {
  const container = document.getElementById("toast-container");
  if (!container) return;

  const el = document.createElement("div");
  el.className = "toast align-items-center border-0 text-bg-" + type;
  el.setAttribute("role", "alert");

  const wrap = document.createElement("div");
  wrap.className = "d-flex";

  const body = document.createElement("div");
  body.className = "toast-body";
  body.textContent = message;

  const close = document.createElement("button");
  close.type = "button";
  close.className = "btn-close btn-close-white me-2 m-auto";
  close.setAttribute("data-bs-dismiss", "toast");
  close.setAttribute("aria-label", "Fermer");

  wrap.append(body, close);
  el.append(wrap);
  container.append(el);

  el.addEventListener("hidden.bs.toast", () => el.remove());
  new bootstrap.Toast(el, { delay: 4000 }).show();
}

document.addEventListener("DOMContentLoaded", () => {
  const logoutBtn = document.getElementById("logout-btn");

  if (logoutBtn) {
    logoutBtn.addEventListener("click", async () => {
      await fetch("/api/logout", { method: "POST" });
      window.location.href = "/login";
    });
  }
});
// ---------- Aides d'affichage partagées (tableaux) ----------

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