from scripts import measure_latency as ml


def test_summarize_reports_the_first_call_apart_from_the_warm_ones():
    s = ml.summarize([30.0, 2.0, 4.0, 3.0])

    assert s["calls"] == 4
    assert s["first_call"] == 30.0
    assert s["median"] == 3.0
    assert s["mean"] == 3.0
    assert s["fastest"] == 2.0
    assert s["slowest"] == 4.0


def test_summarize_with_a_single_call_uses_it_for_everything():
    s = ml.summarize([5.0])

    assert s["first_call"] == s["median"] == s["slowest"] == 5.0


def test_spread_takes_items_evenly_across_the_list():
    assert ml.spread(list(range(36)), 6) == [0, 6, 12, 18, 24, 30]
    assert ml.spread([1, 2, 3], 10) == [1, 2, 3]
