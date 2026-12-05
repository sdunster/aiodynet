"""Motion sensor queries: physical 0xB7/0xB8 and 0xC6/0xC7.

The packets were captured on 2026-12-01 while a D5Sen (box 93, 0x5D) with
a 120 s no-motion timeout was polled, idle and shortly after motion.
"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiodynet import (
    Message,
    MotionLevelReport,
    Packet,
    PhysicalStateReport,
    PhysicalStateType,
    RequestMotionLevel,
    RequestPhysicalState,
    decode,
)

PANTRY = {"device_code": 0xB3, "box": 0x5D}
byte = st.integers(0, 0xFF)

SITE_VECTORS: list[tuple[str, Message]] = [
    (
        "5cb35db7020000db",
        RequestPhysicalState(**PANTRY, state_type=PhysicalStateType.MOTION_TIMER),
    ),
    ("5cb35db70d0000d0", RequestPhysicalState(**PANTRY, state_type=0x0D)),
    ("5cb35db7100000cd", RequestPhysicalState(**PANTRY, state_type=0x10)),
    ("5cb35db802fff0eb", PhysicalStateReport(**PANTRY, state_type=2, value=0xFFF0)),
    ("5cb35db802006872", PhysicalStateReport(**PANTRY, state_type=2, value=104)),
    ("5cb35db80d0000cf", PhysicalStateReport(**PANTRY, state_type=0x0D, value=0)),
    ("5cb35dc6000000ce", RequestMotionLevel(**PANTRY)),
    ("5cb35dc7000000cd", MotionLevelReport(**PANTRY, detector=0, level_raw=0)),
]


@pytest.mark.parametrize(("text", "expected"), SITE_VECTORS)
def test_site_packets(text: str, expected: Message) -> None:
    packet = Packet.from_hex(text)
    assert decode(packet) == expected
    assert expected.to_packet() == packet


@pytest.mark.parametrize(
    ("state_type", "value", "seconds"),
    [
        (PhysicalStateType.MOTION_TIMER, 104, 104),
        (PhysicalStateType.MOTION_TIMER, 88, 88),
        (PhysicalStateType.MOTION_TIMER, 0x7FFF, 0x7FFF),
        (PhysicalStateType.MOTION_TIMER, 0, 0),
        (PhysicalStateType.MOTION_TIMER, 0xFFFD, -3),  # 3 s after the timeout
        (PhysicalStateType.MOTION_TIMER, 0xFFF0, -16),
        (PhysicalStateType.MOTION_TIMER, 0xFD6F, -657),
        (PhysicalStateType.LIGHT_LEVEL, 104, None),
    ],
)
def test_motion_timer(state_type: int, value: int, seconds: int | None) -> None:
    report = PhysicalStateReport(**PANTRY, state_type=state_type, value=value)
    assert report.motion_timer_s == seconds


def test_lux_is_none_for_the_motion_timer() -> None:
    report = PhysicalStateReport(**PANTRY, state_type=2, value=104)
    assert report.lux is None


@given(dev=byte, box=byte, b4=byte, b5=byte, b6=byte)
def test_reports_round_trip(dev: int, box: int, b4: int, b5: int, b6: int) -> None:
    packet = Packet.build(0x5C, dev, box, 0xC7, b4, b5, b6)
    assert decode(packet).to_packet() == packet


@given(dev=byte, box=byte, item=byte)
def test_requests_round_trip(dev: int, box: int, item: int) -> None:
    for opcode in (0xB7, 0xC6):
        packet = Packet.build(0x5C, dev, box, opcode, item, 0, 0)
        assert decode(packet).to_packet() == packet


@pytest.mark.parametrize(
    ("build", "match"),
    [
        (lambda: RequestPhysicalState(**PANTRY, state_type=256), "state_type must"),
        (lambda: RequestMotionLevel(**PANTRY, detector=-1), "detector must"),
        (
            lambda: MotionLevelReport(**PANTRY, detector=0, level_raw=0x10000),
            "level_raw must",
        ),
        (
            lambda: MotionLevelReport(**PANTRY, detector=256, level_raw=0),
            "detector must",
        ),
    ],
)
def test_fields_are_checked(build: object, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        build()  # type: ignore[operator]
