#!/usr/bin/env python3
"""Regenerate the eight-bar Helix Foundry encore from the original Psytechno sources."""

import argparse
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from prepare_music import BASES, ROOT, SIDS, STATE, pack_score, symfile

LEADS = (
    '0:7/2 3:8/1 5:13/2 8:12/2 11:19/2 14:13/2',
    '0:12/3 3:^13/2 6:19/2 9:18/1 12:8/3',
    '0:7/2 2:^8/2 5:12/2 8:13/2 11:19/2 14:20/2',
    '0:19/3 3:^13/2 6:12/1 8:7/3 11:1/1',
    '0:12/2 2:^13/2 5:19/2 8:20/2 11:24/2 14:19/2',
    '0:20/3 3:^19/2 6:18/1 8:13/2 11:12/2 14:8/2',
    '0:7/2 2:^8/2 4:13/2 6:12/2 8:19/3 11:^20/2 14:24/2',
    '0:19/3 3:^18/2 6:13/2 8:12/3 11:^0/3',
)
ANSWERS = (
    '1:0/2 6:3/2 10:7/2 14:1/1',
    '2:8/2 5:7/1 8:13/2 12:12/2',
    '1:12/2 4:8/2 7:7/1 10:6/2 14:1/2',
    '1:0/2 6:7/2 10:6/2',
    '1:19/2 4:15/2 7:12/1 9:13/2 13:7/2',
    '2:13/2 5:12/2 8:8/2 11:6/2 15:1/1',
    '1:3/2 5:6/2 9:7/2 12:12/3',
    '1:7/3 5:1/2 9:0/4',
)
# E pedal with chromatic pickups. Indices are sixteenth-note rows.
BASS = (
    '. 0 0 7 . 0 0 1 . 0 12 0 . 0 0 6',
    '. 0 1 0 . 0 7 0 . 0 0 6 . 0 13 0',
    '. 0 0 0 . 0 8 7 . 0 0 1 . 0 0 12',
    '. 0 0 6 . 0 0 1 . 0 7 0 . . . .',
    '. 0 0 0 . 0 0 1 . 0 7 0 . 0 12 0',
    '. 0 0 1 . 0 7 0 . 0 0 1 . 0 6 7',
    '. 0 12 0 . 0 13 0 . 0 7 0 . 0 8 0',
    '. 0 0 0 . 0 7 0 . 0 1 0 . . . .',
)


def compose(source):
    sys.path.insert(0, str(source))
    from arrange import TRACKS, arrange, bars
    from phrases import add_bar, motif, pitch
    from tracker import Player, note

    index = next(i for i,t in enumerate(TRACKS) if t.slug == 'helix_foundry')
    track = TRACKS[index]
    banks = arrange(index)
    pedal = note(track.key)
    cut = bars(index)-8
    for chip, bank in enumerate(banks):
        previous = bank.ol
        bank.ol = [[], [], []]
        for i in range(8):
            groove = (0,1,0,3,0,1,0,7)[i]
            melody = (0,1,0,3,4,5,4,7)[i]
            beat = (0, 4, 8) if i in (3, 7) else (0, 4, 8, 12)
            drums = [(r,2,'kick','C-4') for r in beat]
            if chip:
                drums += [(r,1,'open' if r in (6,14) else 'closed','C-5')
                          for r in (3,6,10,15) if i not in (3,7) or r < 12]
            else:
                drums += [(r,1,'rim','C-5') for r in (6,10)]
                if i == 3:
                    drums += [(r,1,'clap','C-5') for r in (12,13,14,15)]
                elif i == 7:
                    drums += [(12,1,'ghost','C-4')]
            low = []
            for r,value in enumerate(BASS[groove].split()):
                if value == '.':
                    continue
                if not chip:
                    low.append((r,1,'push' if r%4==1 else 'low',pitch(pedal+int(value))))
                elif r%4==2 or (groove==1 and r%4==3):
                    low.append((r,1,'acid' if r%4==3 else 'sub',
                                pitch(pedal + min(7,int(value)) + (12 if r%4==3 else 0))))
            lead = motif(LEADS[melody] if not chip else ANSWERS[groove], pedal+24,
                         ('mercury' if i<4 else 'forge') if not chip else ('glass' if groove!=7 else 'canopy'))
            for voice, phrase in enumerate((sorted(drums), low, lead)):
                add_bar(bank, voice, phrase)
        bank.ol = [old[:cut] + extra + old[cut:] for old,extra in zip(previous,bank.ol,strict=True)]
        bank.finish([0,0,0])
    return track, banks, Player, cut


