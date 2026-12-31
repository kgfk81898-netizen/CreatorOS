import pytest

from creatoros.fal_provider import _validate_queue_url


@pytest.mark.parametrize(
    "url",
    [
        "https://queue.fal.run/model/requests/abc/status",
        "https://queue.fal.run/model/requests/abc",
        "https://QUEUE.FAL.RUN/model/requests/abc/status",
        "https://queue.fal.run:443/model/requests/abc/status",
    ],
)
def test_validate_queue_url_accepts_fal_queue_urls(url):
    assert _validate_queue_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "http://queue.fal.run/model/status",
        "https://fal.run/model/status",
        "https://queue.fal.run.attacker.example/model/status",
        "https://attacker.example/model/status",
        "https://user:secret@queue.fal.run/model/status",
        "https://queue.fal.run:8443/model/status",
        "https://127.0.0.1/model/status",
        "https://queue.fal.run/model/status#fragment",
    ],
)
def test_validate_queue_url_rejects_untrusted_urls(url):
    with pytest.raises(ValueError):
        _validate_queue_url(url)


def test_validate_queue_url_rejects_malformed_port():
    with pytest.raises(ValueError):
        _validate_queue_url("https://queue.fal.run:not-a-port/model/status")
