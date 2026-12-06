from dashlight.web.repair import add_check, add_drive, new_watch, supersede


def test_new_watch_shape():
    w = new_watch(["P010C"], "dashlight")
    assert w == {"codes_before": ["P010C"], "source": "dashlight", "checks": [], "drives": 0, "engine_s": 0.0,
                 "verdict": "watching", "verdict_ts": None, "returned": []}


def test_returned_on_first_check_with_pending_code():
    w = add_check(new_watch(["P010C"], "dashlight"), 100.0, {"P010C": ["pending"]}, 1.2)
    assert w["verdict"] == "returned" and w["verdict_ts"] == 100.0
    assert w["returned"] == [{"code": "P010C", "kinds": ["pending"], "t": 100.0, "km": 1.2}]


def test_returned_lists_first_appearance_only():
    w = new_watch([], "detected")
    w = add_check(w, 10.0, {"P0101": ["pending"]}, None)
    w = add_check(w, 20.0, {"P0101": ["pending", "stored"], "P0420": ["stored"]}, None)
    assert [(r["code"], r["t"]) for r in w["returned"]] == [("P0101", 10.0)]


def test_passed_by_two_drives_and_ten_minutes():
    w = new_watch(["P010C"], "dashlight")
    w = add_check(w, 10.0, {}, None)
    w = add_drive(w, 300)
    assert w["verdict"] == "watching"
    w = add_drive(w, 400)
    assert w["verdict"] == "passed" and w["drives"] == 2 and w["engine_s"] == 700


def test_not_passed_with_one_long_drive():
    w = add_drive(new_watch(["P010C"], "dashlight"), 900)
    assert w["verdict"] == "watching"


def test_passed_by_distance_without_drives():
    w = add_check(new_watch(["P010C"], "dashlight"), 10.0, {}, 51.0)
    assert w["verdict"] == "passed"


def test_unknown_distance_still_passes_by_drives():
    w = new_watch(["P010C"], "dashlight")
    for t in (1.0, 2.0, 3.0):
        w = add_check(w, t, {}, None)
    w = add_drive(add_drive(w, 360), 360)
    assert w["verdict"] == "passed"


def test_final_verdict_sticks():
    w = add_check(new_watch(["P010C"], "dashlight"), 10.0, {"P010C": ["stored"]}, None)
    w = add_check(w, 20.0, {}, 80.0)
    w = add_drive(add_drive(w, 600), 600)
    assert w["verdict"] == "returned" and w["verdict_ts"] == 10.0


def test_passed_then_code_appears_stays_passed():
    w = add_check(new_watch([], "dashlight"), 10.0, {}, 60.0)
    w = add_check(w, 20.0, {"P0300": ["pending"]}, 61.0)
    assert w["verdict"] == "passed"


def test_supersede_watching():
    w = supersede(new_watch(["P010C"], "dashlight"), 50.0)
    assert w["verdict"] == "superseded" and w["verdict_ts"] == 50.0
