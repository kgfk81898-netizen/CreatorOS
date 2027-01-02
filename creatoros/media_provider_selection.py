"""Server-managed media provider selection.

Users never supply provider API keys. Credentials are configured once by the
platform operator and are read only by the backend. Selection is deterministic:
prefer the configured fal queue adapter, then Luma Ray 3.2 when shot duration
is supported. Never infer that a provider is usable from a catalog entry alone.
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
    luma_api_key: str = "",
    duration_seconds: int,
) -> ProviderSelection | None:
    if fal_key.strip() and fal_video_endpoint.strip():
        return ProviderSelection("fal", "configured_server_credentials")
    if luma_api_key.strip() and duration_seconds in (5, 10):
        return ProviderSelection("luma_ray_3_2", "configured_server_credentials")
    return None
