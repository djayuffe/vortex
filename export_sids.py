"""Export the exact scores linked into Vortex as standalone PAL 2SID PSIDs."""

import argparse
import json
import struct
from pathlib import Path

BASES = (0x1100, 0x3000)
ENTRY = 0x1000
END = 0x4800
MUSIC = Path(__file__).resolve().parent / 'music'


def unpack_song(banks, track):
    ram = bytearray(END - ENTRY)
    driver_ranges = []
    offset = 2
    for base, bank, limit in zip(BASES, banks, (*BASES[1:], END), strict=True):
        ram[base - ENTRY:base - ENTRY + len(bank)] = bank
        driver_ranges.append(range(base, base + len(bank)))
        address, size = struct.unpack_from('<HH', track, offset)
        offset += 4
        if address != base + len(bank) or address + size > limit or offset + size > len(track):
            raise ValueError(f'Invalid score segment at ${address:04x}')
        ram[address - ENTRY:address - ENTRY + size] = track[offset:offset + size]
        offset += size
        score_end = address + size
    while offset + 2 <= len(track):
        address, = struct.unpack_from('<H', track, offset)
        offset += 2
        if address == 0 and offset == len(track):
            break
        if offset >= len(track) or not any(address in bank for bank in driver_ranges):
            raise ValueError(f'Invalid driver patch at ${address:04x}')
        ram[address - ENTRY] = track[offset]
        offset += 1
    else:
        raise ValueError('Missing driver patch terminator')
    # JMP init / JMP play. Like the demo, wait through two raster callbacks
    # after clearing the SID envelopes before allowing the first attack.
    driver = bytes.fromhex(
        '4c0610 4c1110 '               # entry points at $1000 and $1003
        'a902 8d2010 200011 4c0030 '   # init: set warmup, initialize both chips
        'ad2010 f004 ce2010 60 '       # play: count down or fall through to tick
        '200311 4c0330 00'             # tick both chips, then warmup byte at $1020
    )
    ram[:len(driver)] = driver
    return bytes(ram[:score_end - ENTRY])


def psid(title, banks, track):
    header = struct.pack(
        '>4s7HI32s32s32sH4B', b'PSID', 3, 0x7c, 0, ENTRY, ENTRY + 3, 1, 1, 0,
        title.encode('ascii'), b'djayuffe', b'Out of This World - Vortex',
        0x00a4, 0, 0, 0x42, 0,  # PAL, MOS8580 on both chips, second SID at $D420
    )
    return header + struct.pack('<H', ENTRY) + unpack_song(banks, track)


def export(directory, music=MUSIC):
    info = json.loads((music / 'tracks.json').read_text())
    banks = [(music / f'bank{i}.bin').read_bytes() for i in range(2)]
    directory.mkdir(parents=True, exist_ok=True)
    for index, song in enumerate(info, 1):
        track = (music / f't{index:02}.prg').read_bytes()
        (directory / f'{index:02}_{song["slug"]}.sid').write_bytes(psid(song['title'], banks, track))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    export(parser.parse_args().directory)
