# -*- coding: utf-8 -*-
"""Synthetic PT 8.0-style document used by the test-suite.

Structure mirrors what real 8.x files look like (save-ref-id references,
FUNCTIONAL/IS_MANAGED_IN_RACK_VIEW link fields, IoT device, RS-232 console
link, hub fastethernet port naming) but contains no Cisco-authored content.
"""

DEVICE_PC0 = b"""<DEVICE>
    <ENGINE>
     <TYPE customModel="" model="PC-PT">Pc</TYPE>
     <NAME translate="true">PC0</NAME>
     <SAVE_REF_ID>save-ref-id:1001</SAVE_REF_ID>
     <RUNNINGCONFIG>
      <LINE>hostname PC0</LINE>
     </RUNNINGCONFIG>
    </ENGINE>
   </DEVICE>"""

DEVICE_PC1 = DEVICE_PC0.replace(b"PC0", b"PC1").replace(b"1001", b"1002")

DEVICE_HUB = b"""<DEVICE>
    <ENGINE>
     <TYPE customModel="" model="Hub-PT">Hub</TYPE>
     <NAME translate="true">Hub0</NAME>
     <SAVE_REF_ID>save-ref-id:1003</SAVE_REF_ID>
    </ENGINE>
   </DEVICE>"""

DEVICE_R1 = b"""<DEVICE>
    <ENGINE>
     <TYPE customModel="" model="2811">Router</TYPE>
     <NAME translate="true">R1</NAME>
     <SAVE_REF_ID>save-ref-id:1004</SAVE_REF_ID>
    </ENGINE>
   </DEVICE>"""

DEVICE_R2 = DEVICE_R1.replace(b"R1", b"R2").replace(b"1004", b"1005")

DEVICE_PDD = b"""<DEVICE>
    <ENGINE>
     <TYPE customModel="" model="Power Distribution Device">PowerDistributionDevice</TYPE>
     <NAME translate="true">Power Distribution Device0</NAME>
     <SAVE_REF_ID>save-ref-id:1006</SAVE_REF_ID>
    </ENGINE>
   </DEVICE>"""


def link_copper(frm, to, frm_port, to_port, extra=b"", frm_ref=True, to_ref=True):
    f = (b"save-ref-id:" + frm) if frm_ref else frm
    t = (b"save-ref-id:" + to) if to_ref else to
    return (b"<LINK>\n    <TYPE>eCopper</TYPE>\n    <CABLE>\n     <LENGTH>20.5</LENGTH>\n"
            b"     <FUNCTIONAL>true</FUNCTIONAL>\n"
            b"     <FROM>" + f + b"</FROM>\n     <PORT>" + frm_port + b"</PORT>\n"
            b"     <TO>" + t + b"</TO>\n     <PORT>" + to_port + b"</PORT>\n"
            b"     <FROM_DEVICE_MEM_ADDR>1</FROM_DEVICE_MEM_ADDR>\n"
            b"     <TO_DEVICE_MEM_ADDR>2</TO_DEVICE_MEM_ADDR>\n"
            b"     <FROM_PORT_MEM_ADDR>3</FROM_PORT_MEM_ADDR>\n"
            b"     <TO_PORT_MEM_ADDR>4</TO_PORT_MEM_ADDR>\n"
            b"     <GEO_VIEW_COLOR>#6ba72e</GEO_VIEW_COLOR>\n"
            b"     <IS_MANAGED_IN_RACK_VIEW>false</IS_MANAGED_IN_RACK_VIEW>\n"
            + extra +
            b"     <TYPE>eStraightThrough</TYPE>\n    </CABLE>\n   </LINK>")


def link_serial(frm, to, dce, frm_port=b"Serial0/0/0", to_port=b"Serial0/0/0"):
    return link_copper(frm, to, frm_port, to_port,
                       extra=b"     <DCEDEV>save-ref-id:" + dce + b"</DCEDEV>\n"
                            b"     <DCEPORT>" + frm_port + b"</DCEPORT>\n").replace(
        b"<TYPE>eCopper</TYPE>", b"<TYPE>eSerial</TYPE>", 1)


def make_document(version=b"8.0.0.0212", devices=None, links=b""):
    devices = devices if devices is not None else (
        DEVICE_PC0 + b"\n   " + DEVICE_PC1 + b"\n   " + DEVICE_HUB + b"\n   "
        + DEVICE_R1 + b"\n   " + DEVICE_R2 + b"\n   " + DEVICE_PDD)
    return (b"<PACKETTRACER5>\n <VERSION>" + version + b"</VERSION>\n"
            b" <PIXMAPBANK>\n  <IMAGE>\n   <IMAGE_PATH></IMAGE_PATH>\n"
            b"   <IMAGE_CONTENT></IMAGE_CONTENT>\n  </IMAGE>\n </PIXMAPBANK>\n"
            b" <MOVIEBANK/>\n <NETWORK>\n  <DEVICES>\n   "
            + devices +
            b"\n  </DEVICES>\n  <LINKS>\n   "
            + links +
            b"\n  </LINKS>\n </NETWORK>\n"
            b" <PHYSICALWORKSPACE>\n  <INTERNETWORK>\n   <NAME>intercity0</NAME>\n"
            b"  </INTERNETWORK>\n </PHYSICALWORKSPACE>\n</PACKETTRACER5>\n")


def full_fixture() -> bytes:
    """The canonical test document: 6 devices (incl. 1 PDD), 4 links
    (hub copper x2, serial x1, console x1)."""
    links = (
        link_copper(b"1001", b"1003", b"FastEthernet0", b"FastEthernet0") + b"\n   "
        + link_copper(b"1002", b"1003", b"FastEthernet0", b"FastEthernet1") + b"\n   "
        + link_serial(b"1004", b"1005", b"1004") + b"\n   "
        + link_copper(b"1001", b"1004", b"RS 232", b"Console")
    )
    return make_document(links=links)
