"""Persist lifecycle history for sensor-rule flags created by MySQL triggers."""

import json


CREATED_EVENT_NOTE = "Created from a validated experimental device estimate; not a medical measurement."
RECOVERY_EVENT_NOTE = (
    "A later valid experimental estimate returned within the configured limit; "
    "the flag remains open for staff review."
)
RETRIGGERED_EVENT_NOTE = (
    "A later valid experimental estimate crossed the configured limit again; "
    "the flag remains open for staff review."
)
EXPERIMENTAL_REASON_SUFFIX = " (experimental estimate; not a medical measurement)"
RAW_PPG_REASON_MARKER = " [source: raw PPG window]"


def is_raw_ppg_source(reason):
    """Identify flags whose numeric source_ref_id points at raw_sensor_readings."""
    return RAW_PPG_REASON_MARKER.lower() in str(reason or "").lower()


def _record_device_audit(cur, device_id, action, flag_id, details):
    cur.execute(
        """SELECT log_id FROM audit_log
           WHERE actor_type = 'Device' AND actor_id = %s AND action = %s
             AND entity_type = 'flag' AND entity_id = %s
           LIMIT 1""",
        (device_id, action, flag_id),
    )
    if cur.fetchone():
        return
    cur.execute(
        """INSERT INTO audit_log
           (actor_type, actor_id, action, entity_type, entity_id, details)
           VALUES ('Device', %s, %s, 'flag', %s, %s)""",
        (device_id, action, flag_id, json.dumps(details, separators=(",", ":"))),
    )


def _record_flag_event(cur, flag_id, note):
    cur.execute(
        """SELECT flag_event_id FROM flag_events
           WHERE flag_id = %s AND event_type = 'Created' AND staff_id IS NULL AND note = %s
           LIMIT 1""",
        (flag_id, note),
    )
    if cur.fetchone():
        return
    cur.execute(
        """INSERT INTO flag_events (flag_id, event_type, staff_id, note)
           VALUES (%s, 'Created', NULL, %s)""",
        (flag_id, note),
    )


