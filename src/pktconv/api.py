"""File/bytes-level conversion API."""
import os

from .convert import convert_xml, TARGET_VERSION
from .crypto.pipeline import PktPipeline, PktFormatError


def convert_bytes(pkt_bytes: bytes,
                  target_version: str = TARGET_VERSION,
                  drop_unknown_models: bool = False,
                  keep_console_links: bool = False,
                  pipeline: PktPipeline = None):
    """Convert container bytes -> (output_bytes, ConvertReport)."""
    pipe = pipeline or PktPipeline()
    xml = pipe.decompile(pkt_bytes)
    out_xml, report = convert_xml(
        xml,
        target_version=target_version,
        drop_unknown_models=drop_unknown_models,
        keep_console_links=keep_console_links,
    )
    return pipe.compile(out_xml), report


def default_output_path(input_path: str) -> str:
    base, ext = os.path.splitext(input_path)
    return base + "_pt62" + (ext or ".pkt")


def convert_file(input_path: str,
                 output_path: str = None,
                 target_version: str = TARGET_VERSION,
                 drop_unknown_models: bool = False,
                 keep_console_links: bool = False) -> tuple:
    """Convert a .pkt/.pka file on disk.

    Returns (output_path, ConvertReport). Never modifies the input file.
    """
    with open(input_path, "rb") as f:
        raw = f.read()
    try:
        out, report = convert_bytes(
            raw,
            target_version=target_version,
            drop_unknown_models=drop_unknown_models,
            keep_console_links=keep_console_links,
        )
    except PktFormatError as e:
        raise PktFormatError(f"{input_path}: {e}") from None

    output_path = output_path or default_output_path(input_path)
    with open(output_path, "wb") as f:
        f.write(out)
    return output_path, report
