import httpx
import pytest

from content_metadata.sources import FetchError
from content_metadata.sources.file import FileFetcher
from content_metadata.sources.http import HttpFetcher
from content_metadata.sources.ytdlp import YtDlpFetcher


def test_file_fetcher_uri_and_path(tmp_path):
    f = tmp_path / "a b.mp3"
    f.write_bytes(b"x")
    fetcher = FileFetcher()
    for uri in (f.as_uri(), str(f)):
        assert fetcher.can_handle(uri)
        assert fetcher.fetch(uri, tmp_path).path == f
    with pytest.raises(FetchError):
        fetcher.fetch((tmp_path / "missing.mp4").as_uri(), tmp_path)


def _client(content_type: str) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"media-bytes", headers={"content-type": content_type})

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_http_fetcher_downloads_and_caches(tmp_path):
    fetcher = HttpFetcher(client=_client("video/mp4"))
    got = fetcher.fetch("https://example.com/media/clip.mp4?sig=1", tmp_path)
    assert got.path.name == "clip.mp4" and got.path.read_bytes() == b"media-bytes"

    # Second fetch must not hit the network.
    def no_network(request: httpx.Request) -> httpx.Response:
        raise AssertionError("network used despite cached download")

    offline = HttpFetcher(client=httpx.Client(transport=httpx.MockTransport(no_network)))
    assert offline.fetch("https://example.com/media/clip.mp4?sig=1", tmp_path).path == got.path


def test_http_fetcher_rejects_html(tmp_path):
    with pytest.raises(FetchError, match="Not an audio/video"):
        HttpFetcher(client=_client("text/html")).fetch("https://example.com/page", tmp_path)


def test_ytdlp_routing():
    f = YtDlpFetcher(format="b")
    assert f.can_handle("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert f.can_handle("https://youtu.be/dQw4w9WgXcQ")
    assert not f.can_handle("https://example.com/files/clip.mp4")
    assert not f.can_handle("file:///tmp/clip.mp4")
