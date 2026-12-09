# -*- coding: utf-8 -*-
"""Minimal programmatic conversion demo.

    python examples/convert_demo.py input.pkt [output.pkt]
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from pktconv import convert_file  # noqa: E402


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    inp = sys.argv[1]
    outp = sys.argv[2] if len(sys.argv) > 2 else None
    out_path, report = convert_file(inp, outp)
    print(f"written: {out_path}")
    print(report.render_text())
    return 0


if __name__ == "__main__":
    sys.exit(main())
