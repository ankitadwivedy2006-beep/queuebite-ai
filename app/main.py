from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.agent.planner_agent import MealPlannerResponse, plan_meal_with_agent
from app.config import APP_HOST, APP_PORT, FRONTEND_DIR
from app.errors import AppError, app_error_handler, unhandled_error_handler
from app.state import store
from app.tools.meal_tools import commit_meal_order, simulate_crowd_surge

app = FastAPI(
    title="QueueBite AI (#Local_Eats)",
    description="Crowd-, Budget- & Diet-Aware Canteen Meal Agent",
    version="0.1.0",
)

app.add_exception_handler(AppError, app_error_handler)
app.add_exception_handler(Exception, unhandled_error_handler)

app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


class PlanMealRequest(BaseModel):
    student_id: str = Field(..., min_length=1)
    preference: str = Field(default="")


class CrowdSurgeRequest(BaseModel):
    stall_id: str = Field(..., min_length=1)
    extra_people: int = Field(default=15, ge=1, le=100)
    student_id: str | None = None
    preference: str = Field(default="")


class CommitMealRequest(BaseModel):
    student_id: str = Field(..., min_length=1)
    stall_id: str = Field(..., min_length=1)
    item_id: str = Field(..., min_length=1)


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(str(FRONTEND_DIR / "index.html"))


@app.get("/api/health")
def health_check() -> dict:
    return {"ok": True, "service": "queuebite-ai"}


@app.get("/api/state")
def get_all_state() -> dict:
    return {"ok": True, **store.snapshot()}


@app.get("/api/state/{student_id}")
def get_student_state(student_id: str) -> dict:
    student = store.get_student(student_id)
    canteens = store.list_canteens()
    return {
        "ok": True,
        "student": student,
        "remaining_budget": student["daily_budget"] - student["spent_today"],
        "canteens": canteens,
    }


@app.post("/api/plan-meal")
def api_plan_meal(req: PlanMealRequest) -> dict:
    # Validate student exists first
    store.get_student(req.student_id)
    plan: MealPlannerResponse = plan_meal_with_agent(
        student_id=req.student_id,
        preference=req.preference,
    )
    return {"ok": True, "plan": plan.model_dump()}


@app.post("/api/simulate-surge")
def api_simulate_surge(req: CrowdSurgeRequest) -> dict:
    surge_info = simulate_crowd_surge(
        stall_id=req.stall_id,
        extra_people=req.extra_people,
    )
    replanned: dict | None = None
    if req.student_id:
        plan = plan_meal_with_agent(
            student_id=req.student_id,
            preference=req.preference,
        )
        replanned = plan.model_dump()
    return {
        "ok": True,
        "surge": surge_info,
        "replanned": replanned,
        "canteens": store.list_canteens(),
    }


@app.post("/api/commit-meal")
def api_commit_meal(req: CommitMealRequest) -> dict:
    try:
        result = commit_meal_order(
            student_id=req.student_id,
            stall_id=req.stall_id,
            item_id=req.item_id,
        )
    except ValueError as exc:
        raise AppError(str(exc), status_code=400, error_code="BUDGET_OR_ORDER_ERROR") from exc

    return {
        "ok": True,
        "order": result,
        "canteens": store.list_canteens(),
    }


@app.post("/api/reset")
def api_reset() -> dict:
    snapshot = store.reset()
    return {"ok": True, "message": "Demo state reset to initial seed data.", **snapshot}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host=APP_HOST, port=APP_PORT, reload=True)
