"""Server-managed media provider selection.

Only providers with server-side credentials are eligible. Prefer fal when
configured, then MiniMax Hailuo 2.3 for supported durations, then Luma Ray 3.2.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderSelection:
    name: str
    reason: str


def select_video_provider(
    *,
    fal_key: str = "",
    fal_video_endpoint: str = "",
    minimax_api_key: str = "",
    luma_api_key: str = "",
    duration_seconds: int,
) -> ProviderSelection | None:
    if fal_key.strip() and fal_video_endpoint.strip():
        return ProviderSelection("fal", "configured_server_credentials")
    if minimax_api_key.strip() and 4 <= duration_seconds <= 15:
        return ProviderSelection("minimax_h3", "configured_server_credentials")
    if minimax_api_key.strip() and duration_seconds in (6, 10):
        return ProviderSelection("minimax_hailuo_2_3", "configured_server_credentials")
    if luma_api_key.strip() and duration_seconds in (5, 10):
        return ProviderSelection("luma_ray_3_2", "configured_server_credentials")
    return None
