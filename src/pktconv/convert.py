"""Core transformation engine: Packet Tracer 7.x/8.x/9.x XML -> 6.2-compatible XML.

Every rule in this module was established empirically against Packet Tracer
6.2.0.0052 (Student) by controlled mutation testing — see
docs/CONVERSION_RULES.md for the full evidence table.

Design: conversion is performed *in place* on the original XML document.
Everything the converter does not understand (physical workspace, custom
images, notes, activity data, device internals) is passed through byte-
identical. PT 6.2's loader is permissive about unknown content inside
devices but strict about link structure and device models — that asymmetry
is what makes in-place conversion viable.
"""
import re
from dataclasses import dataclass, field
from typing import Optional

# ---------------------------------------------------------------------------
# version handling
# ---------------------------------------------------------------------------

# Exact version string embedded in PT 6.2.0 Student.exe and written by genuine
# 6.2 saves. Other accepted-but-unusual values (6.2.0.0051/0053, 6.1.x, 7.0.0.x)
# exist; the exact match is the safest and round-trips fine in newer PT.
TARGET_VERSION = "6.2.0.0052"

_VERSION_RE = re.compile(rb"<VERSION>([^<]*)</VERSION>")


def read_version(xml: bytes) -> Optional[str]:
    m = _VERSION_RE.search(xml)
    return m.group(1).decode("ascii", "replace") if m else None


# ---------------------------------------------------------------------------
# device classification
# ---------------------------------------------------------------------------

# Models that trigger PT 6.2's "not compatible" rejection — all introduced
# after 6.2. Exact-match set covers the confirmed spellings (the Power
# Distribution Device entry is proven by mutation testing; MCU/SBC/Home
# Gateway and the Thing naming are documented in Cisco's own IoT courseware).
# PT's IoT "Things" are additionally caught by the pattern rules below.
DROP_MODELS = {
    "Power Distribution Device",
    "MCU", "SBC", "MCU-PT", "SBC-PT", "MCUComponent-PT", "Thing-PT",
    "Home Gateway", "HomeGateway",
    # home things
    "Light", "Lamp", "Door", "Window", "Fan", "Siren", "Webcam",
    "Coffee Maker", "Alarm Clock", "Awnings", "Furnace", "Garage Door",
    "Lawn Sprinkler", "Thermostat", "Wearable Device",
    # city / industrial / environment
    "Street Light", "Solar Panel", "Power Meter", "Battery Monitor",
    "Smart Car", "Old Car", "Sports Car", "Race Car", "Iron",
    "Fire Sensor", "Humidifier", "Water Level Monitor",
    "Water Quality Monitor", "Trip Sensor",
}

# Substring patterns that mark a model as a post-6.2 IoT device even when
# the exact spelling is unknown (PT uses plain-English names for Things).
DROP_MODEL_PATTERNS = (
    " Sensor", " Detector", " Monitor",
    "Potentiometer", "Push Button", "RFID", "Servo",
    "Photo Resistor", "PhotoResistor",
)


def is_incompatible_model(model: str) -> bool:
    if model in DROP_MODELS:
        return True
    return any(pat in model for pat in DROP_MODEL_PATTERNS)

# Models confirmed present in files genuinely authored by PT 6.2
# (harvested from the 110 sample saves shipped with PT 6.2). Used only by
# the strict-mode warning/opt-in drop; unknown models are KEPT by default.
KNOWN_62_MODELS = {
    # routers
    "1841", "1941", "2620XM", "2621XM", "2811", "2901", "2911",
    "Router-PT", "819HGW",
    # switches
    "2950-24", "2950T-24", "2960-24TT", "3560-24PS", "Switch-PT", "Bridge-PT",
    # security / misc appliances
    "5505", "7960", "Sniffer",
    # end devices
    "PC-PT", "Laptop-PT", "Server-PT", "Printer-PT", "TabletPC-PT",
    "PDA-PT", "Pda-PT", "SMARTPHONE-PT", "TV-PT", "Home-VoIP-PT",
    "Analog-Phone-PT", "IPPhone-PT", "WiredEndDevice-PT", "WirelessEndDevice-PT",
    # wireless
    "AccessPoint-PT", "AccessPoint-PT-A", "AccessPoint-PT-N",
    "Linksys-WRT300N",
    # WAN emulation
    "Cloud-PT", "DSL-Modem-PT", "Cable-Modem-PT", "DSL-PT", "NAT-PT",
    # other infrastructure
    "Hub-PT", "Repeater-PT", "Cell-Tower", "Central-Office-Server",
    "CoAxialSplitter-PT", "802",
}

