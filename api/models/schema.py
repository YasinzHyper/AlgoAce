# models/schemas.py
from pydantic import BaseModel


class UserInput(BaseModel):
    goal: str
    deadline: str | None = None
    weekly_hours: int | None = 10
    current_knowledge: dict | None = None
    weeks: int | None = 1

class UserData(BaseModel):
    deadline: str
    current_knowledge: dict | None = None
    weekly_hours: int | None = None
    goal: str | None = None

class RoadmapData(BaseModel):
    id: int
    user_id: str | None = None
    roadmap_data: list[dict] | None = None
    company: str | None = None
    user_input: UserInput

class ProblemRequest(BaseModel):
    week: int
    topics: list[str]
    difficulty: str
    company_tags: list[str] = []