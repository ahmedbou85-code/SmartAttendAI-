from datetime import datetime, timedelta

from app.database import fetch_all, fetch_one

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday",
        "Friday", "Saturday", "Sunday"]


def get_dashboard_data(include_alerts=True):
    # La date et l'heure viennent de l'horloge de Python (et non de MySQL)
    # pour éviter tout décalage de fuseau horaire.
    now = datetime.now()
    today = now.date()
    day_name = DAYS[now.weekday()]
    current_time = now.strftime("%H:%M:%S")

    total_students = fetch_one("SELECT COUNT(*) AS n FROM students")["n"]
    total_groups = fetch_one("SELECT COUNT(*) AS n FROM student_groups")["n"]

    # Présents et retards du jour
    counts = fetch_one(
        "SELECT COALESCE(SUM(status = 'present'), 0) AS present, "
        "       COALESCE(SUM(status = 'late'), 0) AS late "
        "FROM attendance WHERE attendance_date = %s",
        (today,),
    )

    # Absents du jour : pour chaque séance du jour déjà commencée,
    # étudiants du groupe moins ceux marqués présent ou en retard.
    absent = fetch_one(
        "SELECT COALESCE(SUM(t.absent_count), 0) AS n FROM ("
        "  SELECT GREATEST("
        "    (SELECT COUNT(*) FROM students st WHERE st.group_id = cs.group_id)"
        "    - (SELECT COUNT(*) FROM attendance a"
        "       WHERE a.schedule_id = cs.schedule_id"
        "         AND a.attendance_date = %s"
        "         AND a.status IN ('present', 'late')), 0) AS absent_count "
        "  FROM class_schedule cs "
        "  WHERE cs.day_of_week = %s AND cs.start_time <= %s"
        ") t",
        (today, day_name, current_time),
    )["n"]

    # Graphique des 7 derniers jours
    start = today - timedelta(days=6)
    rows = fetch_all(
        "SELECT attendance_date AS d, "
        "       SUM(status = 'present') AS present, "
        "       SUM(status = 'late') AS late "
        "FROM attendance WHERE attendance_date BETWEEN %s AND %s "
        "GROUP BY attendance_date",
        (start, today),
    )
    by_day = {r["d"]: r for r in rows}

    labels, present_series, late_series = [], [], []
    for i in range(7):
        day = start + timedelta(days=i)
        row = by_day.get(day)
        labels.append(day.strftime("%d/%m"))
        present_series.append(int(row["present"]) if row else 0)
        late_series.append(int(row["late"]) if row else 0)

    # Dernières alertes de sécurité
    alerts, new_alerts = [], 0
    if include_alerts:
        alerts = fetch_all(
            "SELECT a.alert_id, a.alert_type, a.confidence, a.alert_time, "
            "       a.alert_status, s.first_name, s.last_name "
            "FROM security_alerts a "
            "LEFT JOIN students s ON s.student_id = a.student_id "
            "ORDER BY a.alert_time DESC LIMIT 5"
        )
        for a in alerts:
            first, last = a.pop("first_name"), a.pop("last_name")
            a["student_name"] = f"{first} {last}" if first else None
            a["confidence"] = (float(a["confidence"])
                               if a["confidence"] is not None else None)
            a["alert_time"] = (a["alert_time"].strftime("%d/%m/%Y %H:%M")
                               if a["alert_time"] else "")
        new_alerts = fetch_one(
            "SELECT COUNT(*) AS n FROM security_alerts "
            "WHERE alert_status = 'new'"
        )["n"]

    return {
        "total_students": total_students,
        "total_groups": total_groups,
        "present": int(counts["present"]),
        "late": int(counts["late"]),
        "absent": int(absent),
        "week": {"labels": labels, "present": present_series, "late": late_series},
        "alerts": alerts,
        "new_alerts": new_alerts,
        "updated_at": now.strftime("%H:%M:%S"),
    }