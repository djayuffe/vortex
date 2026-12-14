#!/usr/bin/env python3
"""Build the PAL C64 demo as a single D64 (ACME and VICE c1541 required)."""

import argparse
import json
import re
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


def track_banks(n):
    """Track n (1..14): {address: byte} of both driver banks with its score and patches."""
    music = ROOT / 'music'
    mem = {}
    for base, name in ((0x1100, 'bank0.bin'), (0x3000, 'bank1.bin')):
        for i, b in enumerate((music / name).read_bytes()):
            mem[base + i] = b
    data = (music / f't{n:02}.prg').read_bytes()
    p = 2
    for _ in range(2):
        dest, size = struct.unpack_from('<HH', data, p)
        p += 4
        for i in range(size):
            mem[dest + i] = data[p + i]
        p += size
    while data[p + 1]:
        mem[data[p] | data[p + 1] << 8] = data[p + 2]
        p += 3
    return mem


TM_APP = 0x6400                           # APP with TRACKMO (demo.asm)
TM_END = 0xd000                           # the full demo's kit keeps $d000-$dfff


def build_trackmo(out, track, symbols=None):
    """Track (1..14) as one load unit for the full demo of c64-effects-2: the program, both
    driver banks with the track in place and the whole atlas, from $0801 up to $cfff."""
    tracks = json.loads((ROOT / 'music' / 'tracks.json').read_text())
    gen = ROOT / 'generated_tm'
    out.parent.mkdir(parents=True, exist_ok=True)
    sym = symbols or out.with_suffix('.sym')
    music = track_banks(track)
    bank0_end = max(a for a in music if a < 0x3000) + 1
    bank1_end = max(a for a in music if a >= 0x3000) + 1
    assert bank1_end <= SPRITE_START, hex(bank1_end)
    free = [(0x0820, 0x1100), (bank0_end, 0x3000), (bank1_end, SPRITE_START),
            (SPRITE_START + 0x80, 0x4800),  # two sprites; then screens and font from $4800
            (0x5800, 0x6000)]                # colour staging at $6000, the program from $6400
    def assemble(zones, *defines):
        blocks = tables(tracks, gen, zones, trackmo=True)
        subprocess.run(['acme', '-DTRACKMO=1', f'-DTM_TRACK={track - 1}', *defines, '-f', 'cbm',
                        '-l', str(sym), '-o', str(out), 'demo.asm'], cwd=ROOT, check=True)
        labels = {k: int(v, 16) for k, v in
                  re.findall(r'^\s*(\w+)\s*=\s*\$([0-9a-fA-F]+)', sym.read_text(), re.M)}
        return blocks, labels

    # The program's size does not depend on where the frames are: a probe gives its end,
    # and the first zone of the atlas starts there.
    _, labels = assemble(((0x4000, 0xff00),), '-DTM_PROBE=1')
    start = labels['app_end']
    blocks, labels = assemble(((start, TM_END), *free))
    assert labels['app_end'] == start
    assert labels['app_start'] == TM_APP
    prg = out.read_bytes()
    assert prg[:2] == b'\x01\x08'
    mem, owner = {}, {}

    def put(address, value, who):
        assert address not in owner or owner[address] == who, (hex(address), who, owner.get(address))
        assert 0x0801 <= address < TM_END, (hex(address), who)
        mem[address], owner[address] = value, who

    for i, b in enumerate(prg[2:]):
        if 0x0801 + i < 0x0804 or 0x0801 + i >= TM_APP:
            put(0x0801 + i, b, 'program')
    for a, b in music.items():
        put(a, b, 'music')
    for dest, data in blocks:
        for i, b in enumerate(data):
            put(dest + i, b, 'atlas')
    end = max(mem) + 1
    image = bytes(mem.get(a, 0) for a in range(0x0801, end))
    out.write_bytes(b'\x01\x08' + image)
    used = sum(len(data) for _, data in blocks)
    print(f'{out.name}: track {track} "{tracks[track - 1]["title"]}", $0801-${end - 1:04x}, '
          f'{len(image)} bytes; program ${TM_APP:04x}-${start - 1:04x}, atlas {used} bytes '
          f'in {sum(1 for _, d in blocks if d)} zones')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('disk', type=Path, help='the D64, or with --trackmo the load unit (PRG)')
    parser.add_argument('--symbols', type=Path)
    parser.add_argument('--program', type=Path)
    parser.add_argument('--c1541', default='c1541')
    parser.add_argument('--trackmo', type=int, metavar='N',
                        help='build track N (1-14) as a load unit for the c64-effects-2 full demo')
    args = parser.parse_args()
    if args.trackmo:
        build_trackmo(args.disk.resolve(), args.trackmo,
                      args.symbols.resolve() if args.symbols else None)
    else:
        build(args.disk.resolve(), args.symbols.resolve() if args.symbols else None,
              args.program.resolve() if args.program else None, args.c1541)
