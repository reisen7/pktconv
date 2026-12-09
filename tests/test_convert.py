# -*- coding: utf-8 -*-
"""Conversion engine tests against the synthetic 8.0-style fixture."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from fixture_xml import full_fixture, make_document  # noqa: E402

from pktconv.convert import convert_xml, TARGET_VERSION  # noqa: E402


def converted():
    return convert_xml(full_fixture())


def test_version_rewritten():
    xml, report = converted()
    assert b"<VERSION>" + TARGET_VERSION.encode() + b"</VERSION>" in xml
    assert report.source_version == "8.0.0.0212"


def test_pdd_dropped():
    xml, report = converted()
    assert b"Power Distribution Device" not in xml
    kinds = [(d.kind, d.name) for d in report.dropped]
    assert ("device", "Power Distribution Device0") in kinds


def test_console_link_dropped():
    xml, report = converted()
    assert b"RS 232" not in xml
    assert any(d.kind == "link" and "console" in d.reason.lower() or "RS-232" in d.reason
               for d in report.dropped)


def test_functional_stripped():
    xml, _ = converted()
    assert b"<FUNCTIONAL>" not in xml
    assert b"<IS_MANAGED_IN_RACK_VIEW>" not in xml


def test_geo_view_color_kept():
    xml, _ = converted()
    assert b"<GEO_VIEW_COLOR>" in xml  # proven harmless in 6.2


def test_saverefid_converted_to_indices():
    xml, _ = converted()
    lm = re.search(rb"<LINKS>(.*?)</LINKS>", xml, re.S)
    assert b"save-ref-id" not in lm.group(1), "no save-ref-id may survive inside LINKS"


def test_indices_account_for_dropped_devices():
    """PC0(0) PC1(1) Hub0(2) R1(3) R2(4) PDD(5-dropped): after removal the
    link endpoints must be the NEW positional indices."""
    xml, _ = converted()
    lm = re.search(rb"<LINKS>(.*?)</LINKS>", xml, re.S)
    idxs = [int(x) for x in re.findall(rb"<(?:FROM|TO)>(\d+)</(?:FROM|TO)>", lm.group(1))]
    assert max(idxs) <= 4, "indices must be remapped after device removal"
    # PC0->Hub0 link: from 0 to 2
    m = re.search(rb"<FROM>(\d+)</FROM>\s*<PORT>FastEthernet0</PORT>\s*<TO>(\d+)</TO>\s*<PORT>Port 0</PORT>", lm.group(1))
    assert m and m.group(1) == b"0" and m.group(2) == b"2"


def test_hub_ports_renamed():
    xml, report = converted()
    lm = re.search(rb"<LINKS>(.*?)</LINKS>", xml, re.S)
    assert b"<PORT>Port 0</PORT>" in lm.group(1)
    assert b"<PORT>Port 1</PORT>" in lm.group(1)
    assert report.links_renamed_ports == 2


def test_dcedev_converted():
    xml, _ = converted()
    lm = re.search(rb"<LINKS>(.*?)</LINKS>", xml, re.S)
    m = re.search(rb"<DCEDEV>(\d+)</DCEDEV>", lm.group(1))
    assert m, "DCE info must survive conversion"
    assert int(m.group(1)) == 3  # R1 is new index 3


def test_links_kept_count():
    _, report = converted()
    # 4 source links, console one dropped -> 3 kept
    assert report.links_kept == 3


def test_untouched_sections_passthrough():
    xml, _ = converted()
    assert b"<PHYSICALWORKSPACE>" in xml
    assert b"<PIXMAPBANK>" in xml
    assert b"hostname PC0" in xml  # running config preserved


def test_idempotent_on_second_pass():
    xml1, _ = converted()
    xml2, report2 = convert_xml(xml1)
    # second pass: same devices/links, nothing new dropped
    assert report2.links_kept == 3
    assert not any(d.kind == "device" for d in report2.dropped)
    assert b"<VERSION>" + TARGET_VERSION.encode() + b"</VERSION>" in xml2


def test_numeric_index_input_supported():
    """7.x-era files already use numeric indices; they must still convert."""
    xml8 = full_fixture()
    # rewrite all save-ref-id endpoints to the positional indices manually
    body = xml8.replace(b"<FROM>save-ref-id:1001</FROM>", b"<FROM>0</FROM>")
    body = body.replace(b"<TO>save-ref-id:1003</TO>", b"<TO>2</TO>")
    body = body.replace(b"<FROM>save-ref-id:1002</FROM>", b"<FROM>1</FROM>")
    body = body.replace(b"<FROM>save-ref-id:1004</FROM>", b"<FROM>3</FROM>")
    body = body.replace(b"<TO>save-ref-id:1005</TO>", b"<TO>4</TO>")
    body = body.replace(b"<TO>save-ref-id:1004</TO>", b"<TO>3</TO>")
    body = body.replace(b"<DCEDEV>save-ref-id:1004</DCEDEV>", b"<DCEDEV>3</DCEDEV>")
    out, report = convert_xml(body)
    assert report.links_kept == 3, report.render_text()
    lm = re.search(rb"<LINKS>(.*?)</LINKS>", out, re.S)
    assert b"<DCEDEV>3</DCEDEV>" in lm.group(1)


def test_drop_unknown_strict_mode():
    _, report = convert_xml(full_fixture(), drop_unknown_models=True)
    # 2811/PC-PT/Hub-PT are all whitelisted so nothing extra drops here
    assert len([d for d in report.dropped if d.kind == "device"]) == 1
    # but an exotic model must drop in strict mode:
    exotic = full_fixture().replace(b'model="PC-PT"', b'model="SG350X-24"', 1)
    _, report2 = convert_xml(exotic, drop_unknown_models=True)
    names = [d.name for d in report2.dropped if d.kind == "device"]
    assert "PC0" in names
