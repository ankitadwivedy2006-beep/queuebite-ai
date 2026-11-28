import copy
import json
import threading
from typing import Any
from app.config import CANTEENS_SEED_FILE, STUDENTS_SEED_FILE
from app.errors import NotFoundError


class AppStateStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._seed_students: list[dict[str, Any]] = []
        self._seed_canteens: list[dict[str, Any]] = []
        self.students: dict[str, dict[str, Any]] = {}
        self.canteens: dict[str, dict[str, Any]] = {}
        self.reset()

    def _load_seeds(self) -> None:
        with open(STUDENTS_SEED_FILE, "r", encoding="utf-8") as f:
            self._seed_students = json.load(f)
        with open(CANTEENS_SEED_FILE, "r", encoding="utf-8") as f:
            self._seed_canteens = json.load(f)

    def reset(self) -> dict[str, Any]:
        with self._lock:
            self._load_seeds()
            self.students = {
                s["student_id"]: copy.deepcopy(s) for s in self._seed_students
            }
            self.canteens = {
                c["stall_id"]: copy.deepcopy(c) for c in self._seed_canteens
            }
        return self.snapshot()

    def get_student(self, student_id: str) -> dict[str, Any]:
        with self._lock:
            student = self.students.get(student_id)
            if not student:
                raise NotFoundError(f"Student '{student_id}' not found.")
            return copy.deepcopy(student)

    def list_students(self) -> list[dict[str, Any]]:
        with self._lock:
            return [copy.deepcopy(s) for s in self.students.values()]

    def list_canteens(self) -> list[dict[str, Any]]:
        with self._lock:
            return [copy.deepcopy(c) for c in self.canteens.values()]

    def get_stall(self, stall_id: str) -> dict[str, Any]:
        with self._lock:
            stall = self.canteens.get(stall_id)
            if not stall:
                raise NotFoundError(f"Canteen stall '{stall_id}' not found.")
            return copy.deepcopy(stall)

    def apply_crowd_surge(self, stall_id: str, extra_people: int = 15) -> dict[str, Any]:
        with self._lock:
            stall = self.canteens.get(stall_id)
            if not stall:
                raise NotFoundError(f"Canteen stall '{stall_id}' not found.")
            stall["queue_count"] = max(0, int(stall["queue_count"]) + int(extra_people))
            return copy.deepcopy(stall)

    def commit_order(self, student_id: str, stall_id: str, item_id: str) -> dict[str, Any]:
        with self._lock:
            student = self.students.get(student_id)
            if not student:
                raise NotFoundError(f"Student '{student_id}' not found.")
            stall = self.canteens.get(stall_id)
            if not stall:
                raise NotFoundError(f"Canteen stall '{stall_id}' not found.")

            item = next((i for i in stall["items"] if i["item_id"] == item_id), None)
            if not item:
                raise NotFoundError(f"Menu item '{item_id}' not found in '{stall_id}'.")

            remaining = student["daily_budget"] - student["spent_today"]
            if item["price"] > remaining:
                raise ValueError(
                    f"Insufficient budget: item costs Rs.{item['price']} but only Rs.{remaining} remains."
                )

            student["spent_today"] += item["price"]
            stall["queue_count"] += 1

            return {
                "student": copy.deepcopy(student),
                "stall": copy.deepcopy(stall),
                "item": copy.deepcopy(item),
                "remaining_budget": student["daily_budget"] - student["spent_today"],
            }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "students": [copy.deepcopy(s) for s in self.students.values()],
                "canteens": [copy.deepcopy(c) for c in self.canteens.values()],
            }


store = AppStateStore()
