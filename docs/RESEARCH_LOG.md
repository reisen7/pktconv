# Research log — how the conversion rules were found

A condensed account of the investigation that produced pktconv, kept in the
repo because the *method* is reusable when the next PT version breaks
something. The whole process took one working session (~60 automated
open-test runs against a real PT 6.2 installation).

## 0. Starting point

Input: a 81 KB `.pkt` written by PT 8.0.0.0212, 39 devices, 30 links.
Goal: open it in PT 6.2 (which the user had installed).

## 1. Container analysis — the easy part

Decoding tools already existed (pktforge). Key discoveries:

- PT 5.3.3 → 9.x all share one container format (see FORMAT.md). The
  pipeline round-trips **byte-exact**: `compile(decompile(x)) == x`.
- Therefore version incompatibility lives entirely in the XML payload.
- PT 6.2 *does* parse the modern container fine — a genuine 6.2 save
  recompiled with the same pipeline opens normally.

## 2. The test harness that made everything possible

`tools/pt_open_check.py` — spawn `PacketTracer6.exe file.pkt`, enumerate the
process's windows for ~15 s, classify:

| observation | verdict |
|---|---|
| main window `Cisco Packet Tracer Student - <path>` | OPENED |
| dialog `Invalid File -- Packet Tracer` | REJECTED |
| `#32770` dialog "has stopped working unexpectedly" | CRASHED |
| process exit before any window | EXITED |

Every rule in CONVERSION_RULES.md was established by A/B mutation runs
through this harness. One lesson learned the hard way: **short timeouts and
aggressive process reaping produce false EXITED verdicts** — early bisection
"results" (individual devices "crashing") turned out to be measurement noise
and vanished once the probe waited longer and re-tested. Any future work in
this area should treat single-run EXITED as UNKNOWN.

## 3. Rejected hypotheses (kept for the record)

1. *"It's just the version string."* Rewriting only `<VERSION>` → ❌.
2. *"Some 8.x-only device-internal tag poisons the file."* Single-device
   grafts containing **all** their 8.x-only tags (`SAVE_REF_ID`,
   `BLUETOOTH_*`, `MEDIATYPE`, `USB_PORT_COUNT`…) → ✅. Device internals
   are leniently parsed.
3. *"Strip everything 8.x-ish down to a minimal network."* Even heavily
   stripped files 💥/❌ — because the links were still broken. Stripping is
   not just unnecessary, it destroys required structure (removing
   `PHYSICALWORKSPACE` crashes the loader on dangling references).
4. *"The document skeleton must come from a genuine 6.2 file (grafting)."*
   Grafting devices into a 6.2 sample skeleton worked, but in-place
   conversion proved equally loadable while preserving far more content.

## 4. The bisection chain that cracked it

1. All 37 non-IoT devices grafted, **no links** → ✅. So links are the poison.
2. Single serial link (R7A↔R7B) converted → ✅!
3. Single copper link (PC0→HUB0) → ❌.
4. Controlled mutations on a genuine 6.2 sample:
   - add `<FUNCTIONAL>` to its own link → ❌ (**rule R3**)
   - add `<IS_MANAGED_IN_RACK_VIEW>` → ✅, float length → ✅, fake mem-addr → ✅
   - port rename `Serial0/0/0`→`FastEthernet0` → ❌ (**port names validated**)
   - cable type `eSerial`→`eCopper` → ❌ (**type consistency validated**)
   - remove `DCEDEV`/`DCEPORT` from serial link → ❌ (**DCE required**)
   - out-of-range index 99 → ❌
5. Copper-link bisection: `PC0↔PC1` ✅, `PC0↔HUB0` ❌ → hub-specific. Hub
   ports in genuine 6.2 files are `Port N`, not `FastEthernetN` → rename → ✅.
6. Console links: all five spellings ❌, and inspection of genuine 6.2 PCs
   shows **no RS-232 port exists at all** in 6.2 → unrepresentable, must drop.
7. Full assembly → ✅ OPENED in PT 6.2, 37/39 devices, 28/30 links,
   configurations intact (verified visually: correct topology rendered,
   link lights present, running-configs with enable passwords preserved).

## 5. The two traps future maintainers should know

- **The loader's strictness is asymmetric**: lenient inside devices, strict
  in link structure. Don't waste time scrubbing device internals; do get the
  links exactly right.
- **Rejection is all-or-nothing**: one bad link rejects the entire file,
  which makes naive bisection misleading — a test that includes a bad link
  fails no matter what else is correct. Always isolate single links first.

## 6. Static-analysis side notes

Some time was spent disassembling `PacketTracer6.exe` before the empirical
approach took over. Useful leftovers in case deeper work is needed:

- `<VERSION>` string search in loader at VA `0x41d287`
- `"6.1"` comparison path selector at `0x42e130` (returns `>= 0` boolean)
- reject path: indirect call through `[0x26a70f8]` returning 0 →
  "not compatible" dialog
- legacy XOR deobfuscation loop at `0x41ce0a–0x41ce45`

The empirical harness made full analysis unnecessary; the loader enforces
structural validity, not just version equality.
