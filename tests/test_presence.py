"""The box number conflict check (physical 0xE8, 0xE9, 0xEA).

The packets were captured at one site on 2026-11-29, while System Builder
scanned its devices.
"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiodynet import (
    PRESENCE_ACKNOWLEDGE_COOKIE,
    Message,
    Packet,
    PresenceAcknowledge,
    PresenceAnswer,
    PresenceMode,
    PresenceQuery,
    decode,
)

byte = st.integers(0, 0xFF)

SITE_VECTORS: list[tuple[str, Message]] = [
    # Panel fd:6, first round, then a later round.
    (
        "5cfd06e8fd0603b3",
        PresenceQuery(device_code=0xFD, box=6, mode=PresenceMode.FIRST_ROUND),
    ),
    (
        "5cfd06e8fd0604b2",
        PresenceQuery(device_code=0xFD, box=6, mode=PresenceMode.NEXT_ROUND),
    ),
    # Sensor b3:54.
    (
        "5cb336e8b33603e7",
        PresenceQuery(device_code=0xB3, box=54, mode=PresenceMode.FIRST_ROUND),
    ),
    # Panels answering with their cookies.
    ("5cfd4be90000df94", PresenceAnswer(device_code=0xFD, box=0x4B, cookie=0xDF)),
    ("5cfd21e90000207d", PresenceAnswer(device_code=0xFD, box=0x21, cookie=0x20)),
    # Acknowledgements: byte 5 is 0 for a panel, the box for a sensor.
    (
        "5cfd06ea83000133",
        PresenceAcknowledge(device_code=0xFD, box=6, cookie=0x83),
    ),
    (
        "5cb336eac13601d9",
        PresenceAcknowledge(device_code=0xB3, box=0x36, cookie=0xC1, data_raw=0x36),
    ),
]


@pytest.mark.parametrize(("text", "expected"), SITE_VECTORS)
def test_site_packets(text: str, expected: Message) -> None:
    packet = Packet.from_hex(text)
    assert decode(packet) == expected
    assert expected.to_packet() == packet


def test_acknowledge_flag_default() -> None:
    ack = PresenceAcknowledge(device_code=0xFD, box=6, cookie=0x74)
    assert ack.flag == PRESENCE_ACKNOWLEDGE_COOKIE


def test_query_keeps_bytes_that_differ_from_the_address() -> None:
    packet = Packet.from_hex("5cfd06e8fd0805")  # a box range 6-8, say
    query = decode(packet)
    assert query == PresenceQuery(device_code=0xFD, box=6, mode=5, checked_box=8)
    assert query.to_packet() == packet
    other = PresenceQuery(device_code=0xFD, box=6, mode=3, checked_device_code=0xB3)
    assert decode(other.to_packet()) == other


@given(dev=byte, box=byte, b4=byte, b5=byte, b6=byte)
def test_round_trip(dev: int, box: int, b4: int, b5: int, b6: int) -> None:
    for opcode in (0xE8, 0xE9, 0xEA):
        packet = Packet.build(0x5C, dev, box, opcode, b4, b5, b6)
        assert decode(packet).to_packet() == packet


@pytest.mark.parametrize(
    ("build", "match"),
    [
        (lambda: PresenceQuery(device_code=1, box=1, mode=0x100), "mode must be"),
        (
            lambda: PresenceQuery(device_code=1, box=1, mode=3, checked_box=-1),
            "checked_box must be",
        ),
        (lambda: PresenceAnswer(device_code=1, box=1, cookie=0x100), "cookie must be"),
        (
            lambda: PresenceAnswer(
                device_code=1, box=1, cookie=1, reserved_raw=0x10000
            ),
            "reserved_raw must be",
        ),
        (
            lambda: PresenceAcknowledge(device_code=1, box=1, cookie=1, flag=0x100),
            "flag must be",
        ),
        (
            lambda: PresenceAcknowledge(device_code=1, box=1, cookie=1, data_raw=-1),
            "data_raw must be",
        ),
    ],
)
def test_fields_are_checked(build: object, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        build()  # type: ignore[operator]
