def build_mock_data(visit_date):
    customers = {
        "C01": "Rahul",
        "C02": "Ravi",
        "C03": "Aman",
        "C04": "Neha",
        "C05": "Priya",
        "C06": "Kabir",
        "C07": "Meera",
        "C08": "Arjun",
        "C09": "Sana",
        "C10": "Dev",
        "C11": "Isha",
        "C12": "Karan",
        "C13": "Pooja",
        "C14": "Nitin",
    }

    technicians = {"T01": "Amit", "T02": "Rohit", "T03": "Sumit"}
    slots = {
        "S1": "10:00-12:00",
        "S2": "12:00-14:00",
        "S3": "14:00-16:00",
        "S4": "16:00-18:00",
    }

    # Visit ID, customer ID, appliance, technician ID, slot ID
    bookings = [
        ("V01", "C01", "Fridge", "T01", "S1"),
        ("V02", "C02", "AC", "T01", "S2"),
        ("V03", "C03", "Washing machine", "T01", "S3"),
        ("V04", "C04", "Fridge", "T01", "S4"),
        ("V05", "C05", "AC", "T02", "S1"),
        ("V06", "C06", "Fridge", "T02", "S2"),
        ("V07", "C07", "Washing machine", "T02", "S3"),
        ("V08", "C08", "Washing machine", "T03", "S1"),
        ("V09", "C09", "Fridge", "T03", "S2"),
        ("V10", "C10", "AC", "T03", "S3"),
    ]

    visits = []
    for visit_id, customer_id, appliance, technician_id, slot_id in bookings:
        visit = {
            "visit_id": visit_id,
            "customer_id": customer_id,
            "appliance": appliance,
            "technician_id": technician_id,
            "slot_id": slot_id,
            "visit_date": visit_date,
            "status": "pending_confirmation",
        }
        visits.append(visit)

    waitlist = [
        {"customer_id": "C11", "appliance": "AC", "preferred_slot_id": "S2"},
        {"customer_id": "C12", "appliance": "Fridge", "preferred_slot_id": "S1"},
        {"customer_id": "C13", "appliance": "Washing machine", "preferred_slot_id": "S3"},
        {"customer_id": "C14", "appliance": "Fridge", "preferred_slot_id": "S2"},
    ]

    return {
        "customers": customers,
        "technicians": technicians,
        "slots": slots,
        "visits": visits,
        "waitlist": waitlist,
    }
