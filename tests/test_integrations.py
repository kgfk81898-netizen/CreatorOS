from creatoros.integrations import get_integration, list_integrations


def test_catalog_contains_game_engines_and_creation_tools():
    rows = {item["id"]: item for item in list_integrations()}
    for key in ("unreal_engine", "unity", "blender", "meshy", "tripo", "runway", "elevenlabs"):
        assert key in rows
        assert rows[key]["capabilities"]


def test_category_filter_returns_only_matching_items():
    rows = list_integrations("game_engine")
    assert rows
    assert all(item["category"] == "game_engine" for item in rows)


def test_meshy_reports_missing_credentials(monkeypatch):
    monkeypatch.delenv("CREATOROS_MESHY_API_KEY", raising=False)
    item = get_integration("meshy")
    assert item is not None
    assert item["configured_status"] == "missing_credentials"


def test_unknown_integration_returns_none():
    assert get_integration("not-a-real-integration") is None

def test_catalog_exposes_internet_model_gateway_and_worker_layers():
    rows = {item["id"]: item for item in list_integrations()}
    assert rows["brave_search"]["category"] == "internet_research"
    assert "web_search" in rows["brave_search"]["capabilities"]
    assert rows["litellm_proxy"]["category"] == "llm_gateway"
    assert "multi_model_routing" in rows["litellm_proxy"]["capabilities"]
    assert rows["acp_coding_agents"]["category"] == "engineering_agents"
    assert rows["local_creative_worker"]["category"] == "creative_applications"


def test_brave_search_reports_missing_credentials(monkeypatch):
    monkeypatch.delenv("CREATOROS_BRAVE_SEARCH_API_KEY", raising=False)
    item = get_integration("brave_search")
    assert item is not None
    assert item["configured_status"] == "missing_credentials"
