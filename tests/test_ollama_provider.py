import pytest

from creatoros.ollama_provider import OllamaProviderError, parse_json_content


def test_parse_json_object():
    assert parse_json_content('{"summary":"ready","deliverables":{}}')["summary"] == "ready"


def test_parse_json_code_fence():
    assert parse_json_content('```json\n{"summary":"ready"}\n```')["summary"] == "ready"


@pytest.mark.parametrize("content", ["not json", "[]", "null", ""])
def test_reject_non_object_or_invalid_json(content):
    with pytest.raises(OllamaProviderError):
        parse_json_content(content)
