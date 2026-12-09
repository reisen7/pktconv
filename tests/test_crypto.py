# -*- coding: utf-8 -*-
"""Crypto pipeline tests — no Packet Tracer installation required."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
from fixture_xml import full_fixture  # noqa: E402

from pktconv.crypto import PktPipeline  # noqa: E402


def test_roundtrip_deterministic():
    pipe = PktPipeline()
    xml = full_fixture()
    a = pipe.compile(xml)
    b = pipe.compile(xml)
    assert a == b, "compile must be deterministic (fixed key+nonce)"
    assert pipe.decompile(a) == xml


def test_fast_and_slow_paths_agree():
    slow = PktPipeline(use_pycryptodome=False)
    fast = PktPipeline(use_pycryptodome=True)
    xml = full_fixture()
    enc_slow = slow.compile(xml)
    assert slow.decompile(enc_slow) == xml
    # if pycryptodome is available, paths must be byte-identical
    if fast.fast:
        enc_fast = fast.compile(xml)
        assert enc_fast == enc_slow
        assert fast.decompile(enc_fast) == xml


def test_reject_garbage():
    pipe = PktPipeline()
    from pktconv.crypto.pipeline import PktFormatError
    try:
        pipe.decompile(b"this is not a pkt file at all" * 10)
    except PktFormatError:
        pass
    else:
        raise AssertionError("garbage input must raise PktFormatError")


def test_larger_payload_roundtrip():
    pipe = PktPipeline()
    xml = full_fixture() * 40  # ~ tens of KB
    xml = xml.replace(b"<PACKETTRACER5>", b"", 1)  # keep it roughly valid-shaped
    assert pipe.decompile(pipe.compile(xml)) == xml
