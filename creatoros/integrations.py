"""Integration catalog for external game, film and AI creation tools.

The catalog describes verified integration surfaces and reports whether a
credential/local bridge is configured. It does not claim a service is connected
until its API/MCP bridge has been implemented and tested.
"""
from __future__ import annotations

import os
from typing import Any

INTEGRATIONS: list[dict[str, Any]] = [
    {
        "id": "unreal_engine",
        "name": "Unreal Engine",
        "category": "game_engine",
        "connection": "local_mcp",
        "capabilities": ["editor_control", "actors", "blueprints", "materials", "niagara", "pcg", "sequencer", "profiling", "automation_tests"],
        "env": [],
        "setup": "Enable the experimental Unreal MCP plugin in the running editor; keep its endpoint local. Verify the exact UE version and toolsets before use.",
        "docs": "https://dev.epicgames.com/documentation/unreal-engine/unreal-mcp-in-unreal-editor",
        "status": "requires_local_editor",
    },
    {
        "id": "unity",
        "name": "Unity Editor",
        "category": "game_engine",
        "connection": "local_mcp_or_cli",
        "capabilities": ["scene_editing", "game_objects", "scripts", "assets", "builds", "tests", "profiling", "asset_generation"],
        "env": [],
        "setup": "Requires Unity 6+ for the official MCP Mode/CLI workflow, or a compatible MCP for Unity installation.",
        "docs": "https://unity.com/features/ai",
        "status": "requires_local_editor",
    },
    {
        "id": "blender",
        "name": "Blender",
        "category": "3d_dcc",
        "connection": "local_python_or_mcp",
        "capabilities": ["mesh_editing", "materials", "uv", "rigging", "animation", "scene_assembly", "rendering", "file_conversion"],
        "env": [],
        "setup": "Requires Blender installed on a connected workstation/worker; use its Python API or a reviewed MCP bridge.",
        "docs": "https://docs.blender.org/api/current/",
        "status": "requires_local_worker",
    },
    {
        "id": "godot",
        "name": "Godot",
        "category": "game_engine",
        "connection": "local_cli_or_mcp",
        "capabilities": ["scene_files", "scripts", "headless_tests", "builds", "asset_import"],
        "env": [],
        "setup": "Requires a Godot installation on a connected worker. Prefer project-scoped filesystem access and headless validation.",
        "docs": "https://docs.godotengine.org/",
        "status": "requires_local_worker",
    },
    {
        "id": "meshy",
        "name": "Meshy",
        "category": "ai_3d_assets",
        "connection": "remote_api_or_mcp",
        "capabilities": ["text_to_3d", "image_to_3d", "multi_image_to_3d", "texturing", "remesh", "rigging", "animation", "export"],
        "env": ["CREATOROS_MESHY_API_KEY"],
        "setup": "API v2 or official remote MCP. Store credentials server-side; generation consumes credits.",
        "docs": "https://docs.meshy.ai/en/api/v2",
        "status": "credential_required",
    },
    {
        "id": "tripo",
        "name": "Tripo Studio",
        "category": "ai_3d_assets",
        "connection": "remote_mcp_or_api",
        "capabilities": ["text_to_3d", "image_to_3d", "multi_view_to_3d", "texturing", "segmentation", "rigging", "animation", "decimation", "export"],
        "env": [],
        "setup": "Official remote MCP uses OAuth 2.1; connect through an MCP client with browser sign-in. Confirm account plan and credit use.",
        "docs": "https://developers.tripo3d.com/en/mcp",
        "status": "oauth_connection_required",
    },
    {
        "id": "comfy_router",
        "name": "Comfy Router",
        "category": "ai_media_routing",
        "connection": "hosted_api",
        "capabilities": ["model_catalog", "image_generation", "video_generation", "audio_generation", "3d_generation", "text_generation", "queued_jobs", "idempotent_submission"],
        "env": ["CREATOROS_COMFY_ROUTER_API_KEY"],
        "setup": "Uses Comfy's hosted model catalog and queued request API; model-native schemas must be read before submission. Every generation spends workspace credits and requires explicit approval plus an idempotency key.",
        "docs": "https://docs.comfy.org/development/comfy-router/quickstart",
        "status": "credential_required",
    },
    {
        "id": "comfyui",
        "name": "ComfyUI",
        "category": "generative_workflows",
        "connection": "local_http_or_mcp",
        "capabilities": ["image_generation", "video_workflows", "inpainting", "upscaling", "controlnet", "custom_graphs"],
        "env": ["CREATOROS_COMFYUI_BASE_URL"],
        "setup": "Requires a reachable ComfyUI server and workflow JSON validated against installed custom nodes.",
        "docs": "https://docs.comfy.org/",
        "status": "endpoint_required",
    },
    {
        "id": "runway_model_router",
        "name": "Runway Dev Model Router",
        "category": "ai_media_routing",
        "connection": "remote_api",
        "capabilities": ["capability_based_model_selection", "video_generation", "image_generation", "audio_generation", "3d_generation", "quality_latency_cost_preferences", "cost_caps"],
        "env": ["CREATOROS_RUNWAY_API_KEY"],
        "setup": "Use the official Runway Dev SDK/router. Select allowed models and a server-enforced cost cap; retain direct provider adapters for provider-specific features. This catalog entry is not an active connection.",
        "docs": "https://docs.dev.runwayml.com/guides/models/",
        "status": "credential_required",
    },
    {
        "id": "runway",
        "name": "Runway",
        "category": "ai_video",
        "connection": "remote_api",
        "capabilities": ["video_generation", "image_generation", "character_performance", "model_routing"],
        "env": ["CREATOROS_RUNWAY_API_KEY"],
        "setup": "Use the official API and model-specific schemas; paid requests require explicit approval.",
        "docs": "https://docs.dev.runwayml.com/",
        "status": "credential_required",
    },
    {
        "id": "luma",
        "name": "Luma",
        "category": "ai_video",
        "connection": "remote_api",
        "capabilities": ["video_generation", "keyframes", "image_generation"],
        "env": ["CREATOROS_LUMA_API_KEY"],
        "setup": "Existing Ray adapter is present. Archive generated media promptly because provider URLs can expire.",
        "docs": "https://docs.lumalabs.ai/",
        "status": "credential_required",
    },
    {
        "id": "minimax",
        "name": "MiniMax",
        "category": "ai_video",
        "connection": "remote_api",
        "capabilities": ["video_generation", "async_task_status"],
        "env": ["CREATOROS_MINIMAX_API_KEY"],
        "setup": "An adapter exists but is not registered in the primary shot-generation route yet.",
        "docs": "https://platform.minimax.io/docs",
        "status": "adapter_present_not_routed",
    },
    {
        "id": "fal",
        "name": "fal.ai",
        "category": "ai_media",
        "connection": "remote_queue_api",
        "capabilities": ["image_generation", "video_generation", "audio_generation", "model_catalog"],
        "env": ["CREATOROS_FAL_KEY", "CREATOROS_FAL_VIDEO_ENDPOINT"],
        "setup": "Existing queue adapter; each model endpoint needs its own input/output schema mapping.",
        "docs": "https://docs.fal.ai/",
        "status": "credential_required",
    },
    {
        "id": "elevenlabs",
        "name": "ElevenLabs",
        "category": "ai_audio",
        "connection": "remote_api",
        "capabilities": ["text_to_speech", "voice_design", "timestamps", "sound_effects"],
        "env": ["CREATOROS_ELEVENLABS_API_KEY"],
        "setup": "Existing dialogue generation path; voice IDs and rights/consent must be supplied and reviewed.",
        "docs": "https://elevenlabs.io/docs",
        "status": "credential_required",
    },
    {
        "id": "sync_labs",
        "name": "Sync Labs",
        "category": "ai_audio_video",
        "connection": "remote_api",
        "capabilities": ["lip_sync"],
        "env": ["CREATOROS_SYNC_API_KEY"],
        "setup": "Existing lip-sync adapter; output archival and automatic downstream handoff remain to be completed.",
        "docs": "https://docs.sync.so/",
        "status": "credential_required",
    },
    {
        "id": "ollama",
        "name": "Ollama",
        "category": "llm_runtime",
        "connection": "local_http",
        "capabilities": ["local_llm_inference", "structured_planning", "code_assistance"],
        "env": ["CREATOROS_OLLAMA_BASE_URL"],
        "setup": "Existing local LLM provider. This runs planning/inference, not media rendering.",
        "docs": "https://ollama.com/",
        "status": "endpoint_required",
    },
    {
        "id": "open_timeline_io",
        "name": "OpenTimelineIO",
        "category": "film_postproduction",
        "connection": "python_library",
        "capabilities": ["editorial_timeline_exchange", "nle_interchange"],
        "env": [],
        "setup": "Use as an interchange format with supported editorial applications; it does not render the final film.",
        "docs": "https://opentimelineio.readthedocs.io/",
        "status": "integration_candidate",
    },
    {
        "id": "ffmpeg",
        "name": "FFmpeg",
        "category": "film_postproduction",
        "connection": "local_binary",
        "capabilities": ["transcoding", "audio_mix", "normalization", "subtitles", "picture_assembly"],
        "env": ["CREATOROS_FFMPEG_BINARY", "CREATOROS_FFPROBE_BINARY"],
        "setup": "Existing assembly/audio finishing dependency; install on the worker and validate binary availability.",
        "docs": "https://ffmpeg.org/documentation.html",
        "status": "worker_required",
    },
    {
        "id": "sketchfab",
        "name": "Sketchfab",
        "category": "asset_library",
        "connection": "api_or_mcp",
        "capabilities": ["search_3d_assets", "download_licensed_assets"],
        "env": [],
        "setup": "Only import downloadable assets after checking license, attribution, and project compatibility.",
        "docs": "https://sketchfab.com/developers",
        "status": "integration_candidate",
    },
    {
        "id": "poly_haven",
        "name": "Poly Haven",
        "category": "asset_library",
        "connection": "asset_api",
        "capabilities": ["hdri", "textures", "3d_models"],
        "env": [],
        "setup": "Use CC0 assets and preserve source metadata; validate formats and size before import.",
        "docs": "https://polyhaven.com/",
        "status": "integration_candidate",
    },
    {
        "id": "brave_search",
        "name": "Brave Search API",
        "category": "internet_research",
        "connection": "remote_search_api",
        "capabilities": ["web_search", "fresh_results", "source_discovery"],
        "env": ["CREATOROS_BRAVE_SEARCH_API_KEY"],
        "setup": "First planned internet-search adapter. Search results must be stored with canonical URLs and retrieval timestamps; page fetching requires a separate SSRF-safe service.",
        "docs": "https://api.search.brave.com/app/documentation/",
        "status": "credential_required",
    },
    {
        "id": "litellm_proxy",
        "name": "LiteLLM Proxy",
        "category": "llm_gateway",
        "connection": "openai_compatible_http",
        "capabilities": ["multi_model_routing", "provider_fallback", "usage_tracking", "virtual_keys"],
        "env": ["CREATOROS_LITELLM_BASE_URL"],
        "setup": "Optional model-gateway backend. It does not combine consumer subscriptions or bypass provider billing; configure provider keys in the gateway, not in browser code.",
        "docs": "https://docs.litellm.ai/",
        "status": "integration_candidate",
    },
    {
        "id": "acp_coding_agents",
        "name": "ACP Coding Agents",
        "category": "engineering_agents",
        "connection": "local_worker_stdio",
        "capabilities": ["repository_inspection", "code_editing", "test_execution", "multi_agent_handoffs"],
        "env": [],
        "setup": "Requires a separately provisioned isolated worker and compatible ACP agent CLI. Not connected merely by listing this catalog entry.",
        "docs": "https://agentclientprotocol.com/",
        "status": "integration_candidate",
    },
    {
        "id": "local_creative_worker",
        "name": "Local Creative Worker",
        "category": "creative_applications",
        "connection": "private_worker",
        "capabilities": ["blender_python", "unreal_editor", "unity_editor", "godot_cli", "ffmpeg", "asset_import"],
        "env": ["CREATOROS_WORKER_BASE_URL"],
        "setup": "Requires a private authenticated worker on a workstation with the relevant applications installed. Never expose editor-control ports publicly.",
        "docs": "https://docs.blender.org/api/current/",
        "status": "worker_not_implemented",
    },
]

def list_integrations(category: str | None = None) -> list[dict[str, Any]]:
    """Return safe catalog metadata and live configuration status."""
    rows = []
    for item in INTEGRATIONS:
        if category and item["category"] != category:
            continue
        required = item["env"]
        present = [key for key in required if os.getenv(key)]
        if required and len(present) == len(required):
            configured = "configured"
        elif present:
            configured = "partially_configured"
        elif required:
            configured = "missing_credentials"
        else:
            configured = item["status"]
        rows.append({
            **{k: v for k, v in item.items() if k != "env"},
            "required_environment": required,
            "configured_status": configured,
        })
    return rows

def get_integration(integration_id: str) -> dict[str, Any] | None:
    for item in list_integrations():
        if item["id"] == integration_id:
            return item
    return None
