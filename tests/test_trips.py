from dashlight.web.trips import TripDetector


def feed(det, readings):
    return [(t, ev) for t, rpm in readings if (ev := det.update(t, rpm))]


def test_starts_after_5s_above_400():
    d = TripDetector()
    assert feed(d, [(t, 800) for t in range(5)]) == []
    assert d.update(5, 800) == "start"
    assert d.running


def test_short_blip_no_start():
    d = TripDetector()
    events = feed(d, [(t, 800) for t in range(4)] + [(t, 0) for t in range(4, 60)])
    assert events == [] and not d.running


def test_ends_after_30s_off():
    d = TripDetector()
    feed(d, [(t, 800) for t in range(0, 100)])
    assert d.running
    assert feed(d, [(t, 0) for t in range(100, 130)]) == []
    assert d.update(130, 0) == "end"
    assert not d.running


def test_none_counts_as_off_and_ends_once():
    d = TripDetector()
    feed(d, [(t, 800) for t in range(0, 100)])
    events = feed(d, [(t, None) for t in range(100, 400)])
    assert events == [(130, "end")]


def test_idle_stays_running():
    d = TripDetector()
    events = feed(d, [(t, 750) for t in range(0, 600)])
    assert events == [(5, "start")]


def test_brief_stall_does_not_end_trip():
    d = TripDetector()
    feed(d, [(t, 800) for t in range(0, 50)])
    events = feed(d, [(t, 0) for t in range(50, 60)] + [(t, 900) for t in range(60, 200)])
    assert events == [] and d.running