def render_assets(source, sid_path):
    track,banks,model,cut = compose(source)
    previous = symfile(ROOT/'music/state.inc')
    baseline = [
        ((ROOT/'music'/f'bank{i}.bin').read_bytes(),b'',
         {symbol:previous[f'bank{i}_{symbol}'] for symbol in STATE}) for i in range(2)
    ]
    compiled = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for i,(base,io,tune) in enumerate(zip(BASES,SIDS,banks,strict=True)):
            asm=tmp/f'bank{i}.asm'
            sym=asm.with_suffix('.sym')
            binary=asm.with_suffix('.bin')
            asm.write_text(f'* = ${base:04x}\nSID_BASE = ${io:04x}\n jmp sp_start\n'
                           ' jmp sid_tick\n!source "lib/sidplay3.asm"\n'+tune.emit())
            subprocess.run(['acme','-f','plain','-l',str(sym),'-o',str(binary),str(asm)],
                           cwd=source,check=True)
            data=binary.read_bytes()
            labels=symfile(sym)
            cut_at=labels['T_SPD']-base
            compiled.append((data[:cut_at],data[cut_at:],{symbol:labels[symbol] for symbol in STATE}))
    packed=pack_score(compiled,baseline)
    (ROOT/'music/t14.prg').write_bytes(packed)
    tracks_path=ROOT/'music/tracks.json'
    tracks=json.loads(tracks_path.read_text())
    tracks[-1]['bars']=len(banks[0].ol[0])
    tracks[-1]['encore_bars']=8
    tracks[-1]['encore_start']=cut
    tracks_path.write_text(json.dumps(tracks,indent=2)+'\n')

    # Reference audio is derived from the tracker model, independently of
    # the patched 6510 code and its live loader.
    fixtures=ROOT/'test/sid_reference.json'
    refs=json.loads(fixtures.read_text())
    entry=refs[track.slug]
    ticks=(len(banks[0].ol[0])+4)*track.bar_ticks
    m=[model(tune) for tune in banks]
    sha=hashlib.sha256()
    for n in range(ticks):
        for chip in m:
            sha.update(bytes(chip.tick()))
        if n+1 == entry['frames']:
            assert sha.hexdigest() == entry['sha256'], 'encore changed the opening bars'
    entry['encore']={'frames':ticks,'sha256':sha.hexdigest()}
    fixtures.write_text(json.dumps(refs,indent=2)+'\n')

    if sid_path:
        from build import make_psid
        payload=bytearray.fromhex('4c 06 10 4c 0c 10 20 00 11 4c 00 30 20 03 11 4c 03 30')
        for base,(code,score,_) in zip(BASES,compiled,strict=True):
            payload.extend(bytes(base-0x1000-len(payload)))
            payload.extend(code+score)
        sid_path.write_bytes(make_psid(track,payload))
    print(f'{track.title}: {len(banks[0].ol[0])} bars, {len(packed)} bytes, {ticks} reference ticks')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path,help='source folder from the Psytechno volume')
    parser.add_argument('--sid',type=Path,help='also write a standalone audition PSID')
    args=parser.parse_args()
    render_assets(args.source.resolve(),args.sid.resolve() if args.sid else None)
