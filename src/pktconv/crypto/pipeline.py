"""Packet Tracer .pkt/.pka container pipeline.

Format (shared by Packet Tracer 5.3.3 through at least 9.x):

    plaintext XML
      -> Qt qCompress        (4-byte big-endian length header + zlib stream)
      -> stage2 XOR          byte[i] ^= (len - i) & 0xFF   (position-dependent)
      -> Twofish-128 EAX     key = 0x89*16, nonce = 0x10*16, empty AAD,
                             16-byte tag appended after the ciphertext
      -> stage1 mirror-XOR   out[L-1-i] = in[i] ^ ((L - i*L) & 0xFF)

Files produced by Packet Tracer 5.3.0 and older use a legacy single-XOR
wrapper instead; decryption of those is also supported here.

Vendored and reworked from the pktforge project — MIT License,
Copyright (c) 2026 I Nyoman Widiyasa Jayananda. The optional
pycryptodome fast path produces byte-identical output to the
pure-Python fallback.
"""
import struct
import zlib

from .eax import EAX
from .twofish_py import Twofish

DEFAULT_PKT_KEY = bytes([137]) * 16  # 0x89 * 16
DEFAULT_PKT_IV = bytes([16]) * 16    # 0x10 * 16
LEGACY_ZLIB_WBITS = (15, -15, 31)


class PktFormatError(ValueError):
    """Raised when bytes do not decode as any known .pkt container."""


# ---------------------------------------------------------------------------
# optional pycryptodome acceleration
# ---------------------------------------------------------------------------

def _load_fast_twofish():
    try:
        from Crypto.Cipher import Twofish as _PCD_Twofish  # type: ignore
        return _PCD_Twofish
    except Exception:
        return None


_PCD_TWOFISH = _load_fast_twofish()


# ---------------------------------------------------------------------------
# obfuscation layers
# ---------------------------------------------------------------------------

def deobf_stage1(data: bytes) -> bytes:
    data_len = len(data)
    return bytes(data[data_len - 1 - i] ^ ((data_len - i * data_len) & 0xFF) for i in range(data_len))


def obf_stage1(data: bytes) -> bytes:
    data_len = len(data)
    output = bytearray(data_len)
    for i in range(data_len):
        key_byte = (data_len - i * data_len) & 0xFF
        output[data_len - 1 - i] = data[i] ^ key_byte
    return bytes(output)


def deobf_stage2(data: bytes) -> bytes:
    data_len = len(data)
    return bytes(b ^ ((data_len - i) & 0xFF) for i, b in enumerate(data))


obf_stage2 = deobf_stage2  # the layer is symmetric


def uncompress_qt(blob: bytes) -> bytes:
    size = struct.unpack(">I", blob[:4])[0]
    return zlib.decompress(blob[4:])[:size]


def compress_qt(xml_data: bytes) -> bytes:
    return struct.pack(">I", len(xml_data)) + zlib.compress(xml_data)


def legacy_xor_schedule(data: bytes) -> bytes:
    size = len(data)
    out = bytearray()
    for byte in data:
        out.append((byte ^ size) & 0xFF)
        size -= 1
    return bytes(out)


def try_legacy_decompile(data: bytes) -> bytes:
    out = legacy_xor_schedule(data)
    for wbits in LEGACY_ZLIB_WBITS:
        try:
            return zlib.decompress(out[4:], wbits=wbits)
        except zlib.error:
            continue
    raise PktFormatError("not a modern or legacy .pkt container")


# ---------------------------------------------------------------------------
# pipeline
# ---------------------------------------------------------------------------

class PktPipeline:
    """Encrypt/decrypt .pkt/.pka container bytes.

    Parameters
    ----------
    key, iv:
        Cipher constants. The defaults are the constants hard-coded in
        every Packet Tracer release since 5.3.3; there is no per-file key.
    use_pycryptodome:
        True (default) uses pycryptodome's Twofish when importable,
        False forces the pure-Python implementation. Output bytes are
        identical either way; only speed differs.
    """

    def __init__(self, key: bytes = DEFAULT_PKT_KEY, iv: bytes = DEFAULT_PKT_IV,
                 use_pycryptodome: bool = True):
        self.key = key
        self.iv = iv
        self.fast = bool(use_pycryptodome and _PCD_TWOFISH is not None)

    # -- fast path -------------------------------------------------------

    def _fast_decrypt(self, ciphertext: bytes, tag: bytes) -> bytes:
        cipher = _PCD_TWOFISH.new(self.key, _PCD_TWOFISH.MODE_EAX, nonce=self.iv)
        return cipher.decrypt_and_verify(ciphertext, tag)

    def _fast_encrypt(self, plaintext: bytes):
        cipher = _PCD_TWOFISH.new(self.key, _PCD_TWOFISH.MODE_EAX, nonce=self.iv)
        return cipher.encrypt_and_digest(plaintext)

    # -- slow path -------------------------------------------------------

    def _slow_decrypt(self, ciphertext: bytes, tag: bytes) -> bytes:
        tf = Twofish(self.key)
        eax = EAX(tf.encrypt)
        return eax.decrypt(nonce=self.iv, ciphertext=ciphertext, tag=tag)

    def _slow_encrypt(self, plaintext: bytes):
        tf = Twofish(self.key)
        eax = EAX(tf.encrypt)
        return eax.encrypt(nonce=self.iv, plaintext=plaintext)

    # -- public API ------------------------------------------------------

    def decompile(self, pkt_bytes: bytes) -> bytes:
        """Decode .pkt/.pka container bytes into the inner XML document."""
        stage1 = deobf_stage1(pkt_bytes)
        if len(stage1) >= 16:
            ciphertext, tag = stage1[:-16], stage1[-16:]
            try:
                if self.fast:
                    decrypted = self._fast_decrypt(ciphertext, tag)
                else:
                    decrypted = self._slow_decrypt(ciphertext, tag)
                return uncompress_qt(deobf_stage2(decrypted))
            except Exception:
                pass  # fall through to legacy
        try:
            return try_legacy_decompile(pkt_bytes)
        except PktFormatError:
            raise PktFormatError(
                "input is neither a modern (5.3.3+) nor legacy Packet Tracer container"
            ) from None

    def compile(self, xml_bytes: bytes) -> bytes:
        """Encode an XML document into valid .pkt/.pka container bytes."""
        compressed = compress_qt(xml_bytes)
        stage2_blob = obf_stage2(compressed)
        if self.fast:
            ciphertext, tag = self._fast_encrypt(stage2_blob)
        else:
            ciphertext, tag = self._slow_encrypt(stage2_blob)
        return obf_stage1(ciphertext + tag)


_default = None


def _shared() -> PktPipeline:
    global _default
    if _default is None:
        _default = PktPipeline()
    return _default


def decompile(pkt_bytes: bytes) -> bytes:
    """Decode .pkt/.pka bytes using the shared default pipeline."""
    return _shared().decompile(pkt_bytes)


def compile(xml_bytes: bytes) -> bytes:  # noqa: A001 - intentional API name
    """Encode XML bytes using the shared default pipeline."""
    return _shared().compile(xml_bytes)
