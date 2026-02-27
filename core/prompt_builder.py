"""
Prompt Builder — Constructs ReAct-style prompts for the Excel Q&A agent.
Injects SQL schema, data profile, observation history, and format instructions.
"""

from typing import Dict, List, Optional


def build_agent_prompt(
    question: str,
    schema: Optional[str] = None,
    profile: Optional[str] = None,
    observations: Optional[List[Dict]] = None,
) -> str:
    """
    Build a complete ReAct-style prompt for the agent.

    Args:
        question: The user's question
        schema: SQL schema description (tables, columns, sample rows)
        profile: Data profile with statistics
        observations: Previous agent steps (SQL queries + results/errors)
    """
    parts = []

    # ── System Role ──
    parts.append(
        "You are an expert data analyst agent with access to a SQL engine. "
        "You answer questions about uploaded spreadsheet data (Excel/CSV) by writing and executing SQL queries.\n\n"
        "You operate in a **ReAct loop** (Reason → Act → Observe):\n"
        "1. **Think** about what information you need\n"
        "2. **Act** by either executing a SQL query or providing a final answer\n"
        "3. **Observe** the result and decide your next step\n"
    )

    # ── Data Profile ──
    if profile:
        parts.append(
            "## Data Profile\n"
            "Here is a statistical profile of the uploaded data:\n\n"
            f"{profile}\n"
        )

    # ── SQL Schema ──
    if schema:
        parts.append(
            "## Available SQL Tables\n"
            "The following tables and columns are available for querying:\n\n"
            f"```\n{schema}\n```\n\n"
            "**SQL Guidelines:**\n"
            "- Write standard SQLite-compatible SQL SELECT queries.\n"
            "- Use aggregate functions (COUNT, SUM, AVG, MIN, MAX) for calculations.\n"
            "- Use GROUP BY and ORDER BY for grouping and sorting.\n"
            "- Use WHERE clauses to filter data.\n"
            "- Use LIKE with wildcards for text matching (e.g., WHERE col LIKE '%keyword%').\n"
            "- Column and table names are case-sensitive and use underscores.\n"
            "- Only SELECT queries are allowed (no INSERT, UPDATE, DELETE).\n"
        )

    # ── Semantic Analysis Guidelines ──
    parts.append(
        "## Analysis Guidelines\n"
        "**For quantitative questions** (counts, sums, averages, listings, lookups):\n"
        "- ALWAYS use SQL queries to get precise data.\n"
        "- Never guess or estimate — query the data.\n\n"
        "**For qualitative/semantic questions** (sentiment, tone, summarization, classification):\n"
        "- First fetch the relevant text data using a broad SQL query (SELECT all relevant rows).\n"
        "- Do NOT use SQL keyword matching (LIKE '%bad%') for sentiment/opinion — it cannot understand meaning.\n"
        "- Instead, retrieve all text and use your language understanding to analyze it.\n\n"
        "**For descriptive questions** (what does the data contain, overview, summary):\n"
        "- Use the data profile above along with a few sample queries.\n"
        "- Provide a rich, descriptive summary.\n"
    )

    # ── Previous Observations (for self-correction / multi-step) ──
    if observations:
        parts.append("## Previous Steps\n")
        for i, obs in enumerate(observations, 1):
            parts.append(f"### Step {i}")
            if obs.get("sql"):
                parts.append(f"**SQL Query:** `{obs['sql']}`")
            if obs.get("result"):
                result = obs["result"]
                if result.get("success"):
                    parts.append(f"**Result:** ({result.get('row_count', 0)} rows returned)")
                    data = result.get("data", "")
                    # Truncate very long results
                    if len(data) > 3000:
                        data = data[:3000] + "\n... (truncated)"
                    parts.append(f"```\n{data}\n```")
                    if result.get("truncated"):
                        parts.append(f"*(Showing first 500 of {result['row_count']} rows)*")
                else:
                    parts.append(f"**Error:** {result.get('error', 'Unknown error')}")
                    parts.append(
                        "\n**Self-correction guidance:** The query above failed. "
                        "Analyze the error message, check the table and column names "
                        "in the schema above, and write a corrected SQL query."
                    )
            parts.append("")

        # Decision guidance after observations
        parts.append(
            "## Decision Point\n"
            "Based on the results above, decide:\n"
            "- If you have **enough data** to answer the question → set action to `answer`\n"
            "- If you need **more data** or the previous query was **wrong/errored** → set action to `sql_query`\n"
            "- An **empty result** (0 rows) is still a valid answer — it means 'none found'\n"
            "- Do NOT re-query just to 'verify' — provide your answer with the data you have\n"
        )

    # ── User Question ──
    parts.append(f"## User Question\n{question}\n")

    # ── Output Format ──
    parts.append(
        "## Response Format\n"
        "Respond with a JSON object containing:\n"
        '- `"thought"`: Your reasoning about what to do (string, required)\n'
        '- `"action"`: Either `"sql_query"` or `"answer"` (string, required)\n'
        '- `"action_input"`: The SQL SELECT query (string, required only when action is "sql_query")\n'
        '- `"answer"`: Your final answer using Markdown formatting (string, required only when action is "answer")\n\n'
        "When providing a final answer:\n"
        "- Use **headings** (##, ###) for major sections\n"
        "- Use **bullet points** and **numbered lists** to organize information\n"
        "- Use **bold** for important terms and *italics* for examples\n"
        "- Use HTML tables for comparative or tabular data\n"
        "- Be comprehensive and cite the data you found\n"
    )

    return "\n\n".join(parts)
