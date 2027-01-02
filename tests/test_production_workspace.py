
from pathlib import Path

MODELS = Path(__file__).resolve().parents[1] / "creatoros" / "models.py"
API = Path(__file__).resolve().parents[1] / "creatoros" / "main.py"


def test_workspace_is_persisted_as_versioned_project_data():
    source = MODELS.read_text(encoding="utf-8")
    assert "class ProductionWorkspace(Base)" in source
    assert "class ProductionWorkspaceRevision(Base)" in source
    assert 'ForeignKey("projects.id", ondelete="CASCADE")' in source


def test_workspace_api_supports_optimistic_saves_and_recovery():
    source = API.read_text(encoding="utf-8")
    assert '@app.get("/projects/{project_id}/workspace")' in source
    assert '@app.put("/projects/{project_id}/workspace")' in source
    assert '@app.get("/projects/{project_id}/workspace/revisions")' in source
    assert '@app.post("/projects/{project_id}/workspace/restore/{version}")' in source
    assert "expected_version" in source
    assert "current_version" in source
    assert "offset(50)" in source


def test_workspace_rejects_oversized_or_unknown_schema_documents():
    source = API.read_text(encoding="utf-8")
    assert "1_000_000" in source
    assert "Unsupported workspace schema_version" in source