_DEVICE_RE = re.compile(rb"<DEVICE>.*?</DEVICE>", re.S)
_NAME_RE = re.compile(rb"<NAME[^>]*>([^<]*)</NAME>")
_MODEL_RE = re.compile(rb"<TYPE[^>]*model=\"([^\"]*)\"")
_SAVEREF_RE = re.compile(rb"<SAVE_REF_ID>save-ref-id:(\d+)</SAVE_REF_ID>")

_LINKS_BLOCK_RE = re.compile(rb"<LINKS>.*?</LINKS>", re.S)
_DEVICES_BLOCK_RE = re.compile(rb"<DEVICES>.*?</DEVICES>", re.S)
_LINK_RE = re.compile(rb"<LINK>.*?</LINK>", re.S)

# Host-side RS-232 console ports do not exist on end devices in PT 6.2
# (introduced in PT 7.x), so console links cannot survive conversion.
_RS232_PORT_RE = re.compile(rb"<PORT>RS[ -]?232</PORT>")
_OUTER_TYPE_RE = re.compile(rb"<LINK>\s*<TYPE>([^<]*)</TYPE>", re.S)
_CABLE_INNER_RE = re.compile(rb"(<CABLE>.*?)<TYPE>([^<]*)</TYPE>", re.S)

# cable outer types that exist in PT 6.2 (from genuine 6.2 saves)
KNOWN_62_CABLE_TYPES = {
    b"eCopper", b"eSerial", b"eOctal", b"eCoaxial",
    b"eCrossOver", b"eStraightThrough",
    b"eFiber",        # fiber exists in 6.2 on some devices; keep pass-through
    b"ePhone", b"eConsole",  # rare; pass through, loader tolerates
    b"eUSB", b"eWireless", b"eAutomatic",
}

# link-level tags PT 6.2 rejects outright (each proven by controlled mutation)
STRIP_LINK_TAGS = (b"FUNCTIONAL", b"IS_MANAGED_IN_RACK_VIEW")


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------

@dataclass
class DroppedItem:
    name: str
    kind: str           # 'device' or 'link'
    reason: str
    detail: str = ""

    def __str__(self):
        base = f"{self.kind} {self.name!r}: {self.reason}"
        return base + (f" ({self.detail})" if self.detail else "")


