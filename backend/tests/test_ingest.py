from app.pipeline.ingest import host_allowed


def test_allows_youtube_and_bilibili_hosts():
    assert host_allowed("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert host_allowed("https://youtu.be/dQw4w9WgXcQ")
    assert host_allowed("https://www.bilibili.com/video/BV1xx411c7mD")
    assert host_allowed("https://b23.tv/abcdef")


def test_rejects_arbitrary_hosts():
    assert not host_allowed("https://example.com/video.mp4")
    assert not host_allowed("https://evil-youtube.com/watch?v=1")
