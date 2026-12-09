"""pktconv command-line interface.

    python -m pktconv convert input.pkt [-o output.pkt] [options]
    python -m pktconv info input.pkt
    python -m pktconv decompile input.pkt -o output.xml
    python -m pktconv compile input.xml -o output.pkt
"""
import argparse
import os
import sys

from . import __version__
from .api import convert_file, default_output_path
from .convert import read_version, TARGET_VERSION, is_incompatible_model
from .crypto.pipeline import PktPipeline, PktFormatError


def _cmd_convert(args) -> int:
    inputs = []
    for item in args.input:
        if os.path.isdir(item):
            for fn in sorted(os.listdir(item)):
                if fn.lower().endswith((".pkt", ".pka")):
                    inputs.append(os.path.join(item, fn))
        else:
            inputs.append(item)

    rc = 0
    for inp in inputs:
        if args.output and len(inputs) == 1:
            outp = args.output
        elif args.output_dir:
            os.makedirs(args.output_dir, exist_ok=True)
            base = os.path.splitext(os.path.basename(inp))[0]
            ext = os.path.splitext(inp)[1] or ".pkt"
            outp = os.path.join(args.output_dir, base + "_pt62" + ext)
        else:
            outp = default_output_path(inp)
        try:
            _, report = convert_file(
                inp, outp,
                target_version=args.target_version,
                drop_unknown_models=args.drop_unknown,
                keep_console_links=args.keep_console_links,
            )
        except PktFormatError as e:
            print(f"error: {e}", file=sys.stderr)
            rc = 2
            continue
        print(f"{inp} -> {outp}")
        print(report.render_text())
        print()
    return rc


def _cmd_info(args) -> int:
    pipe = PktPipeline()
    rc = 0
    for inp in args.input:
        try:
            xml = pipe.decompile(open(inp, "rb").read())
        except PktFormatError as e:
            print(f"{inp}: not decodable ({e})", file=sys.stderr)
            rc = 2
            continue
        ver = read_version(xml) or "unknown"
        import re
        ndev = len(re.findall(rb"<DEVICE>", xml))
        nlink = len(re.findall(rb"<LINK>", xml))
        models = sorted(set(m.decode("utf-8", "replace") for m in
                            re.findall(rb"<TYPE[^>]*model=\"([^\"]*)\"", xml)))
        incompatible = sorted(m for m in models if is_incompatible_model(m))
        print(f"{inp}")
        print(f"  version:   {ver}")
        print(f"  devices:   {ndev}")
        print(f"  links:     {nlink}")
        print(f"  models:    {', '.join(models) if models else '-'}")
        if incompatible:
            print(f"  incompatible with 6.2: {', '.join(incompatible)}")
    return rc


def _cmd_decompile(args) -> int:
    pipe = PktPipeline()
    try:
        xml = pipe.decompile(open(args.input, "rb").read())
    except PktFormatError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    open(args.output, "wb").write(xml)
    print(f"{args.input} -> {args.output} ({len(xml)} bytes xml)")
    return 0


def _cmd_compile(args) -> int:
    pipe = PktPipeline()
    xml = open(args.input, "rb").read()
    open(args.output, "wb").write(pipe.compile(xml))
    print(f"{args.input} -> {args.output}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="pktconv",
        description="Convert Cisco Packet Tracer 7.x/8.x/9.x .pkt/.pka files "
                    "so they open in Packet Tracer 6.2.")
    ap.add_argument("--version", action="version", version=f"pktconv {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    pc = sub.add_parser("convert", help="convert .pkt/.pka files to PT 6.2 format")
    pc.add_argument("input", nargs="+", help="input file(s) or directory")
    pc.add_argument("-o", "--output", help="output path (single input only)")
    pc.add_argument("--output-dir", help="write outputs into this directory")
    pc.add_argument("--target-version", default=TARGET_VERSION,
                    help=f"version string to embed (default {TARGET_VERSION})")
    pc.add_argument("--drop-unknown", action="store_true",
                    help="strict mode: also drop devices whose model is not "
                         "confirmed to exist in PT 6.2")
    pc.add_argument("--keep-console-links", action="store_true",
                    help="do not drop RS-232 console links (experimental; "
                         "they cannot work in 6.2)")
    pc.set_defaults(func=_cmd_convert)

    pi = sub.add_parser("info", help="inspect a .pkt/.pka file")
    pi.add_argument("input", nargs="+")
    pi.set_defaults(func=_cmd_info)

    pd = sub.add_parser("decompile", help="extract the inner XML document")
    pd.add_argument("input")
    pd.add_argument("-o", "--output", required=True)
    pd.set_defaults(func=_cmd_decompile)

    pk = sub.add_parser("compile", help="pack an XML document into .pkt")
    pk.add_argument("input")
    pk.add_argument("-o", "--output", required=True)
    pk.set_defaults(func=_cmd_compile)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
