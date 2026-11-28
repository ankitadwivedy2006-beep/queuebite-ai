from typing import Any, Literal
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

from app.config import GEMINI_API_KEY, GEMINI_MODEL, SKILLS_DIR
from app.tools.meal_tools import (
    evaluate_feasibility,
    get_canteen_status,
    get_student_context,
)


class TimeBreakdown(BaseModel):
    walk_to_stall: int = 0
    queue_wait: int = 0
    prep: int = 0
    eat: int = 0
    walk_to_class: int = 0


class MealPlanOption(BaseModel):
    stall_id: str
    stall_name: str
    item_id: str
    item_name: str
    price: float
    total_mins: int
    buffer_left_mins: int
    remaining_budget_after: float
    why_chosen: str
    breakdown: TimeBreakdown = Field(default_factory=TimeBreakdown)


class RejectedOption(BaseModel):
    stall_name: str
    item_name: str
    reason: str


class AgentTraceStep(BaseModel):
    step: str
    detail: str


class MealPlannerResponse(BaseModel):
    status: Literal["optimal", "tight_constraints", "fallback"] = "optimal"
    mode: str = "gemini_agent_with_tools"
    headline: str
    primary_plan: MealPlanOption | None = None
    backup_plan: MealPlanOption | None = None
    rejected_options: list[RejectedOption] = Field(default_factory=list)
    trace: list[AgentTraceStep] = Field(default_factory=list)


def _load_skills_text() -> str:
    parts: list[str] = []
    for filename in ("constraint_triage.md", "crowd_surge_pivot.md"):
        path = SKILLS_DIR / filename
        if path.exists():
            parts.append(path.read_text(encoding="utf-8"))
    return "\n\n---\n\n".join(parts)


def _score_feasible_option(eval_result: dict[str, Any], preference: str) -> tuple[int, int]:
    pref_lower = preference.lower()
    pref_bonus = 0
    item_lower = eval_result["item_name"].lower()
    if "protein" in pref_lower and any(k in item_lower for k in ("paneer", "egg", "chana", "chicken")):
        pref_bonus += 25
    if any(k in pref_lower for k in ("quick", "fast")) and eval_result["total_mins"] <= 22:
        pref_bonus += 20
    if any(k in pref_lower for k in ("cheap", "budget")):
        pref_bonus += max(0, int(150 - eval_result["price"]))
    return (pref_bonus + eval_result["buffer_left_mins"], -int(eval_result["price"]))


def run_deterministic_fallback(
    student_id: str,
    preference: str = "",
    reason_prefix: str = "Instant smart planner",
    fallback_note: str = "Using instant on-device constraint matching (add a Gemini API key in .env for live AI mode).",
) -> MealPlannerResponse:
    ctx = get_student_context(student_id)
    stalls = get_canteen_status()

    trace: list[AgentTraceStep] = [
        AgentTraceStep(
            step="Student Check",
            detail=f"Rs.{ctx['remaining_budget']} available today; next class ({ctx['next_class_course']}) starts in {ctx['minutes_until_start']} mins.",
        ),
        AgentTraceStep(
            step="Live Queue Scan",
            detail=f"Checked {len(stalls)} campus food spots for wait times, prep speed, and walk distance.",
        ),
    ]

    feasible_list: list[tuple[tuple[int, int], dict[str, Any]]] = []
    rejected_list: list[RejectedOption] = []

    for stall in stalls:
        for item in stall.get("items", []):
            ev = evaluate_feasibility(student_id, stall["stall_id"], item["item_id"])
            if ev["feasible"]:
                score = _score_feasible_option(ev, preference)
                feasible_list.append((score, ev))
            else:
                rejected_list.append(
                    RejectedOption(
                        stall_name=stall["name"],
                        item_name=item["name"],
                        reason=" · ".join(ev["reasons"]),
                    )
                )

    trace.append(
        AgentTraceStep(
            step="Smart Filter",
            detail=f"{len(feasible_list)} meals fit your schedule, diet & budget; {len(rejected_list)} skipped.",
        )
    )
    trace.append(
        AgentTraceStep(
            step="Planner Mode",
            detail=fallback_note,
        )
    )

    feasible_list.sort(key=lambda pair: pair[0], reverse=True)

    def _to_option(ev: dict[str, Any], why: str) -> MealPlanOption:
        bd = ev["breakdown"]
        return MealPlanOption(
            stall_id=ev["stall_id"],
            stall_name=ev["stall_name"],
            item_id=ev["item_id"],
            item_name=ev["item_name"],
            price=ev["price"],
            total_mins=ev["total_mins"],
            buffer_left_mins=ev["buffer_left_mins"],
            remaining_budget_after=ev["remaining_budget_after"],
            why_chosen=why,
            breakdown=TimeBreakdown(**bd),
        )

    if not feasible_list:
        return MealPlannerResponse(
            status="tight_constraints",
            mode="smart_planner",
            headline="Tight break window—no full meal clears your class buffer, diet, and budget together right now.",
            primary_plan=None,
            backup_plan=None,
            rejected_options=rejected_list[:6],
            trace=trace,
        )

    top_ev = feasible_list[0][1]
    primary = _to_option(
        top_ev,
        f"Ready in ~{top_ev['total_mins']} mins with {top_ev['buffer_left_mins']} mins to spare before class, leaving Rs.{top_ev['remaining_budget_after']} in your budget.",
    )

    backup: MealPlanOption | None = None
    if len(feasible_list) > 1:
        second_ev = feasible_list[1][1]
        backup = _to_option(
            second_ev,
            f"Great alternative: ~{second_ev['total_mins']} mins total (+{second_ev['buffer_left_mins']}m buffer) for Rs.{second_ev['price']}.",
        )

    return MealPlannerResponse(
        status="optimal",
        mode="smart_planner",
        headline=f"{reason_prefix}: {primary.item_name} at {primary.stall_name}.",
        primary_plan=primary,
        backup_plan=backup,
        rejected_options=rejected_list[:6],
        trace=trace,
    )


