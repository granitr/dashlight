"""Pure decoding of OBD-II response payloads (no adapter needed, unit-tested).

python-OBD hands us each ECU's reassembled payload (message.data), starting
with the response service byte (request + 0x40). We decode those ourselves
where python-OBD loses information: per-ECU trouble codes, mode 0A, and the
VIN (python-OBD 0.7.3 truncates it on some cars).
"""
from __future__ import annotations

from typing import Iterable, Optional, Sequence

DTC_SERVICES = {0x43: "stored", 0x47: "pending", 0x4A: "permanent"}

# Conventional 11-bit CAN response IDs (ISO 15765-4); actual roles vary by car.
ECU_NAMES = {
    0x7E8: "Engine (ECM)",
    0x7E9: "Transmission (TCM)",
    0x7EA: "ECU #3 (often hybrid/ABS)",
    0x7EB: "ECU #4",
    0x7EC: "ECU #5",
    0x7ED: "ECU #6",
    0x7EE: "ECU #7",
    0x7EF: "ECU #8",
}


def decode_dtc(b0: int, b1: int) -> Optional[str]:
    """Two bytes -> 'P0123'. None for the 0000 padding."""
    if b0 == 0 and b1 == 0:
        return None
    letter = "PCBU"[b0 >> 6]
    return f"{letter}{(b0 >> 4) & 0x3}{b0 & 0xF:X}{b1 >> 4:X}{b1 & 0xF:X}"


def decode_dtc_payload(data: Sequence[int], is_can: bool = True) -> list[str]:
    """Payload of a mode 03/07/0A response -> list of codes (order kept,
    duplicates kept: some ECUs really report a code twice).

    CAN responses carry a count byte after the service byte; legacy protocols don't.
    """
    if not data:
        return []
    body = list(data[1:]) if data[0] in DTC_SERVICES else list(data)
    if is_can and body:
        count, body = body[0], body[1:]
        body = body[: count * 2] if count * 2 <= len(body) else body
    codes = []
    for i in range(0, len(body) - 1, 2):
        code = decode_dtc(body[i], body[i + 1])
        if code:
            codes.append(code)
    return codes


def decode_vin(payloads: Iterable[Sequence[int]]) -> Optional[str]:
    """Mode 09 PID 02 payload(s) -> 17-character VIN, or None."""
    for data in payloads:
        b = bytes(data)
        if b[:2] == b"\x49\x02":
            b = b[2:]
            if b and b[0] == 0x01:  # CAN: number-of-data-items byte
                b = b[1:]
        text = "".join(chr(x) for x in b if 0x30 <= x <= 0x5A or 0x61 <= x <= 0x7A).upper()
        if len(text) >= 17:
            return text[-17:]
    return None


_VIN_VALUES = {**{str(i): i for i in range(10)},
               **dict(zip("ABCDEFGH", range(1, 9))), **dict(zip("JKLMN", range(1, 6))),
               "P": 7, "R": 9, **dict(zip("STUVWXYZ", range(2, 10)))}
_VIN_WEIGHTS = [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2]


def vin_check_digit_ok(vin: str) -> Optional[bool]:
    """North-American check digit (position 9). European VINs often don't use
    it, so False there isn't an error; None if the VIN can't be evaluated."""
    if len(vin) != 17 or any(c not in _VIN_VALUES for c in vin):
        return None
    total = sum(_VIN_VALUES[c] * w for c, w in zip(vin, _VIN_WEIGHTS))
    expected = "X" if total % 11 == 10 else str(total % 11)
    return vin[8] == expected


WMI = {
    "WDD": "Mercedes-Benz (passenger car)", "WDB": "Mercedes-Benz", "WDC": "Mercedes-Benz (SUV)",
    "WMW": "MINI", "WBA": "BMW", "WBS": "BMW M", "WBY": "BMW i", "WAU": "Audi", "WUA": "Audi Sport",
    "WVW": "Volkswagen", "WV1": "Volkswagen Commercial", "WV2": "Volkswagen Bus/Van", "WP0": "Porsche",
    "WP1": "Porsche SUV", "TMB": "Škoda", "VSS": "SEAT", "VF1": "Renault", "VF3": "Peugeot",
    "VF7": "Citroën", "ZFA": "Fiat", "ZAR": "Alfa Romeo", "YV1": "Volvo", "SAJ": "Jaguar",
    "SAL": "Land Rover", "WF0": "Ford Germany", "W0L": "Opel", "W0V": "Opel", "JTD": "Toyota",
    "JT2": "Toyota", "SB1": "Toyota UK", "JHM": "Honda", "JN1": "Nissan", "VNK": "Toyota France",
    "KMH": "Hyundai", "TMA": "Hyundai Czech", "KNA": "Kia", "U5Y": "Kia Slovakia", "JMZ": "Mazda",
    "JF1": "Subaru", "1G1": "Chevrolet", "1FA": "Ford USA", "5YJ": "Tesla",
}


def describe_vin(vin: str) -> dict:
    return {
        "vin": vin,
        "wmi": vin[:3],
        "manufacturer": WMI.get(vin[:3]),
        "check_digit_valid": vin_check_digit_ok(vin),
    }


def ecu_name(tx_id: Optional[int]) -> str:
    if tx_id is None:
        return "unknown"
    return ECU_NAMES.get(tx_id, f"ECU 0x{tx_id:X}")
