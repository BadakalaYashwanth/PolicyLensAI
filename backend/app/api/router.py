"""API router aggregation. All resource routes mount under /api/v1."""

from fastapi import APIRouter

from app.api.routes import agent, analyses, assistant, auth, categorization, documents, email, health, hybrid, jobs, models, presentation, reports, whatsapp

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(categorization.router)
api_router.include_router(documents.router)
api_router.include_router(analyses.router)
api_router.include_router(jobs.router)
api_router.include_router(reports.router)
api_router.include_router(models.router)
api_router.include_router(hybrid.router)
api_router.include_router(presentation.router)
api_router.include_router(assistant.router)
api_router.include_router(agent.router)
api_router.include_router(email.router)
api_router.include_router(whatsapp.router)