def plan_meal_with_agent(student_id: str, preference: str = "") -> MealPlannerResponse:
    if not GEMINI_API_KEY or GEMINI_API_KEY == "your_gemini_api_key_here":
        return run_deterministic_fallback(
            student_id=student_id,
            preference=preference,
            reason_prefix="Top pick for your break",
            fallback_note="Instant smart planner active. Add a valid GEMINI_API_KEY in .env to enable live Gemini AI reasoning.",
        )

    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        skills_text = _load_skills_text()

        system_instruction = (
            "You are QueueBite AI, a helpful campus meal planner. "
            "Always call get_student_context and get_canteen_status first, then call "
            "evaluate_feasibility on candidate meals before deciding. "
            "Follow all hard constraints and skills strictly.\n\n"
            f"{skills_text}"
        )

        prompt = (
            f"Student ID: {student_id}\n"
            f"Optional user preference: {preference or 'Best overall balance of speed, diet, and budget'}\n"
            "Select the best primary_plan, a backup_plan if available, list rejected_options "
            "with clear friendly reasons, and include step-by-step trace entries."
        )

        tools = [get_student_context, get_canteen_status, evaluate_feasibility]
        chat = client.chats.create(
            model=GEMINI_MODEL,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                tools=tools,
                temperature=0.1,
            ),
        )

        response = chat.send_message(prompt)
        max_tool_turns = 6
        turns = 0

        while turns < max_tool_turns and response.function_calls:
            turns += 1
            fn_responses: list[types.Part] = []
            for fc in response.function_calls:
                args = dict(fc.args) if fc.args else {}
                if fc.name == "get_student_context":
                    result = get_student_context(**args)
                elif fc.name == "get_canteen_status":
                    result = get_canteen_status()
                elif fc.name == "evaluate_feasibility":
                    result = evaluate_feasibility(**args)
                else:
                    result = {"error": f"Unknown tool {fc.name}"}

                fn_responses.append(
                    types.Part.from_function_response(
                        name=fc.name,
                        response={"result": result},
                    )
                )
            response = chat.send_message(fn_responses)

        structured_resp = chat.send_message(
            "Now return ONLY the final decision matching the MealPlannerResponse schema.",
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=MealPlannerResponse,
                temperature=0.1,
            ),
        )

        parsed = MealPlannerResponse.model_validate_json(structured_resp.text)
        parsed.mode = "live_ai"
        return parsed

    except Exception:
        return run_deterministic_fallback(
            student_id=student_id,
            preference=preference,
            reason_prefix="Top pick for your break",
            fallback_note="Instant smart planner active (Gemini key missing or invalid; switched smoothly without interrupting your order).",
        )