import pytest
from creatoros.media_pipeline import validate_luma_output_url, MediaIngestError

@pytest.mark.parametrize("url", [
    "https://bucket.s3.amazonaws.com/generation.mp4?signature=secret",
    "https://bucket.s3.us-east-1.amazonaws.com/generation.mp4?signature=secret",
])
def test_accepts_https_s3_output_urls(url):
    validate_luma_output_url(url)

@pytest.mark.parametrize("url", [
    "http://bucket.s3.amazonaws.com/video.mp4",
    "https://evil.example/video.mp4",
    "https://bucket.s3.amazonaws.com.evil.example/video.mp4",
    "https://user:pass@bucket.s3.amazonaws.com/video.mp4",
    "file:///etc/passwd",
])
def test_rejects_untrusted_output_urls(url):
    with pytest.raises(MediaIngestError):
        validate_luma_output_url(url)
