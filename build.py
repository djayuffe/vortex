#!/usr/bin/env python3
"""Build the PAL C64 demo as a single D64 (ACME and VICE c1541 required)."""

import argparse
import json
import struct
import subprocess
import tempfile
from pathlib import Path

from art import tables
from mesh import SPRITE_START

ROOT = Path(__file__).resolve().parent


def build(out, symbols=None, program=None, c1541='c1541'):
    music = ROOT / 'music'
    tracks = json.loads((music / 'tracks.json').read_text())
    assert len(tracks) == 14
    pieces = tables(tracks, ROOT / 'generated')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as scratch:
        prg = Path(scratch) / 'outworld.prg'
        disk = Path(scratch) / 'demo.d64'
        options = ['-l', str(symbols)] if symbols else []
        subprocess.run(['acme', '-f', 'cbm', *options, '-o', str(prg), 'demo.asm'],
                       cwd=ROOT, check=True)
        args = [c1541, '-format', 'OUT OF THIS WRLD,OW', 'd64', str(disk),
                '-write', str(prg), 'outworld']
        for n in range(1, 15):
            track = music / f't{n:02}.prg'
            payload = track.read_bytes()
            if len(payload) > 0x1102:
                raise ValueError(f'{track.name} would overflow the C64 load buffer')
            _, left_size = struct.unpack_from('<HH', payload, 2)
            right_address, right_size = struct.unpack_from('<HH', payload, 6 + left_size)
            if right_address + right_size > SPRITE_START:
                raise ValueError(f'{track.name} would overlap the VIC-II sprites')
            args += ['-write', str(track), f't{n:02}']
        for name in pieces:
            file = ROOT / 'generated' / (name.lower() + '.prg')
            if file.stat().st_size > 0x1102:
                raise ValueError(f'{file.name} would overflow the C64 load buffer')
            args += ['-write', str(file), name.lower()]
        subprocess.run([*args, '-validate', '-list'], check=True)
        if program:
            program.write_bytes(prg.read_bytes())
        disk.replace(out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('disk', type=Path)
    parser.add_argument('--symbols', type=Path)
    parser.add_argument('--program', type=Path)
    parser.add_argument('--c1541', default='c1541')
    args = parser.parse_args()
    build(args.disk.resolve(), args.symbols.resolve() if args.symbols else None,
          args.program.resolve() if args.program else None, args.c1541)