def record_sensor_alert_history(
    cur,
    *,
    patient_id,
    device_id,
    sensor_reading_id=None,
    source_ref_id=None,
    source_kind="sensor_reading",
    measurement_type,
    measurement_value,
    unit,
    quality_status="Good",
):
    """Evaluate approved sensor rules and record their flag lifecycle.

    The project trigger may create the flag during the sensor_readings insert.
    The application path also supports the specific isolated-test privilege
    fallback where a raw PPG window is the only writable reading source. It
    locks patient-specific rule rows and applies the same active-flag check.
    Recovery is recorded as a note while flag resolution remains under staff control.
    """
    source_ref_id = source_ref_id if source_ref_id is not None else sensor_reading_id
    if source_ref_id is None:
        raise ValueError("A sensor reading or raw PPG source reference is required")

    cur.execute(
        """SELECT rule_id, rule_type, threshold_value, severity
           FROM alert_rules
           WHERE patient_id = %s AND is_active = 1
             AND measurement_type = %s
             AND rule_type IN ('Reading_Above', 'Reading_Below')
           ORDER BY rule_id
           FOR UPDATE""",
        (patient_id, measurement_type),
    )
    rules = cur.fetchall() or []
    for rule in rules:
        threshold = float(rule["threshold_value"])
        violated = (
            measurement_value > threshold
            if rule["rule_type"] == "Reading_Above"
            else measurement_value < threshold
        )
        if not violated:
            continue
        cur.execute(
            """SELECT flag_id FROM flags
               WHERE patient_id = %s AND rule_id = %s AND source_type = 'Sensor'
                 AND status IN ('Open', 'Acknowledged')
               ORDER BY flag_id
               FOR UPDATE""",
            (patient_id, rule["rule_id"]),
        )
        if cur.fetchall():
            continue

        relation = "above" if rule["rule_type"] == "Reading_Above" else "below"
        simulated_label = " (simulated example)" if quality_status == "Simulated" else ""
        raw_source_label = RAW_PPG_REASON_MARKER if source_kind == "raw_ppg_window" else ""
        reason = (
            f"{measurement_type} experimental estimate {measurement_value:.2f} {unit} "
            f"was {relation} the configured limit {threshold:.2f}{simulated_label}{raw_source_label}."
        )
        cur.execute(
            """INSERT INTO flags
               (patient_id, rule_id, source_type, source_ref_id, reason, severity)
               VALUES (%s, %s, 'Sensor', %s, %s, %s)""",
            (patient_id, rule["rule_id"], source_ref_id, reason, rule["severity"]),
        )

    rule_ids = [int(rule["rule_id"]) for rule in rules]
    created_flags = []
    if rule_ids:
        placeholders = ", ".join(["%s"] * len(rule_ids))
        cur.execute(
            f"""SELECT flag_id, rule_id, reason, severity
                FROM flags
                WHERE patient_id = %s AND source_type = 'Sensor'
                  AND source_ref_id = %s AND rule_id IN ({placeholders})
                ORDER BY flag_id""",
            (patient_id, source_ref_id, *rule_ids),
        )
        created_flags = cur.fetchall() or []
    for flag in created_flags:
        flag_id = flag["flag_id"]
        reason = str(flag.get("reason") or "")
        if EXPERIMENTAL_REASON_SUFFIX not in reason:
            cur.execute(
                """UPDATE flags SET reason = %s
                   WHERE flag_id = %s AND patient_id = %s
                     AND source_type = 'Sensor' AND source_ref_id = %s""",
                (f"{reason}{EXPERIMENTAL_REASON_SUFFIX}", flag_id, patient_id, source_ref_id),
            )
        _record_flag_event(cur, flag_id, CREATED_EVENT_NOTE)
        _record_device_audit(
            cur,
            device_id,
            "SENSOR_FLAG_CREATED",
            flag_id,
            {
                "rule_id": flag.get("rule_id"),
                "sensor_reading_id": sensor_reading_id,
                "raw_reading_id": source_ref_id if source_kind == "raw_ppg_window" else None,
                "source_kind": source_kind,
                "measurement_type": measurement_type,
                "measurement_value": float(measurement_value),
                "unit": unit,
                "severity": flag.get("severity"),
                "quality_status": quality_status,
                "source": "simulated_device_estimate" if quality_status == "Simulated" else "experimental_device_estimate",
            },
        )

    cur.execute(
        """SELECT f.flag_id, f.rule_id, r.rule_type, r.threshold_value
           FROM flags f
           JOIN alert_rules r ON r.rule_id = f.rule_id
           WHERE f.patient_id = %s AND f.source_type = 'Sensor'
             AND f.status IN ('Open', 'Acknowledged')
             AND r.is_active = 1 AND r.measurement_type = %s
             AND r.rule_type IN ('Reading_Above', 'Reading_Below')
           ORDER BY f.flag_id
           FOR UPDATE""",
        (patient_id, measurement_type),
    )
    active_flags = cur.fetchall() or []
    for flag in active_flags:
        threshold = float(flag["threshold_value"])
        violated = (
            measurement_value > threshold
            if flag["rule_type"] == "Reading_Above"
            else measurement_value < threshold
        )
        cur.execute(
            """SELECT event_type, note FROM flag_events
               WHERE flag_id = %s
               ORDER BY created_at DESC, flag_event_id DESC
               LIMIT 1 FOR UPDATE""",
            (flag["flag_id"],),
        )
        last_event = cur.fetchone() or {}
        last_note = last_event.get("note")
        if violated and last_note == RECOVERY_EVENT_NOTE:
            transition, action = "retriggered", "SENSOR_THRESHOLD_RETRIGGERED"
            note = RETRIGGERED_EVENT_NOTE
        elif not violated and last_note != RECOVERY_EVENT_NOTE:
            transition, action = "recovered", "SENSOR_THRESHOLD_RECOVERED"
            note = RECOVERY_EVENT_NOTE
        else:
            continue

        cur.execute(
            """INSERT INTO flag_events (flag_id, event_type, staff_id, note)
               VALUES (%s, 'Note', NULL, %s)""",
            (flag["flag_id"], note),
        )
        _record_device_audit(
            cur,
            device_id,
            action,
            flag["flag_id"],
            {
                "rule_id": flag["rule_id"],
                "sensor_reading_id": sensor_reading_id,
                "raw_reading_id": source_ref_id if source_kind == "raw_ppg_window" else None,
                "source_kind": source_kind,
                "measurement_type": measurement_type,
                "measurement_value": float(measurement_value),
                "threshold_value": threshold,
                "unit": unit,
                "transition": transition,
                "flag_status_unchanged": True,
                "quality_status": quality_status,
                "source": "simulated_device_estimate" if quality_status == "Simulated" else "experimental_device_estimate",
            },
        )

    return [int(flag["flag_id"]) for flag in created_flags]
