# pktconv — Cisco Packet Tracer version converter

[中文说明](README.md)

Converts `.pkt` / `.pka` files saved by **Packet Tracer 7.x / 8.x / 9.x** so they open cleanly in **Packet Tracer 6.2**.

Pure Python, zero dependencies, sub-second per file. Every conversion rule is backed by controlled-mutation experiments against the real PT 6.2 loader — see [docs/CONVERSION_RULES.md](docs/CONVERSION_RULES.md).

## Why

Newer-version .pkt files are refused by PT 6.2 with *"is not compatible with this version of Packet Tracer"*. The 6.2 loader does not skip unknown content in key positions — it rejects the whole file:

| Content in newer files | PT 6.2 behavior |
|---|---|
| `<FUNCTIONAL>` field inside links | whole file rejected |
| `save-ref-id:NNN` device references | whole file rejected |
| IoT device models (e.g. Power Distribution Device) | whole file rejected |
| unconverted serial-link `DCEDEV` | whole file rejected |
| hub ports named `FastEthernetN` (6.2 wants `Port N`) | whole file rejected |
| PC RS-232 console cables | impossible — 6.2 PCs have no RS-232 port |

pktconv rewrites all of the above in place and passes everything else through byte-identical: device running-configs, IPs, VLANs, positions, notes, physical workspace.

## Install & usage

```bash
pip install .
pktconv convert input.pkt                       # writes input_pt62.pkt
pktconv convert input.pkt -o out.pkt
pktconv convert ./some_folder/ --output-dir ./out/   # batch
pktconv info input.pkt                          # inspect only
```

Also:

```bash
pktconv decompile input.pkt -o output.xml   # extract inner XML
pktconv compile output.xml -o out.pkt       # repack XML into .pkt
```

## Unavoidable losses (hard limits of PT 6.2 itself)

1. **RS-232 console cables** — end devices in 6.2 have no RS-232 port (added in PT 7.x). These links are dropped and reported. Workaround: manage devices over the network with telnet/ssh.
2. **IoT/IoE devices** — Power Distribution Devices, MCUs, sensors, smart-home devices etc. do not exist in 6.2 and are dropped (reported), along with any links touching them.

Everything else survives conversion. Converted files still open in newer PT versions (forward-compatible), but keep the original around before re-saving from 6.2.

## Options

```
--drop-unknown          strict mode: also drop device models not confirmed for 6.2
--keep-console-links    keep console links (experimental; non-functional in 6.2)
--target-version X      custom embedded version string (default 6.2.0.0052)
```

## Python API

```python
from pktconv import convert_file
out_path, report = convert_file("input.pkt")
print(report.render_text())
```

## How it works in one paragraph

The `.pkt` container format is **identical** from PT 5.3.3 through 9.x (Twofish-EAX + two positional XOR layers + Qt zlib). All version differences live in the inner XML. So conversion is: decrypt the container → rewrite the incompatible XML structures in place → re-encrypt. No emulation needed; the XML just has to satisfy the 6.2 loader's acceptance rules, which this project established experimentally. Full details in [docs/FORMAT.md](docs/FORMAT.md) and [docs/RESEARCH_LOG.md](docs/RESEARCH_LOG.md).

## License & credits

MIT. The crypto pipeline is vendored from the pktforge project (MIT, I Nyoman Widiyasa Jayananda); the Twofish implementation is by Bjorn Edstrom, derived from Dr Brian Gladman's reference implementation. See [NOTICE](NOTICE).

Cisco Packet Tracer is a trademark of Cisco Systems, Inc. This project is not affiliated with or endorsed by Cisco.
