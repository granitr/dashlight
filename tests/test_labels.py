from dashlight.web.hub import localize, sensor_meta


def test_german_labels():
    assert localize(sensor_meta("RPM", "Engine RPM"), "de")["label"] == "Drehzahl"
    assert localize(sensor_meta("OIL_TEMP", "Engine oil temperature"), "de")["label"] == "Öl"
    assert localize(sensor_meta("O2_S1_WR_VOLTAGE", "02 Sensor 1 WR Lambda Voltage"), "de")["label"] == "Lambdasonde S1 (Spannung)"


def test_fallbacks():
    assert localize(sensor_meta("RPM", "Engine RPM"), "en")["label"] == "Engine speed"
    # unknown sensor keeps python-OBD's description
    assert localize(sensor_meta("SOMETHING_NEW", "Some new PID"), "de")["label"] == "Some new PID"
