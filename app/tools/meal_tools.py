from typing import Any
from app.state import store


def get_student_context(student_id: str) -> dict[str, Any]:
    """Retrieve a student's dietary preferences, allergies, remaining budget, and next class time."""
    student = store.get_student(student_id)
    remaining_budget = student["daily_budget"] - student["spent_today"]
    next_class = student["next_class"]
    return {
        "student_id": student["student_id"],
        "name": student["name"],
        "diet": student["diet"],
        "allergies": student["allergies"],
        "daily_budget": student["daily_budget"],
        "spent_today": student["spent_today"],
        "remaining_budget": remaining_budget,
        "current_block": student["current_block"],
        "next_class_course": next_class["course"],
        "next_class_block": next_class["block"],
        "minutes_until_start": next_class["minutes_until_start"],
    }


def get_canteen_status() -> list[dict[str, Any]]:
    """Fetch live canteen stalls, queue counts, walking times, service speed, and menu items."""
    canteens = store.list_canteens()
    enriched: list[dict[str, Any]] = []
    for stall in canteens:
        est_queue_mins = round(stall["queue_count"] * stall["mins_per_customer"], 1)
        copy_stall = dict(stall)
        copy_stall["estimated_queue_mins"] = est_queue_mins
        enriched.append(copy_stall)
    return enriched


def evaluate_feasibility(student_id: str, stall_id: str, item_id: str) -> dict[str, Any]:
    """Deterministically check diet, allergens, budget, and class arrival time for a candidate meal."""
    student = store.get_student(student_id)
    stall = store.get_stall(stall_id)
    item = next((i for i in stall["items"] if i["item_id"] == item_id), None)

    if not item:
        return {
            "feasible": False,
            "reasons": [f"Item '{item_id}' not found in '{stall['name']}'."],
        }

    reasons: list[str] = []
    remaining_budget = student["daily_budget"] - student["spent_today"]
    available_mins = student["next_class"]["minutes_until_start"]

    # Diet check (supports 'veg', 'high-protein veg', and 'non-veg')
    student_diet = student["diet"].lower()
    item_diet = item["diet"].lower()
    if "non-veg" not in student_diet and item_diet == "non-veg":
        reasons.append(f"Diet mismatch: student prefers '{student['diet']}', item is '{item['diet']}'.")

    # Allergen check
    student_allergies = {a.lower() for a in student.get("allergies", [])}
    item_allergens = {a.lower() for a in item.get("contains_allergens", [])}
    matched_allergens = sorted(student_allergies.intersection(item_allergens))
    if matched_allergens:
        reasons.append(f"Allergen conflict: contains {', '.join(matched_allergens)}.")

    # Budget check
    if item["price"] > remaining_budget:
        reasons.append(
            f"Over budget: costs Rs.{item['price']} vs. Rs.{remaining_budget} remaining."
        )

    # Time check
    walk_to_mins = int(stall["walk_from_block_b"])
    queue_mins = int(round(stall["queue_count"] * stall["mins_per_customer"]))
    prep_mins = int(item["prep_mins"])
    eat_mins = int(item["eat_mins"])
    walk_to_class_mins = int(stall["walk_to_cs"])

    total_mins = walk_to_mins + queue_mins + prep_mins + eat_mins + walk_to_class_mins
    buffer_left = available_mins - total_mins

    if buffer_left < 2:
        reasons.append(
            f"Time risk: needs {total_mins} min (incl. 2m safety margin) vs. {available_mins} min available."
        )

    feasible = len(reasons) == 0

    return {
        "feasible": feasible,
        "stall_id": stall["stall_id"],
        "stall_name": stall["name"],
        "item_id": item["item_id"],
        "item_name": item["name"],
        "price": item["price"],
        "remaining_budget_before": remaining_budget,
        "remaining_budget_after": remaining_budget - item["price"],
        "available_mins": available_mins,
        "total_mins": total_mins,
        "buffer_left_mins": buffer_left,
        "breakdown": {
            "walk_to_stall": walk_to_mins,
            "queue_wait": queue_mins,
            "prep": prep_mins,
            "eat": eat_mins,
            "walk_to_class": walk_to_class_mins,
        },
        "reasons": reasons,
    }


def simulate_crowd_surge(stall_id: str, extra_people: int = 15) -> dict[str, Any]:
    """Simulate a sudden crowd surge at a canteen stall by adding people to its queue."""
    updated_stall = store.apply_crowd_surge(stall_id=stall_id, extra_people=extra_people)
    return {
        "stall_id": updated_stall["stall_id"],
        "stall_name": updated_stall["name"],
        "new_queue_count": updated_stall["queue_count"],
        "added_people": extra_people,
        "estimated_queue_mins": round(
            updated_stall["queue_count"] * updated_stall["mins_per_customer"], 1
        ),
    }


def commit_meal_order(student_id: str, stall_id: str, item_id: str) -> dict[str, Any]:
    """Lock in a meal order, deduct cost from daily budget, and increment stall queue."""
    return store.commit_order(student_id=student_id, stall_id=stall_id, item_id=item_id)
