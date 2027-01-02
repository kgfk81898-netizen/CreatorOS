from pathlib import Path


DASHBOARD = Path(__file__).resolve().parents[1] / "static" / "index.html"
API_SOURCE = DASHBOARD.parents[0].parent / "creatoros" / "main.py"


def test_storyboard_uses_existing_scene_and_shot_api_routes():
    html = DASHBOARD.read_text(encoding="utf-8")
    assert "/scenes" in html
    assert "/shots" in html
    assert "sceneForm" in html
    assert "shot-form" in html
    assert 'name="number"' in html
    assert 'name="target_seconds"' in html


def test_video_generation_requires_shot_cost_approval_and_second_confirmation():
    html = DASHBOARD.read_text(encoding="utf-8")
    assert "/approve-generation" in html
    assert "'/generate'" in html
    assert "estimated_cost_usd" in html
    assert "لن يتم التوليد الآن" in html
    assert "هل تؤكد الإرسال؟" in html
    assert "قد تُخصم رسوم التوليد" in html


def test_provider_jobs_are_polled_instead_of_resubmitted():
    html = DASHBOARD.read_text(encoding="utf-8")
    assert "'/generation'" in html
    assert "تحديث حالة " in html
    assert "shot.provider_job_id" in html
    assert "minimax_hailuo_2_3" in html
    assert "provider_name==='luma_ray_3_2'" in html


def test_storyboard_api_returns_provider_state_needed_by_the_ui():
    api_source = API_SOURCE.read_text(encoding="utf-8")
    for field in (
        "provider_job_id",
        "provider_name",
        "provider_error",
        "generation_approved",
        "estimated_cost_usd",
    ):
        assert f'"{field}": s.{field}' in api_source


def test_archived_provider_mp4_can_be_previewed_and_downloaded_with_authenticated_fetch():
    html = DASHBOARD.read_text(encoding="utf-8")
    assert "fetchArchivedMediaBlob" in html
    assert "X-CreatorOS-Key" in html
    assert "video.controls=true" in html
    assert "تنزيل ملف MP4" in html
    assert "/media" in html


def test_provider_result_can_be_archived_before_preview():
    html = DASHBOARD.read_text(encoding="utf-8")
    assert "archive-luma" in html
    assert "archive-minimax" in html
    assert "أرشفة MP4 على الخادم" in html
    assert "startsWith('file://')" in html


def test_media_endpoint_is_project_scoped_and_uses_local_media_path():
    api_source = API_SOURCE.read_text(encoding="utf-8")
    assert '@app.get("/projects/{project_id}/shots/{shot_id}/media")' in api_source
    assert "scene.project_id != project_id" in api_source
    assert "local_media_path(shot.asset_url" in api_source
    assert 'media_type="video/mp4"' in api_source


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


def test_project_review_cut_can_be_downloaded_from_scoped_media_directory():
    api_source = API_SOURCE.read_text(encoding="utf-8")
    assert '@app.get("/projects/{project_id}/review-cut")' in api_source
    assert 'path = project_dir / "review-cut.mp4"' in api_source
    assert 'media_type="video/mp4"' in api_source


def test_storyboard_exposes_picture_cut_assembly_and_download_action():
    html = DASHBOARD.read_text(encoding="utf-8")
    assert 'id="assemblePictureCut"' in html
    assert "/assemble-picture-cut" in html
    assert "/review-cut" in html
    assert "assembleAndDownloadPictureCut" in html


def test_minimax_archive_endpoint_refreshes_and_validates_media_before_saving():
    api_source = API_SOURCE.read_text(encoding="utf-8")
    assert '@app.post("/projects/{project_id}/shots/{shot_id}/archive-minimax")' in api_source
    assert "MiniMaxHailuoProvider().status(shot.provider_job_id)" in api_source
    assert "download_luma_video(url, destination, settings.media_max_bytes)" in api_source
    assert "probe_video(destination, settings.ffprobe_binary)" in api_source


def test_storyboard_displays_provider_neutral_generation_request_id():
    html = DASHBOARD.read_text(encoding="utf-8")
    assert "result.request_id||result.generation_id" in html
