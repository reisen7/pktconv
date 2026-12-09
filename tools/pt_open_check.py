# -*- coding: utf-8 -*-
"""pt_open_check — verify that a .pkt file actually opens in Packet Tracer 6.2.

Windows-only utility. Spawns the real PacketTracer executable with the file,
watches its windows for a few seconds and reports one of:

    OPENED       main window appeared with the file name in the title
    REJECTED     'Invalid File -- Packet Tracer' dialog appeared
    CRASHED      'has stopped working unexpectedly' dialog appeared
    EXITED(rc)   process exited early
    TIMEOUT      none of the above within the wait window

Usage:
    python tools/pt_open_check.py --pt-exe "C:\\path\\to\\PacketTracer6.exe" file.pkt [...]

Exit code: 0 if every file OPENED, 1 otherwise.

Requires pywin32 (pip install pywin32).
"""
import argparse
import os
import subprocess
import sys
import time


def kill_image(exe_basename: str):
    os.system(f'taskkill /F /IM {exe_basename} >nul 2>&1')
    time.sleep(1.2)


def probe(pt_exe: str, path: str, wait: float = 15.0) -> str:
    import win32gui
    import win32process

    basename = os.path.basename(pt_exe)
    kill_image(basename)
    proc = subprocess.Popen([pt_exe, os.path.abspath(path)],
                            cwd=os.path.dirname(pt_exe))
    deadline = time.time() + wait
    status = 'TIMEOUT'
    try:
        while time.time() < deadline:
            time.sleep(1.2)
            rc = proc.poll()
            wins = []

            def cb(hwnd, res):
                try:
                    _, wpid = win32process.GetWindowThreadProcessId(hwnd)
                except Exception:
                    return
                if wpid == proc.pid and win32gui.IsWindowVisible(hwnd):
                    res.append((hwnd, win32gui.GetClassName(hwnd),
                                win32gui.GetWindowText(hwnd)))

            win32gui.EnumWindows(cb, wins)
            titles = [t for _, _, t in wins]
            if rc is not None:
                status = f'EXITED(rc={rc})'
                break
            if any('Invalid File' in t for t in titles):
                status = 'REJECTED'
                break
            if any(c == '#32770' for _, c, _ in wins):
                status = 'CRASHED'
                break
            if any(t.startswith('Cisco Packet Tracer') and ' - ' in t
                   for t in titles):
                status = 'OPENED'
                break
    finally:
        if proc.poll() is None:
            kill_image(basename)
    return status


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('files', nargs='+', help='.pkt files to test')
    ap.add_argument('--pt-exe', required=True,
                    help='path to PacketTracer6.exe (PT 6.2 binary)')
    ap.add_argument('--wait', type=float, default=15.0,
                    help='seconds to watch each file (default 15)')
    args = ap.parse_args(argv)

    try:
        import win32gui  # noqa: F401
    except ImportError:
        print('pywin32 required: pip install pywin32', file=sys.stderr)
        return 2

    ok = True
    for f in args.files:
        st = probe(args.pt_exe, f, args.wait)
        print(f'{f}: {st}')
        if st != 'OPENED':
            ok = False
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