@dataclass
class ConvertReport:
    source_version: str = "unknown"
    target_version: str = TARGET_VERSION
    devices_kept: list = field(default_factory=list)    # [(name, model)]
    links_kept: int = 0
    links_renamed_ports: int = 0
    dropped: list = field(default_factory=list)         # [DroppedItem]
    warnings: list = field(default_factory=list)
    unchanged: bool = False

    @property
    def ok(self) -> bool:
        return bool(self.devices_kept) or self.unchanged

    def render_text(self) -> str:
        lines = []
        lines.append(f"version: {self.source_version} -> {self.target_version}")
        if self.unchanged:
            lines.append("file already compatible; rewritten without structural changes")
        lines.append(f"devices kept: {len(self.devices_kept)}, links kept: {self.links_kept}")
        if self.links_renamed_ports:
            lines.append(f"hub port names rewritten: {self.links_renamed_ports}")
        if self.dropped:
            lines.append(f"dropped ({len(self.dropped)}):")
            for d in self.dropped:
                lines.append(f"  - {d}")
        for w in self.warnings:
            lines.append(f"warning: {w}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# engine
# ---------------------------------------------------------------------------

def _parse_devices(devices_xml: bytes):
    """-> list of dicts per device in document order."""
    out = []
    for m in re.finditer(rb"(<DEVICE>.*?</DEVICE>)", devices_xml, re.S):
        blk = m.group(1)
        nm = _NAME_RE.search(blk)
        tm = _MODEL_RE.search(blk)
        sm = _SAVEREF_RE.search(blk)
        out.append({
            "name": nm.group(1).decode("utf-8", "replace") if nm else "?",
            "model": tm.group(1).decode("utf-8", "replace") if tm else "",
            "save_ref": sm.group(1).decode() if sm else None,
            "block": blk,
        })
    return out


def _endpoint_label(name_by_pos, idx, port: bytes) -> str:
    dev = name_by_pos.get(idx, f"#{idx}")
    return f"{dev}:{port.decode('utf-8', 'replace')}"


def convert_xml(xml: bytes,
                target_version: str = TARGET_VERSION,
                drop_unknown_models: bool = False,
                keep_console_links: bool = False) -> tuple:
    """Transform a decompiled .pkt XML document for PT 6.2 compatibility.

    Parameters
    ----------
    xml: decompiled document bytes (utf-8).
    target_version: version string to embed.
    drop_unknown_models: strict mode — drop every device whose model is not
        confirmed to exist in PT 6.2. Default False (only models known to be
        incompatible are dropped).
    keep_console_links: do not drop RS-232 console links (they cannot work in
        6.2; option exists for experimentation).

    Returns (converted_xml_bytes, ConvertReport).
    """
    report = ConvertReport()
    report.source_version = read_version(xml) or "unknown"
    report.target_version = target_version

    dm = _DEVICES_BLOCK_RE.search(xml)
    if not dm:
        raise ValueError("no <DEVICES> section found — not a Packet Tracer document")

    devices = _parse_devices(dm.group(0))

    # ---- classify devices -------------------------------------------------
    kept, pos_of_orig = [], {}
    for i, dev in enumerate(devices):
        model = dev["model"]
        if is_incompatible_model(model):
            report.dropped.append(DroppedItem(
                dev["name"], "device",
                "model does not exist in Packet Tracer 6.2", model))
            continue
        if drop_unknown_models and model not in KNOWN_62_MODELS:
            report.dropped.append(DroppedItem(
                dev["name"], "device",
                "model not confirmed for 6.2 (strict mode)", model))
            continue
        if model not in KNOWN_62_MODELS:
            report.warnings.append(
                f"device {dev['name']!r} has unverified model {model!r}; kept — "
                f"if PT 6.2 rejects the file, re-run with --drop-unknown")
        pos_of_orig[i] = len(kept)
        kept.append(dev)
        report.devices_kept.append((dev["name"], model))

    # mappings: save-ref-id -> new index, old positional index -> new index
    ref2idx = {}
    for new_i, dev in enumerate(kept):
        if dev["save_ref"]:
            ref2idx[dev["save_ref"]] = new_i

    model_by_idx = {i: d["model"] for i, d in enumerate(kept)}
    name_by_idx = {i: d["name"] for i, d in enumerate(kept)}

    # ---- rebuild DEVICES section ------------------------------------------
    # preserve original inner formatting: join the kept device blocks with
    # the same leading indentation the document used.
    inner = dm.group(0)
    m_open = re.match(rb"<DEVICES>\s*", inner)
    pad = b"\n   "  # canonical PT indentation; cosmetic only
    new_devices = b"<DEVICES>" + pad + b"".join(d["block"] for d in kept) + b"\n  </DEVICES>"
    xml = xml[:dm.start()] + new_devices + xml[dm.end():]

    # ---- transform LINKS section -------------------------------------------
    lm = _LINKS_BLOCK_RE.search(xml)
    links_xml = lm.group(0) if lm else b"<LINKS></LINKS>"
    kept_links = []

    for m in re.finditer(rb"(<LINK>.*?</LINK>)", links_xml, re.S):
        blk = m.group(1)

        # link identity for reporting
        endp = re.findall(rb"<(?:FROM|TO)>([^<]*)</(?:FROM|TO)>", blk)
        ports0 = re.findall(rb"<PORT>([^<]*)</PORT>", blk)
        label = "/".join(p.decode("utf-8", "replace") for p in ports0[:2]) or "?"

        # 1. console links cannot exist in 6.2 (no host RS-232 port)
        if not keep_console_links and _RS232_PORT_RE.search(blk):
            report.dropped.append(DroppedItem(
                label, "link",
                "RS-232 console links impossible in 6.2 — host devices have no RS-232 port"))
            continue

        # 2. cable type sanity (drop only truly-unknown outer types)
        ot = _OUTER_TYPE_RE.search(blk)
        if ot and ot.group(1) not in KNOWN_62_CABLE_TYPES:
            report.warnings.append(
                f"link ({label}) has unusual cable type {ot.group(1).decode()!r}; kept as-is")

        # 3. resolve FROM/TO endpoints to new positional indices
        resolved = []
        ok = True
        for w in (b"FROM", b"TO"):
            mm = re.search(rb"<" + w + rb">([^<]*)</" + w + rb">", blk)
            if not mm:
                ok = False
                break
            val = mm.group(1)
            rm = re.match(rb"save-ref-id:(\d+)$", val)
            if rm:
                idx = ref2idx.get(rm.group(1).decode())
                if idx is None:
                    ok = False
                    break
            else:
                try:
                    orig = int(val)
                except ValueError:
                    ok = False
                    break
                idx = pos_of_orig.get(orig)
                if idx is None:
                    ok = False
                    break
            resolved.append((w, idx, mm.group(0)))
        if not ok or len(resolved) != 2:
            report.dropped.append(DroppedItem(
                label, "link",
                "endpoint device was dropped or reference unresolvable"))
            continue

        # rewrite FROM/TO in place
        for w, idx, orig_span in resolved:
            blk = blk.replace(orig_span, b"<" + w + b">" + str(idx).encode() + b"</" + w + b">", 1)

        # 4. convert DCEDEV (serial clocking side) the same way
        dm2 = re.search(rb"<DCEDEV>([^<]*)</DCEDEV>", blk)
        if dm2:
            val = dm2.group(1)
            rm = re.match(rb"save-ref-id:(\d+)$", val)
            idx = None
            if rm:
                idx = ref2idx.get(rm.group(1).decode())
            else:
                try:
                    idx = pos_of_orig.get(int(val))
                except ValueError:
                    idx = None
            if idx is not None:
                blk = blk.replace(dm2.group(0), b"<DCEDEV>" + str(idx).encode() + b"</DCEDEV>", 1)
            else:
                # DCE side unknown/dropped: strip DCE info entirely —
                # an eSerial link without DCEDEV is rejected by 6.2,
                # so the link cannot survive.
                report.dropped.append(DroppedItem(
                    label, "link",
                    "serial DCE clocking endpoint unresolvable after device removal"))
                continue

        # 5. hub port naming: 7.x+ writes FastEthernetN, 6.2 requires 'Port N'
        def fix_hub(mm):
            nonlocal blk_renamed
            w, x, port = mm.group(1), int(mm.group(2)), mm.group(3)
            if model_by_idx.get(x) == "Hub-PT" and port.startswith(b"FastEthernet"):
                port = b"Port " + port[len(b"FastEthernet"):]
                blk_renamed += 1
            return b"<" + w + b">" + str(x).encode() + b"</" + w + b">\n     <PORT>" + port + b"</PORT>"

        blk_renamed = 0
        blk = re.sub(rb"<(FROM|TO)>(\d+)</\1>\s*<PORT>([^<]*)</PORT>", fix_hub, blk)
        report.links_renamed_ports += blk_renamed

        # 6. strip rejected link-level fields
        for tag in STRIP_LINK_TAGS:
            blk = re.sub(rb"\n?\s*<" + tag + rb">[^<]*</" + tag + rb">", b"", blk)

        kept_links.append(blk)

    if lm:
        new_links = b"<LINKS>" + pad + b"".join(kept_links) + b"\n  </LINKS>"
        xml = xml[:lm.start()] + new_links + xml[lm.end():]

    report.links_kept = len(kept_links)

    # ---- version stamp ------------------------------------------------------
    if _VERSION_RE.search(xml):
        xml = _VERSION_RE.sub(b"<VERSION>" + target_version.encode() + b"</VERSION>", xml, count=1)
    else:
        # extremely unusual; insert right after root tag
        xml = re.sub(rb"(<PACKETTRACER5[^>]*>)",
                     rb"\1\n <VERSION>" + target_version.encode() + b"</VERSION>",
                     xml, count=1)

    return xml, report
