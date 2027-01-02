"""Free-first CreatorOS app entry point.

Run with: uvicorn creatoros.free_app:app
This mounts the public free tools router on the main CreatorOS application.
"""
from creatoros.main import app
from creatoros.free_tools_router import router as free_tools_router

app.include_router(free_tools_router)
