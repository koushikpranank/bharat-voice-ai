from services.evaluation import error_counts, summarize


def test_error_metrics_and_missing_languages():
    assert error_counts("one two", "one three")["word_errors"] == 1
    assert error_counts("", "one")["word_errors"] == 1
    assert error_counts("నమస్కారం", "నమస్కారం")["character_errors"] == 0
    report = summarize([{"language_code": "te-IN", "status": "ok", "elapsed_ms": 500,
                         **error_counts("one two", "one") }])
    assert report["te-IN"]["wer"] == .5
    assert report["te-IN"]["latency_ms"]["p95"] == 500
    assert report["hi-IN"]["wer"] is None
    assert report["hi-IN"]["release_status"] == "evidence_pending"
