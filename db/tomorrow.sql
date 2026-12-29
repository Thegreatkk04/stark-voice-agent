-- Bind the session ID with psycopg. The calendar day is always India time.
SELECT t.name AS technician, s.window_label AS slot, b.visit_id,
       c.name AS customer, v.appliance, v.status,
       CASE WHEN v.review THEN 'hold' WHEN v.status = 'confirmed' THEN 'ready'
            ELSE 'pending' END AS dispatch
FROM schedule b
JOIN visits v USING(session_id, visit_id)
JOIN technicians t USING(session_id, technician_id)
JOIN slots s USING(session_id, slot_id)
JOIN customers c ON c.session_id=v.session_id AND c.customer_id=v.customer_id
WHERE b.session_id = %s
  AND b.visit_date = (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Kolkata')::date + 1
ORDER BY t.name, s.window_label;
