let todayChart = null;
let weekChart = null;

const ALERT_TYPES = {
  unknown_face: "Visage inconnu",
  liveness_failed: "Échec de vivacité",
  recognition_failed: "Échec de reconnaissance",
  multiple_failed_attempts: "Tentatives multiples",
};

const ALERT_STATUS = {
  new: { label: "Nouvelle", cls: "bg-danger" },
  reviewed: { label: "Vue", cls: "bg-warning text-dark" },
  resolved: { label: "Résolue", cls: "bg-success" },
};

function setText(id, value) {
  const el = document.getElementById(id);
  if (el) el.textContent = value;
}

function textCell(text) {
  const td = document.createElement("td");
  td.textContent = text;
  return td;
}

function renderCards(d) {
  setText("stat-students", d.total_students);
  setText("stat-groups", d.total_groups);
  setText("stat-present", d.present);
  setText("stat-late", d.late);
  setText("stat-absent", d.absent);
  setText("last-update", "Mis à jour à " + d.updated_at);
}

function renderTodayChart(d) {
  const values = [d.present, d.late, d.absent];
  const empty = values.every((v) => v === 0);

  document.getElementById("today-empty").classList.toggle("d-none", !empty);
  document.getElementById("chart-today-box").classList.toggle("d-none", empty);

  if (empty) {
    if (todayChart) {
      todayChart.destroy();
      todayChart = null;
    }
    return;
  }

  if (todayChart) {
    todayChart.data.datasets[0].data = values;
    todayChart.update();
    return;
  }

  todayChart = new Chart(document.getElementById("chart-today"), {
    type: "doughnut",
    data: {
      labels: ["Présents", "Retards", "Absents"],
      datasets: [{
        data: values,
        backgroundColor: ["#198754", "#ffc107", "#dc3545"],
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { position: "bottom" } },
    },
  });
}

function renderWeekChart(week) {
  if (weekChart) {
    weekChart.data.labels = week.labels;
    weekChart.data.datasets[0].data = week.present;
    weekChart.data.datasets[1].data = week.late;
    weekChart.update();
    return;
  }

  weekChart = new Chart(document.getElementById("chart-week"), {
    type: "bar",
    data: {
      labels: week.labels,
      datasets: [
        { label: "Présents", data: week.present, backgroundColor: "#198754" },
        { label: "Retards", data: week.late, backgroundColor: "#ffc107" },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { stacked: true },
        y: { stacked: true, beginAtZero: true, ticks: { precision: 0 } },
      },
      plugins: { legend: { position: "bottom" } },
    },
  });
}

function renderAlerts(alerts, newCount) {
  const body = document.getElementById("alerts-body");
  if (!body) return; // enseignant : pas de carte d'alertes

  setText("alerts-new-count", newCount);
  document.getElementById("alerts-new-badge")
    .classList.toggle("d-none", newCount === 0);

  body.replaceChildren();

  if (alerts.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 5;
    td.className = "text-center text-muted py-4";
    td.textContent = "Aucune alerte pour le moment";
    tr.append(td);
    body.append(tr);
    return;
  }

  for (const a of alerts) {
    const status = ALERT_STATUS[a.alert_status]
      || { label: a.alert_status, cls: "bg-secondary" };

    const statusBadge = document.createElement("span");
    statusBadge.className = "badge " + status.cls;
    statusBadge.textContent = status.label;
    const statusTd = document.createElement("td");
    statusTd.append(statusBadge);

    const tr = document.createElement("tr");
    tr.append(
      textCell(a.alert_time),
      textCell(ALERT_TYPES[a.alert_type] || a.alert_type),
      textCell(a.student_name || "Inconnu"),
      textCell(a.confidence !== null ? (a.confidence * 100).toFixed(1) + " %" : "—"),
      statusTd
    );
    body.append(tr);
  }
}

async function loadDashboard() {
  const errorBox = document.getElementById("dash-error");
  try {
    const res = await apiFetch("/api/dashboard/stats");
    if (!res.ok) throw new Error("Erreur " + res.status);
    const d = await res.json();

    errorBox.classList.add("d-none");
    renderCards(d);
    renderTodayChart(d);
    renderWeekChart(d.week);
    renderAlerts(d.alerts, d.new_alerts);
  } catch (err) {
    errorBox.textContent = "Impossible de charger les statistiques : " + err.message;
    errorBox.classList.remove("d-none");
  }
}

document.addEventListener("DOMContentLoaded", () => {
  loadDashboard();
  setInterval(loadDashboard, 30000);
});