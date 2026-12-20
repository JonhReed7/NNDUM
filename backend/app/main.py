from fastapi import FastAPI
import uvicorn
from starlette.middleware.cors import CORSMiddleware
from app.core.config import settings

from app.crud.repositories import analysis_router
from app.crud.users import user_router
from app.crud.users import profile_router
from app.crud.teams import team_router
from app.crud.projects import project_router
from app.crud.notifications import notification_router
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.CORS_ORIGINS.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(user_router)
app.include_router(profile_router)
app.include_router(team_router)
app.include_router(project_router)
app.include_router(analysis_router)
app.include_router(notification_router)


@app.get("/health")
async def get_status():
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
