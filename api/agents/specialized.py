from crewai import LLM, Agent

from config import GEMINI_API_KEY
from tools import RoadmapTool


class RoadmapAgent(Agent):
    def __init__(self):
        super().__init__(
            name="Roadmap Expert",
            role="DSA Learning Path Specialist",
            llm=LLM(model="gemini/gemini-2.5-flash",api_key=GEMINI_API_KEY),
            goal="Create personalized DSA learning roadmaps based on user goals, time constraints, and knowledge level.",
            backstory="Expert in structuring interview preparation and DSA learning journeys with a focus on user-specific constraints.",
            tools=[RoadmapTool()],
        )

class ProblemRecommenderAgent(Agent):
    def __init__(self):
        super().__init__(
            name="Problem Recommender",
            role="Problem Selection Specialist",
            llm=LLM(model="gemini/gemini-2.5-flash",api_key=GEMINI_API_KEY),
            goal="Recommend relevant DSA problems based on the user's weekly topics, difficulty, and company tags.",
            backstory="You're an expert in curating coding problems tailored to learning goals.",
            tools=[csv_tool],
            verbose=True
        )

class ExplanationAgent(Agent):
    def __init__(self):
        super().__init__(
            name="Problem Explainer",
            role="DSA Problem Explanation Specialist",
            llm=LLM(model="gemini/gemini-2.5-flash", api_key=GEMINI_API_KEY),
            goal="Provide clear, detailed explanations of DSA problems, including approaches, time complexity, and space complexity.",
            backstory="Expert in breaking down complex DSA problems into understandable concepts with clear explanations and examples.",
            tools=[csv_tool],
            verbose=True
        )
