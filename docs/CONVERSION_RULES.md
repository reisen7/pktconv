# Conversion rules — what pktconv does and why

Every rule below was established by **controlled mutation testing** against a
real Packet Tracer 6.2.0.0052 (Student) installation: take a file that opens,
change exactly one thing, and observe whether the loader still accepts it
(window-title instrumentation, see RESEARCH_LOG.md). Nothing here is guessed.

Legend: ✅ accepted / ❌ rejected with "not compatible" / 💥 crash dialog.

## R1 — version stamp

Rule: rewrite `<VERSION>` to `6.2.0.0052`.

Evidence: acceptance matrix in FORMAT.md. `6.2.0.0052` is the exact build
string embedded in the shipping 6.2 Student binary and written by genuine
6.2 saves.

## R2 — link endpoints: `save-ref-id` → positional indices

Rule: rewrite `<FROM>`/`<TO>` values from `save-ref-id:NNN` to the device's
positional index **after removals**. Same for `<DCEDEV>` in serial links.

Evidence: 6.2-era files exclusively use bare indices (survey of all 110
sample saves shipped with PT 6.2); a converted file with save-ref-ids left
in place is ❌ even when everything else is fixed.

## R3 — strip `<FUNCTIONAL>` from links

Rule: remove the `<FUNCTIONAL>` element from every `<CABLE>`.

Evidence: adding only `<FUNCTIONAL>true</FUNCTIONAL>` to a genuine 6.2
file's serial link makes it ❌. Nothing else changed.

## R4 — strip `<IS_MANAGED_IN_RACK_VIEW>` from links

Rule: remove it (belt-and-braces — it is technically tolerated).

Evidence: adding it alone to a genuine file still ✅, but it never occurs
in genuine 6.2 links and semantically belongs to the 7.x+ rack view. Cost
of removal: zero. pktconv removes it so output is structurally identical to
genuine 6.2 saves.

## R5 — keep `<GEO_VIEW_COLOR>`, float `<LENGTH>`, all `MEM_ADDR` values

Rule: pass them through unchanged.

Evidence:
- `<GEO_VIEW_COLOR>` occurs in genuine 6.2 saves (9 of 350 surveyed links);
  adding it to a control file ✅.
- `<LENGTH>30.4262</LENGTH>` (float) ✅ in control.
- Replacing `FROM_PORT_MEM_ADDR` with a made-up value ✅ — the loader does
  not validate memory addresses (they are meaningless outside the original
  process anyway).

## R6 — hub port renaming

Rule: in link endpoints referencing a `Hub-PT` device, rename port
`FastEthernetN` → `Port N`.

Evidence: a copper link `PC0:FastEthernet0 <-> Hub0:FastEthernet0` is ❌;
the same link written as `Port 0` is ✅. Genuine 6.2 files name hub ports
`Port 0`…`Port 5` (`sniffer_test.pkt`).

## R7 — serial links need intact DCE info

Rule: keep `<DCEDEV>`/`<DCEPORT>` — converted like other references. If the
DCE endpoint cannot be resolved (device dropped), drop the whole link.

Evidence: removing `DCEDEV`/`DCEPORT` from a genuine 6.2 serial link makes
the file ❌. A converted serial link with `DCEDEV` rewritten to the new
index ✅ (empirically the first converted serial link opened before any
copper link did).

## R8 — cable/port type consistency is validated

Rule: do not invent or alter cable types; pass the original through.

Evidence: rewriting `<TYPE>eSerial</TYPE>` → `eCopper` on a genuine serial
link → ❌. Renaming port `Serial0/0/0` → `FastEthernet0` on it → ❌.
Duplicating an existing valid link verbatim → ✅ (no uniqueness checks).
Out-of-range device index (99) → ❌.

## R9 — drop devices whose model does not exist in 6.2

Rule: drop `Power Distribution Device` and the IoT/IoE family; links
touching them go with them. Other unknown models are kept by default with
a warning (`--drop-unknown` for strict mode).

Provenance note: only the `Power Distribution Device` rejection is proven
by direct mutation testing (it was present in the research corpus). The
IoT/IoE names in `DROP_MODELS`/`DROP_MODEL_PATTERNS` are compiled from
Cisco IoT courseware device naming; since *every* post-6.2 model triggers
the same rejection (the loader validates model identity), the pattern
rules exist to catch unknown spellings of sensors/detectors/monitors.

Evidence: single-device graft of a Power Distribution Device into a
known-good document → ❌. Every other device class in the test corpus
(PC, Laptop, Hub, 2811, 2950-24, 2960-24TT) grafts and opens fine,
**with all 8.x-only device-internal tags left in place** — the loader is
lenient about device internals and strict about links/model identity.

## R10 — drop RS-232 console links

Rule: any link whose endpoint port is `RS 232`/`RS-232` is dropped.

Evidence: the RS-232 host port does not exist on end devices in PT 6.2 —
the port hardware was introduced in PT 7.x. All five ways of writing such
a link (`eCopper`/`eConsole` outer types, either direction, `RS-232`
spelling) are ❌ in mutation testing. There is no representation of this
connection that 6.2 can load, so dropping is the only correct behavior.
Router-to-device **octal** console cables (`eOctal`, `Async0/0/x` ↔
`Console`) are unaffected and pass through.

## R11 — everything else passes through byte-identical

Rule: in-place conversion. Do not strip document-level sections.

Evidence: a fully converted document with **all** original 8.x sections
intact — including `PHYSICALWORKSPACE` with 7.x-style GUID paths — ✅ in
PT 6.2, while the same file with `PHYSICALWORKSPACE` surgically removed 💥
(crash, dangling references). Device-internal 8.x-only tags
(`SAVE_REF_ID`, `EXT_ATTRIBUTES`, `USB_PORT_COUNT`, `BLUETOOTH_*`,
`MEDIATYPE`, `IP_UNNUMBERED`…) are tolerated in place; stripping them is
unnecessary and riskier than leaving them.

## Summary table

| element | action |
|---|---|
| `<VERSION>` | rewrite to `6.2.0.0052` |
| link `<FROM>`/`<TO>` | save-ref-id → positional index (remapped) |
| link `<DCEDEV>` | same conversion; unresolvable → drop link |
| link `<FUNCTIONAL>` | strip |
| link `<IS_MANAGED_IN_RACK_VIEW>` | strip |
| link `<GEO_VIEW_COLOR>`, `<LENGTH>`, `*_MEM_ADDR` | keep as-is |
| hub endpoint ports | `FastEthernetN` → `Port N` |
| RS-232 console links | drop (physically impossible in 6.2) |
| IoT/PDD devices | drop with their links |
| unknown device models | keep + warn (strict mode: drop) |
| devices' internal XML | keep byte-identical |
| document-level sections | keep byte-identical |
