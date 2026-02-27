"""
LLM Output Schemas — Pydantic models for structured agent responses.
Uses ReAct pattern: thought → action → action_input / answer.
"""

import re
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from core.json_sanitizer import normalize_answer_content

# Unicode whitespace patterns
_UNICODE_WS_RE = re.compile(
    r"[\u00a0\u2009\u200a\u202f\u00ad\u2002\u2003\u2004\u2005\u2006\u2007\u2008]"
)
_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\u2060\u180e]")


def _clean_str(v: str) -> str:
    v = _UNICODE_WS_RE.sub(" ", v)
    v = _ZERO_WIDTH_RE.sub("", v)
    return v


class LLMOutputBase(BaseModel):
    """Base class with automatic unicode normalization for all string fields."""

    @field_validator("*", mode="before")
    @classmethod
    def normalize_unicode(cls, v):
        if isinstance(v, str):
            return _clean_str(v)
        if isinstance(v, list):
            return [_clean_str(item) if isinstance(item, str) else item for item in v]
        return v

    @model_validator(mode="after")
    def normalize_strings(self):
        for field_name in self.model_fields:
            value = getattr(self, field_name, None)
            if isinstance(value, str):
                setattr(self, field_name, normalize_answer_content(value))
            elif isinstance(value, list):
                setattr(
                    self,
                    field_name,
                    [
                        normalize_answer_content(item) if isinstance(item, str) else item
                        for item in value
                    ],
                )
        return self


class AgentResponse(LLMOutputBase):
    """
    ReAct-style agent response.
    The LLM outputs its thought process, chosen action, and either
    a SQL query (action_input) or a final answer.
    """

    thought: str = Field(
        description="Your reasoning about what to do next. Explain your thinking step by step."
    )
    action: Literal["answer", "sql_query"] = Field(
        description=(
            "The action to take. "
            "'sql_query' to execute a SQL query against the spreadsheet data. "
            "'answer' to provide the final answer to the user."
        )
    )
    action_input: Optional[str] = Field(
        default=None,
        description="When action is 'sql_query', provide the SQL SELECT query here.",
    )
    answer: Optional[str] = Field(
        default=None,
        description="When action is 'answer', provide the final answer here using Markdown formatting.",
    )

    @field_validator("action", mode="before")
    @classmethod
    def normalize_action(cls, v):
        if hasattr(v, "lower"):
            val = v.lower().strip()
            if val in ["query", "database", "sql", "sql_query"]:
                return "sql_query"
            if val in ["answer", "respond", "reply", "done"]:
                return "answer"
            return val
        return v


class AgentStep(BaseModel):
    """A single step in the agent's reasoning trace."""
    step_number: int
    thought: Optional[str] = None
    action: Optional[str] = None
    action_input: Optional[str] = None
    observation: Optional[str] = None


class AgentResult(BaseModel):
    """Final result from the agent including the answer and reasoning trace."""
    answer: str
    reasoning_trace: List[AgentStep] = Field(default_factory=list)
    steps_taken: int = 0
    success: bool = True
