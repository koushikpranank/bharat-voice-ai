import hashlib

import httpx
import pytest

from research.corpus import RangeFile, registry, split_records, text_digest


def test_source_catalogue_distinguishes_training_evaluation_and_gated_data():
    entries = {row["id"]: row for row in registry()["datasets"]}
    assert len(entries) >= 14
    assert entries["fleurs"]["role"] == "evaluation_only"
    assert entries["indicvoices_r"]["access"] == "gated_contact_sharing"
    assert entries["openslr66"]["license"] == "CC-BY-SA-4.0"
    assert entries["ravdess"]["role"] == "optional_noncommercial_expressivity_research"


def test_speakers_text_and_identical_audio_do_not_leak_between_splits():
    rows = [{"id":f"{speaker}:{clip}","speaker_id":f"speaker:{speaker}","language_code":"te-IN",
             "text":"Shared prompt" if clip == 0 else f"Speaker {speaker} unique {clip}",
             "audio_sha256":hashlib.sha256(f"{speaker}:{clip}".encode()).hexdigest()}
            for speaker in range(6) for clip in range(4)]
    splits = split_records(rows)
    for first,second in [("train","validation"),("train","test"),("validation","test")]:
        assert not {r["speaker_id"] for r in splits[first]} & {r["speaker_id"] for r in splits[second]}
        assert not {text_digest(r["text"]) for r in splits[first]} & {text_digest(r["text"]) for r in splits[second]}
        assert not {r["audio_sha256"] for r in splits[first]} & {r["audio_sha256"] for r in splits[second]}


def test_partial_zip_download_refuses_a_server_ignoring_ranges():
    def handle(request):
        if request.method == "HEAD":
            return httpx.Response(200, headers={"content-length":"32"})
        return httpx.Response(200,content=b"x"*32)
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        remote = RangeFile(client,"https://example.test/archive.zip",100)
        with pytest.raises(ValueError,match="did not honor"):
            remote.read(1)


def test_range_budget_stops_before_large_download():
    calls = []
    def handle(request):
        calls.append(request.method)
        return httpx.Response(200,headers={"content-length":"1000"})
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        remote = RangeFile(client,"https://example.test/archive.zip",10)
        with pytest.raises(ValueError,match="budget"):
            remote.read(1)
    assert calls == ["HEAD"]


def test_ignored_range_body_is_never_downloaded():
    consumed = []
    class UnexpectedBody(httpx.SyncByteStream):
        def __iter__(self):
            consumed.append(True)
            yield b"this could be a very large archive"
    def handle(request):
        if request.method == "HEAD":
            return httpx.Response(200, headers={"content-length":"1000000000"})
        return httpx.Response(200, stream=UnexpectedBody())
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        remote = RangeFile(client, "https://example.test/archive.zip", 1024*1024)
        with pytest.raises(ValueError, match="did not honor"):
            remote.read(1)
    assert consumed == []


@pytest.mark.parametrize("payload,valid", [(b"x"*32, True), (b"x"*33, False)])
def test_streamed_range_length_is_checked_and_valid_bytes_are_cached(payload, valid):
    calls = []
    def handle(request):
        calls.append(request.method)
        if request.method == "HEAD":
            return httpx.Response(200, headers={"content-length":"32"})
        return httpx.Response(206, headers={"content-range":"bytes 0-31/32"}, stream=httpx.ByteStream(payload))
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        remote = RangeFile(client, "https://example.test/archive.zip", 100)
        if valid:
            assert remote.read(4) == b"xxxx"
            remote.seek(0)
            assert remote.read(4) == b"xxxx"
            assert calls == ["HEAD", "GET"]
        else:
            with pytest.raises(ValueError, match="declared size"):
                remote.read(4)


def test_transient_range_failure_is_retried_without_downloading_an_archive():
    requests = []
    def handle(request):
        if request.method == "HEAD":
            return httpx.Response(200,headers={"content-length":"32"})
        requests.append(request.headers["range"])
        if len(requests) == 1:
            raise httpx.RemoteProtocolError("connection closed",request=request)
        return httpx.Response(206,headers={"content-range":"bytes 0-31/32"},stream=httpx.ByteStream(b"x"*32))
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        remote = RangeFile(client,"https://example.test/archive.zip",100)
        assert remote.read(4) == b"xxxx"
        assert requests == ["bytes=0-31","bytes=0-31"]
        assert remote.transferred == 32
