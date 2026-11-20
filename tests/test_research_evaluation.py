from scripts.evaluate_research_asr import distance, normalized


def test_native_script_normalization_changes_only_metric_formatting():
    text = "నమస్కారం!   మీరు ఎలా ఉన్నారు?"
    assert normalized(text) == "నమస్కారం మీరు ఎలా ఉన్నారు"
    assert text == "నమస్కారం!   మీరు ఎలా ఉన్నారు?"


def test_asr_insertions_are_not_clipped_to_hide_error_rates_above_one():
    assert distance("a","aaaa")/len("a") == 3
    assert distance("hello world".split(),"hello new world".split()) == 1
    assert distance("నమస్కారం", "నమస్కారం") == 0
    assert distance("नमस्ते", "") == len("नमस्ते")
