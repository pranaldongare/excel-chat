"""
Query Route — Handles user questions via the agentic ReAct loop.
POST /api/query — Runs the agent and returns answer + reasoning trace.
"""

from fastapi import APIRouter
from pydantic import BaseModel

from core.agent import run_agent
from core.sqlite_manager import SQLiteManager

router = APIRouter(prefix="/api", tags=["query"])


class QueryRequest(BaseModel):
    question: str


@router.post("/query")
async def query(body: QueryRequest):
    """
    Process a user question through the agentic ReAct loop.
    Returns the answer and the full reasoning trace.
    """
    if not SQLiteManager.has_data():
        return {
            "success": False,
            "error": "No data loaded. Please upload an Excel or CSV file first.",
        }

    question = body.question.strip()
    if not question:
        return {"success": False, "error": "Question cannot be empty."}

    try:
        result = await run_agent(question)

        return {
            "success": result.success,
            "answer": result.answer,
            "steps_taken": result.steps_taken,
            "reasoning_trace": [
                {
                    "step": step.step_number,
                    "thought": step.thought,
                    "action": step.action,
                    "action_input": step.action_input,
                    "observation": step.observation,
                }
                for step in result.reasoning_trace
            ],
        }

    except Exception as e:
        print(f"[Query] Error: {e}")
        return {
            "success": False,
            "error": f"An error occurred: {str(e)}",
        }
