from pathlib import Path


DASHBOARD = Path(__file__).resolve().parents[1] / "static" / "index.html"


def test_storyboard_uses_existing_scene_and_shot_api_routes():
    html = DASHBOARD.read_text(encoding="utf-8")
    assert "/scenes" in html
    assert "/shots" in html
    assert "sceneForm" in html
    assert "shot-form" in html
    assert "name=\"number\"" in html
    assert "name=\"target_seconds\"" in html


def test_paid_shot_generation_requires_cost_approval_and_confirmation():
    html = DASHBOARD.read_text(encoding="utf-8")
    assert "/approve-generation" in html
    assert "/generate" in html
    assert "estimated_cost_usd" in html
    assert "قد تُخصم التكلفة التي وافقت عليها." in html


def test_existing_provider_jobs_are_polled_instead_of_resubmitted():
    html = DASHBOARD.read_text(encoding="utf-8")
    assert "/generation" in html
    assert "Check generation" in html
    assert "shot.provider_job_id" in html


def test_storyboard_api_returns_provider_state_needed_by_the_ui():
    api_source = (DASHBOARD.parents[0].parent / "creatoros" / "main.py").read_text(encoding="utf-8")
    for field in (
        "provider_job_id",
        "provider_name",
        "provider_error",
        "generation_approved",
        "estimated_cost_usd",
    ):
        assert f'"{field}": s.{field}' in api_source


def test_provider_result_is_rendered_and_media_links_are_detected():
    html = DASHBOARD.read_text(encoding="utf-8")
    assert "View provider output / generated media" in html
    assert "Open generated media" in html
    assert "result.result" in html


def test_character_continuity_manager_uses_project_character_api():
    html = DASHBOARD.read_text(encoding="utf-8")
    assert 'id="characterForm"' in html
    assert 'id="characterList"' in html
    assert "/characters" in html
    assert "canonical_appearance" in html
    assert "wardrobe_rules" in html


def test_shot_creation_submits_selected_character_ids():
    html = DASHBOARD.read_text(encoding="utf-8")
    assert "character_ids=formData.getAll('character_ids')" in html
    assert "characterSelect.multiple=true" in html
    assert "data.character_ids=formData.getAll('character_ids')" in html


def test_ai_runtime_and_internet_research_controls_use_authenticated_endpoints():
    html = DASHBOARD.read_text(encoding="utf-8")
    for element_id in ("adminKey", "unlockAI", "aiModelList", "researchForm", "researchResults"):
        assert f'id="{element_id}"' in html
    assert "'/ai/models'" in html
    assert "'/ai/models/health'" in html
    assert "'/research/'+mode" in html
    assert "X-CreatorOS-Key" in html
    assert "localStorage" not in html
