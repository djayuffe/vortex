#!/usr/bin/env python3
"""Import the two album directories and prepare compact, bit-exact disk assets."""

import argparse
import json
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from mesh import SPRITE_START

ROOT = Path(__file__).resolve().parent
BASES = (0x1100, 0x3000)
SIDS = (0xD400, 0xD420)
STAGE = 0x6000
STATE = ('sp_bk', 'sp_gate', 'sp_cfh', 'sp_pp', 'sp_rp', 'sp_rt', 'sp_ticks', 'sp_vol', 'sp_fm',
         'sp_vdf', 'sp_fade', 'sp_play', 'sp_pn1', 'sp_pl1')


def symfile(path):
    return {name: int(value, 16) for name, value in re.findall(
        r'^\s*([\w.]+)\s*=\s*\$([0-9a-f]+)', path.read_text(), re.M
    )}


def import_album(album, scratch):
    # Both volumes use the same module names, so import each in a clean process.
    program = """
import json, subprocess, sys
from pathlib import Path
sys.path.append(sys.argv[2])
from music_engine import corrected_driver, trace_score
from tracker import Player
from arrange import arrange, bars
from score import TRACKS

out = Path(sys.argv[1])
corrected_driver(Path("lib/sidplay3.asm"), out / "fixed.asm")
data = []
for index, track in enumerate(TRACKS):
    tunes = arrange(index)
    for chip, (base, io) in enumerate(zip((0x1100, 0x3000), (0xd400, 0xd420))):
        root = out / f'{index}_{chip}'
        asm = root.with_suffix('.asm')
        code = f'* = ${base:04x}\\nSID_BASE = ${io:04x}\\n jmp sp_start\\n jmp sid_tick\\n'
        score = tunes[chip].emit()
        for suffix, driver in (('', 'lib/sidplay3.asm'), ('.fixed', out / "fixed.asm")):
            asm.write_text(code + f'!source "{driver}"\\n' + score, encoding='ascii')
            subprocess.run(['acme', '-f', 'plain', '-l', str(root.with_suffix(suffix + '.sym')),
                            '-o', str(root.with_suffix(suffix + '.bin')), str(asm)], check=True)
    data.append(dict(title=track.title, slug=track.slug, bpm=round(track.bpm),
                     bars=bars(index), bar_ticks=track.bar_ticks))
    audit = trace_score(Player, tunes, track.bar_ticks, bars(index))
    (out / f'{index}.json').write_text(json.dumps(audit))
(out / 'tracks.json').write_text(json.dumps(data))
"""
    subprocess.run([sys.executable, '-c', program, str(scratch), str(ROOT)],
                   cwd=album / 'source', check=True)
    info = json.loads((scratch / 'tracks.json').read_text())
    assert len(info) == len(list((album / 'SID').glob('*.sid')))
    for index, track in enumerate(info):
        (original,) = (album / 'SID').glob(f'*_{track["slug"]}.sid')
        psid = original.read_bytes()
        assert psid[:6] == b'PSID\0\3' and psid[0x7A] == 0x42
        load = int.from_bytes(psid[0x7C:0x7E], 'little')
        chips = []
        for chip, base in enumerate(BASES):
            stem = scratch / f'{index}_{chip}'
            symbols = symfile(stem.with_suffix('.sym'))
            data = stem.with_suffix('.bin').read_bytes()
            split = symbols['T_SPD'] - base
            assert data == psid[0x7E + base - load:0x7E + base - load + len(data)], original
            fixed = stem.with_suffix('.fixed.bin').read_bytes()
            fixed_symbols = symfile(stem.with_suffix('.fixed.sym'))
            assert len(fixed) == len(data) and fixed[split:] == data[split:], original
            assert fixed_symbols['T_SPD'] == symbols['T_SPD'], original
            assert all(fixed_symbols[name] == symbols[name] for name in STATE), original
            chips.append((fixed[:split], fixed[split:],
                          {symbol: fixed_symbols[symbol] for symbol in STATE}))
        yield track, chips, json.loads((scratch / f'{index}.json').read_text())


def pack_score(banks, baseline):
    patch = bytearray()
    chunks = bytearray()
    for base, (code, score, symbols), (old, _, old_symbols) in zip(BASES, banks, baseline):
        assert symbols == old_symbols and len(code) == len(old)
        address = base + len(code)
        assert address + len(score) <= (0x3000 if base == BASES[0] else SPRITE_START)
        chunks.extend(struct.pack('<HH', address, len(score)))
        chunks.extend(score)
        restored = bytearray(old)
        for offset, (value, before) in enumerate(zip(code, old)):
            if value != before:
                patch.extend(struct.pack('<HB', base + offset, value))
                restored[offset] = value
        assert restored == code
    data = struct.pack('<H', STAGE) + chunks + patch + b'\0\0'
    assert len(data) <= 0x1102, f'{len(data)} bytes exceeds the disk staging buffer'
    return data


def prepare(albums, output):
    output.mkdir(parents=True, exist_ok=True)
    tracks = []
    references = {}
    baseline = None
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        for album in albums:
            for track, banks, reference in import_album(album, scratch):
                if baseline is None:
                    baseline = banks
                    for chip, (code, _, _) in enumerate(banks):
                        (output / f'bank{chip}.bin').write_bytes(code)
                    (output / 'state.inc').write_text(''.join(
                        f'bank{chip}_{name} = ${value:04x}\n'
                        for chip, (_, _, table) in enumerate(banks)
                        for name, value in table.items()))
                number = len(tracks) + 1
                tracks.append(track)
                references[track["slug"]] = reference
                data = pack_score(banks, baseline)
                (output / f't{number:02}.prg').write_bytes(data)
                print(f'{number:02} {track["title"]:22} {len(data):4} bytes on disk', flush=True)
    assert len(tracks) == 14
    (output / 'tracks.json').write_text(json.dumps(tracks, indent=2) + '\n')
    return references


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('albums', type=Path, nargs=2)
    args = parser.parse_args()
    refs = prepare([path.resolve() for path in args.albums], ROOT / 'music')
    (ROOT / 'test/sid_reference.json').write_text(json.dumps(refs, indent=2) + '\n')
