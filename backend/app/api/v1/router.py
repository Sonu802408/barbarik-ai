from fastapi import APIRouter

from app.api.v1 import agents, ai, auth, cad, chat, companion, electronics, files, firmware, gadget_engine, health, laptop, manufacturing, memories, modules, pcb, projects, simulations, video_studio

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(projects.router)
api_router.include_router(files.router)
api_router.include_router(ai.router)
api_router.include_router(chat.router)
api_router.include_router(companion.router)
api_router.include_router(laptop.router)
api_router.include_router(memories.router)
api_router.include_router(gadget_engine.router)
api_router.include_router(cad.router)
api_router.include_router(electronics.router)
api_router.include_router(pcb.router)
api_router.include_router(simulations.router)
api_router.include_router(firmware.router)
api_router.include_router(manufacturing.router)
api_router.include_router(agents.router)
api_router.include_router(modules.router)
api_router.include_router(video_studio.router)
