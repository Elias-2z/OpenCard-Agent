"""Protocol and admission tests; these fixtures are not SDK render evidence."""

import struct
import time

import pytest

from opencard.execution.sdk_capture import _frame


class Stream:
    def __init__(self, content):
        self.content = content
        self.sent = []

    def settimeout(self, seconds):
        pass

    def recv(self, count):
        result, self.content = self.content[:count], self.content[count:]
        return result

    def sendall(self, data):
        self.sent.append(data)


def test_sdk_frame_handles_ping_and_fragmented_image():
    stream = Stream(b"\x89\x01x\x02\x02ab\x80\x02cd")
    assert _frame(stream, time.monotonic() + 1) == b"abcd"
    assert stream.sent[0][:2] == b"\x8a\x81"


@pytest.mark.parametrize(
    "frame",
    [b"\x82\x80", b"\x81\x01x", b"\x88\x00", b"\x82\x7f" + struct.pack("!Q", 8 * 1024 * 1024 + 1)],
)
def test_invalid_or_oversized_sdk_frames_are_rejected(frame):
    with pytest.raises(ValueError):
        _frame(Stream(frame), time.monotonic() + 1)
