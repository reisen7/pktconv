# The .pkt / .pka container format

Reverse-engineered documentation of the Cisco Packet Tracer save-file
container. Covers the modern format used by **PT 5.3.3 through at least 9.x**
(verified against 6.2 and 8.0 binaries and files) and the legacy wrapper used
by older versions.

## TL;DR

```
plaintext XML (utf-8)
  ├─ Qt qCompress:      struct.pack(">I", len) + zlib.compress(xml)
  ├─ stage2 XOR:        byte[i] ^= (len - i) & 0xFF          (self-inverse)
  ├─ Twofish-128 EAX:   key = 0x89*16, nonce = 0x10*16, AAD = b"",
  │                     16-byte authentication tag appended after ciphertext
  └─ stage1 mirror-XOR: out[L-1-i] = in[i] ^ ((L - i*L) & 0xFF)
```

The key and nonce are **hard-coded constants, identical in every version** —
there is no per-file or per-version key material. That is why one tool can
read files written by any modern PT release.

## Layer details

### Layer 0 — plaintext

UTF-8 XML whose root element is `<PACKETTRACER5>` (yes, even in PT 9.x).
The first child is `<VERSION>x.y.z.bbbb</VERSION>`.

### Layer 1 — Qt qCompress framing

Qt's `qCompress()` format: a 4-byte **big-endian** uint32 holding the
uncompressed length, followed by a standard zlib stream.

```
compressed = struct.pack(">I", len(xml)) + zlib.compress(xml)
```

### Layer 2 — position-dependent XOR (stage2)

```
out[i] = in[i] ^ ((len(in) - i) & 0xFF)
```

Self-inverse; same function encrypts and decrypts.

### Layer 3 — Twofish-128 in EAX mode

| parameter | value |
|---|---|
| cipher | Twofish, 128-bit key |
| mode | EAX (CTR encryption + OMAC/CMAC authentication) |
| key | `0x89` repeated 16 times |
| nonce/IV | `0x10` repeated 16 times |
| AAD | empty |
| tag | 16 bytes, appended **after** the ciphertext (before stage1) |

EAX details as implemented (Crypto++-compatible):

```
n_tag = CMAC(0x00-prefixed nonce)      # OMAC with prefix block 00..00
h_tag = CMAC(0x01-prefixed aad)        # empty aad for .pkt
CTR keystream starts at n_tag, counter increments big-endian
c_tag = CMAC(0x02-prefixed ciphertext)
tag   = n_tag ^ h_tag ^ c_tag
```

### Layer 4 — mirrored position XOR (stage1)

Encryption direction:

```
out[L-1-i] = in[i] ^ ((L - i*L) & 0xFF)     where L = len(in)
```

Decryption direction:

```
out[i] = in[L-1-i] ^ ((L - i*L) & 0xFF)
```

Note the `i*L` term: the XOR schedule depends on the total length, not just
the position — this is what makes naive byte-flipping analysis of the format
confusing.

## Legacy format (PT ≤ 5.3.0)

Single XOR pass `byte ^ (size--)`, then zlib with any of the standard
wbits variants (15 / -15 / 31). pktconv can *decompile* these files
(`try_legacy_decompile`) but always re-encodes in the modern container —
which is correct anyway, since 6.2 understands the modern container.

## Version acceptance rules of the PT 6.2 loader

Measured empirically against `PacketTracer6.exe` 6.2.0.0052 (Student):

| embedded `<VERSION>` | result |
|---|---|
| `6.2.0.0052` | opens |
| `6.2.0.0051`, `6.2.0.0053` | opens |
| `6.1.0.0120` | opens |
| `7.0.0.xxxx` | opens (!) |
| `6.2.1.0014` | **rejected** |
| `6.3`, `6.9.9` | **rejected** |
| `7.1+`, `8.x` | **rejected** |

So the check is neither a simple `<=` comparison nor a strict equality —
it behaves like a per-major/minor allow-list around the loader's own build.
`6.2.0.0052` is the exact build string inside the Student binary and the
safest value to embed. Inside `PacketTracer6.exe` (32-bit), the `<VERSION>`
element is located by a plain string search at VA `0x41d287`, and the
`"6.1"` comparison at `0x42e130` selects the decompression path — neither
is a strict gate. The actual reject path flows through an indirect call
(`0x26a70f8`) returning 0, which pops the "not compatible" dialog.

## XML schema notes

Top-level sections observed in PT 8.0 files (all pass through conversion
byte-identical):

```
<PACKETTRACER5>
  <VERSION>
  <PIXMAPBANK>           user images
  <MOVIEBANK>
  <NETWORK>
    <DEVICES>  <DEVICE><ENGINE>…</ENGINE>…</DEVICE>  </DEVICES>
    <LINKS>    <LINK><TYPE/><CABLE>…</CABLE></LINK>  </LINKS>
    …(notes, rectangles, clusters)…
  </NETWORK>
  <PHYSICALWORKSPACE>    wiring-closet view, racks, GUID paths in 7.x+
  …(activity wizard data in .pka)…
</PACKETTRACER5>
```

Device reference styles in links differ by era:

| era | `<FROM>`/`<TO>` content |
|---|---|
| PT ≤ 7.x | positional device index (`0`, `1`, `2`…) |
| PT 8.x+ | `save-ref-id:<uint64>` matching each device's `<SAVE_REF_ID>` |

PT 6.2 only understands the positional form. The positional index counts
devices **in document order after any removals**, so conversion must remap,
not just rewrite the syntax.
