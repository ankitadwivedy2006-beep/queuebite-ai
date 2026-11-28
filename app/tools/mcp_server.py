from fastmcp import FastMCP
from app.tools.meal_tools import get_canteen_status, simulate_crowd_surge

mcp = FastMCP("QueueBiteCanteenMCP")


@mcp.tool()
def mcp_get_canteen_status() -> list[dict]:
    """MCP tool: Return live campus canteen stalls, queues, walk times, and menus."""
    return get_canteen_status()


@mcp.tool()
def mcp_simulate_crowd_surge(stall_id: str, extra_people: int = 15) -> dict:
    """MCP tool: Simulate a live crowd surge at a canteen stall."""
    return simulate_crowd_surge(stall_id=stall_id, extra_people=extra_people)


if __name__ == "__main__":
    mcp.run()
