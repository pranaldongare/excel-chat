"""
Agent — ReAct loop orchestrator for Excel Q&A.
Implements Think → Act → Observe cycle with SQL self-correction.
"""

import traceback
from typing import Optional

from core.llm_client import invoke_llm
from core.llm_schemas import AgentResponse, AgentResult, AgentStep
from core.prompt_builder import build_agent_prompt
from core.sqlite_manager import SQLiteManager

MAX_STEPS = 6  # Bounded loop to prevent infinite iterations


async def run_agent(question: str) -> AgentResult:
    """
    Execute the ReAct agent loop:
    1. Build prompt with schema + profile + observation history
    2. LLM reasons (thought) and chooses an action
    3. If action is sql_query → execute SQL → add observation → loop
    4. If action is answer → return the final answer
    5. Repeat until answer or max steps reached

    Returns AgentResult with the answer and full reasoning trace.
    """
    # Gather context
    schema = SQLiteManager.get_schema()
    profile = SQLiteManager.get_profile()

    observations = []
    trace = []

    for step_num in range(1, MAX_STEPS + 1):
        print(f"\n{'='*50}")
        print(f"  Agent Step {step_num}/{MAX_STEPS}")
        print(f"{'='*50}")

        # Build the prompt with all accumulated observations
        prompt = build_agent_prompt(
            question=question,
            schema=schema,
            profile=profile,
            observations=observations if observations else None,
        )

        # Invoke the LLM
        try:
            response: AgentResponse = await invoke_llm(prompt, AgentResponse)
        except Exception as e:
            print(f"[Agent] LLM invocation failed: {e}")
            traceback.print_exc()
            return AgentResult(
                answer="I encountered an error while processing your question. Please try again.",
                reasoning_trace=trace,
                steps_taken=step_num,
                success=False,
            )

        print(f"  Thought: {response.thought[:200]}...")
        print(f"  Action: {response.action}")

        # Record the step in the trace
        current_step = AgentStep(
            step_number=step_num,
            thought=response.thought,
            action=response.action,
            action_input=response.action_input if response.action == "sql_query" else None,
        )

        # ── Action: ANSWER ──
        if response.action == "answer":
            answer = response.answer or response.thought or "No answer was generated."
            current_step.observation = "Final answer provided."
            trace.append(current_step)

            print(f"  ✓ Agent answered in {step_num} step(s)")
            return AgentResult(
                answer=answer,
                reasoning_trace=trace,
                steps_taken=step_num,
                success=True,
            )

        # ── Action: SQL_QUERY ──
        if response.action == "sql_query":
            sql_query = response.action_input
            if not sql_query:
                current_step.observation = "Error: No SQL query provided in action_input."
                trace.append(current_step)
                observations.append({
                    "sql": "(none)",
                    "result": {"success": False, "error": "No SQL query was provided. You must include the SQL query in the action_input field."},
                })
                continue

            print(f"  SQL: {sql_query}")

            # Execute the SQL query
            result = SQLiteManager.execute_query(sql_query)

            if result["success"]:
                obs_text = f"Query returned {result['row_count']} rows."
                if result.get("truncated"):
                    obs_text += f" (Showing first 500 of {result['row_count']})"
                current_step.observation = obs_text
                print(f"  ✓ {obs_text}")
            else:
                current_step.observation = f"Error: {result['error']}"
                print(f"  ✗ SQL Error: {result['error']}")

            trace.append(current_step)
            observations.append({
                "sql": sql_query,
                "result": result,
            })
            continue

    # Max steps exhausted — try to synthesize what we have
    print(f"  ⚠ Agent reached max steps ({MAX_STEPS})")

    # If we have any successful SQL results, try to summarize them
    successful_results = [
        obs for obs in observations
        if obs.get("result", {}).get("success")
    ]

    if successful_results:
        last_data = successful_results[-1]["result"].get("data", "")
        answer = (
            f"Based on my analysis of your data, here are the results I gathered:\n\n"
            f"{last_data}\n\n"
            f"*Note: I reached the maximum number of analysis steps. "
            f"The above shows the most recent query result.*"
        )
    else:
        answer = (
            "I was unable to fully answer your question after multiple attempts. "
            "Please try rephrasing your question or being more specific."
        )

    return AgentResult(
        answer=answer,
        reasoning_trace=trace,
        steps_taken=MAX_STEPS,
        success=False,
    )
