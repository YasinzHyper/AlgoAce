import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from routers import (
    analytics_router,
    challenge_router,
    health_router,
    interview_router,
    problem_router,
    progress_router,
    roadmap_router,
    user_router,
)

app = FastAPI()
app.add_middleware(ProxyHeadersMiddleware, trusted_hosts="*")

_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(roadmap_router.router, prefix="/api/roadmap")
app.include_router(user_router.router, prefix="/api/user")
app.include_router(problem_router.router, prefix="/api/problems")
app.include_router(progress_router.router, prefix="/api/progress")
app.include_router(analytics_router.router, prefix="/api/analytics")
app.include_router(challenge_router.router, prefix="/api/challenges")
app.include_router(interview_router.router, prefix="/api/interviews")
app.include_router(health_router.router)
