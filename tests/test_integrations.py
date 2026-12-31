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
