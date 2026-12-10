from fastapi import FastAPI

from db.analytics import router as analytics_router
from db.auth import router as auth_router
from db.event_management import router as event_management_router
from db.router import router as events_router

app = FastAPI(title="NC Plus One", version="1.0.0")
app.include_router(auth_router)
app.include_router(events_router)
app.include_router(event_management_router)
app.include_router(analytics_router)
