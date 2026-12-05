"""DyNet 2 status requests (0x82), captured at one site on 2026-11-27.

System Builder (0xDA box 1) polled D5Sen sensors with these and labelled
each; the gateway's greeting is the same frame type.
"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiodynet import (
    Dynet2Frame,
    Dynet2StatusReply,
    Dynet2StatusRequest,
    StatusQuery,
    UnknownDynet2Message,
    decode,
)


def poll(query: int, box: int) -> Dynet2StatusRequest:
    return Dynet2StatusRequest(
        device_code=0xB3, box=box, source_device_code=0xDA, source_box=1, query=query
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # System Builder: PE Cell status, filtered LL, user cal, min 1 max 1.
        (
            "ac 04 82 da 00 01 b3 00 2a 04 03 00 01 00 01 00 00 00 9d f3",
            poll(StatusQuery.PE_CELL_LIGHT_LEVEL, 42),
        ),
        # System Builder: PE Cell status, Filtered Raw LL, min 1 max 1.
        (
            "ac 04 82 da 00 01 b3 00 1d 04 01 00 01 00 01 00 00 00 0b e4",
            poll(StatusQuery.PE_CELL_RAW_LIGHT_LEVEL, 29),
        ),
        # System Builder: Request Motion status, power level, min 1 max 1.
        (
            "ac 04 82 da 00 01 b3 00 1d 05 01 00 01 00 01 00 00 00 14 e5",
            poll(StatusQuery.MOTION_POWER_LEVEL, 29),
        ),
    ],
)
def test_site_frames(text: str, expected: Dynet2StatusRequest) -> None:
    frame = Dynet2Frame.from_hex(text)
    assert decode(frame) == expected
    assert expected.to_frame() == frame


def test_padding_must_be_zero() -> None:
    frame = Dynet2Frame.from_hex(
        "ac 04 82 da 00 01 b3 00 1d 05 01 00 01 00 01 00 00 01"
    )
    assert decode(frame) == UnknownDynet2Message(frame=frame)


def test_query_range_is_checked() -> None:
    with pytest.raises(ValueError, match="query must be 0-65535"):
        poll(0x10000, 29)


word = st.integers(0, 0xFFFF)


@given(
    st.builds(
        Dynet2StatusRequest,
        device_code=st.integers(0, 0xFF),
        box=word,
        source_device_code=st.integers(0, 0xFF),
        source_box=word,
        query=word,
        first=word,
        last=word,
    )
)
def test_round_trip(message: Dynet2StatusRequest) -> None:
    assert decode(message.to_frame()) == message


@pytest.mark.parametrize(
    ("text", "box", "volts"),
    [
        # D5Sens answering bus voltage polls, captured 2026-11-29.
        (
            "ac 05 83 b3 00 1d da 00 01 00 00 14 00 00 00 00 00 00 8c 00 00 00 5d 7f",
            29,
            14.0,
        ),
        (
            "ac 05 83 b3 00 3a da 00 01 00 00 14 00 00 00 00 00 00 89 00 00 00 3e 99",
            58,
            13.7,
        ),
        (
            "ac 05 83 b3 00 0d da 00 01 00 00 14 00 00 00 00 00 00 8d 00 00 00 51 70",
            13,
            14.1,
        ),
    ],
)
def test_bus_voltage_reply(text: str, box: int, volts: float) -> None:
    frame = Dynet2Frame.from_hex(text)
    reply = decode(frame)
    assert reply == Dynet2StatusReply(
        device_code=0xB3,
        box=box,
        target_device_code=0xDA,
        target_box=1,
        query=StatusQuery.BUS_VOLTAGE,
        data_raw=bytes((0, 0, round(volts * 10), 0, 0, 0)),
    )
    assert reply.volts == volts
    assert reply.to_frame() == frame


def test_bus_voltage_request() -> None:
    request = Dynet2StatusRequest(
        device_code=0xB3,
        box=29,
        source_device_code=0xDA,
        source_box=1,
        query=StatusQuery.BUS_VOLTAGE,
        first=0,
        last=0,
    )
    assert decode(request.to_frame()) == request
    assert request.to_frame() == Dynet2Frame.from_hex(
        "ac 04 82 da 00 01 b3 00 1d 00 14 00 00 00 00 00 00 00"
    )


def reply(**fields: object) -> Dynet2StatusReply:
    values: dict[str, object] = {
        "device_code": 0xB3,
        "box": 29,
        "target_device_code": 0xDA,
        "target_box": 1,
        "query": 0x0501,
        "data_raw": b"\x00\x05",
    }
    values.update(fields)
    return Dynet2StatusReply(**values)  # type: ignore[arg-type]


@given(
    query=st.integers(0, 0xFFFF),
    first=st.integers(0, 0xFFFF),
    last=st.integers(0, 0xFFFF),
    words=st.integers(0, 20),
    data=st.binary(min_size=86, max_size=86),
)
def test_status_reply_round_trips(
    query: int, first: int, last: int, words: int, data: bytes
) -> None:
    message = reply(query=query, first=first, last=last, data_raw=data[: 2 + 4 * words])
    assert decode(message.to_frame()) == message


def test_volts_only_for_bus_voltage() -> None:
    assert reply().volts is None
    assert reply(query=StatusQuery.BUS_VOLTAGE, data_raw=b"\x00\x00").volts is None


@pytest.mark.parametrize(
    ("fields", "error", "match"),
    [
        ({"query": 0x10000}, ValueError, "query must be"),
        ({"first": -1}, ValueError, "first must be"),
        ({"target_box": 0x10000}, ValueError, "target_box must be"),
        ({"data_raw": b"\x00"}, ValueError, "data_raw must be 2, 6"),
        ({"data_raw": bytes(2 + 4 * 260)}, ValueError, "data_raw must be 2, 6"),
        ({"data_raw": "00"}, TypeError, "data_raw must be bytes"),
    ],
)
def test_status_reply_checks_fields(
    fields: dict[str, object], error: type[Exception], match: str
) -> None:
    with pytest.raises(error, match=match):
        reply(**fields)


@pytest.mark.parametrize(
    "text",
    [
        # Byte 9 isn't 00.
        "ac 04 83 b3 00 1d da 00 01 01 00 14 00 00 00 00 00 00",
        # Too short for the header.
        "ac 03 83 b3 00 1d da 00 01 00 00 14 00 00",
    ],
)
def test_not_a_status_reply(text: str) -> None:
    assert isinstance(decode(Dynet2Frame.from_hex(text)), UnknownDynet2Message)
