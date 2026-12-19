from typing import Any, Optional, TypedDict


class AgentState(TypedDict):
    user_input: str
    preferred_agent: Optional[str]
    selected_agent: str
    history: list[dict[str, str]]
    response: str
    artifacts: list[dict[str, Any]]
    trace: list[str]
