"""The full-demo load unit (build.py --trackmo N) on py65.

Starts the unit the way c64-effects-2's kit does (in RAM from $0801, $01 = $35, the kit's stub
in the stack page at $0100) and checks:
  - the real main loop with a raster IRQ every PAL frame: the IRQ handler plays the music,
    frames are drawn and flipped, V queues a scene change with its wipe, H the HUD; the SID
    registers tick for tick as in the direct run below;
  - the direct run (play_audio once a tick): both SIDs against the original PSID's fingerprints
    over four bars and the whole loop with four repeat bars;
  - every pose of the atlas at three lighting levels (test/cpu_test.py's verify_atlas);
  - with one SID ($d420 mirroring $d400): the detection, and SID 1 tick for tick as with two;
    with noise on $d41b (no usable readback) two SIDs are assumed;
  - at the end of the track and on SPACE: back to $0100 with the SIDs, sprites, raster IRQ and
    screen off, VIC bank 0, $01 = $35;
  - never a write to the stub ($0100-$01df), to the RAM under the I/O ($d000-$dfff) or into
    the atlas.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cpu_test import C64, BankedRAM, symbols, verify_atlas  # noqa: E402

FRAME = 63 * 312                                 # PAL cycles per frame
ROOT = Path(__file__).resolve().parent.parent


class SidRAM(BankedRAM):
    """RAM, I/O and two SIDs, or one SID that $d420-$d43f mirrors (mirror=True). Voice 3's
    oscillator ($d41b) moves unless the test bit holds it. Watches for forbidden writes."""
    def __init__(self, mirror, noise=False):
        super().__init__()
        self.mirror = mirror
        self.noise = noise                       # $d41b gives bus noise (an emulator without sound)
        self.osc = 0
        self.under_io = set()
        self.atlas = frozenset()
        self.atlas_writes = set()

    def _io(self):
        return self.raw[1] & 7 in (5, 6, 7)

    def __getitem__(self, address):
        if not isinstance(address, slice) and 0xd000 <= address < 0xe000 and self._io():
            if self.mirror and 0xd420 <= address < 0xd440:
                address -= 0x20
            if address == 0xd41b and (self.noise or not self.io[0x412] & 8):
                self.osc = (self.osc + 37) & 255
                return self.osc
        return super().__getitem__(address)

    def __setitem__(self, address, value):
        if not isinstance(address, slice):
            assert not 0x0100 <= address < 0x01e0, f'write to the stub at ${address:04x}'
            if 0xd000 <= address < 0xe000:
                if not self._io():
                    self.under_io.add(address)
                elif self.mirror and 0xd420 <= address < 0xd440:
                    address -= 0x20
            elif address in self.atlas:
                self.atlas_writes.add(address)
        super().__setitem__(address, value)


def boot(prg, labels, mirror, noise=False):
    c64 = C64({})
    c64.cpu.memory = c64.mem = SidRAM(mirror, noise)
    c64.load(prg)
    m = c64.mem
    m.raw[1] = 0x35
    m.raw[0x0100] = 0x00                         # TM_RET (never run here)
    m.io[0xc01] = 0xff                           # CIA 1: no key down
    m.atlas = frozenset(atlas_bytes(m, labels))
    c64.cpu.pc, c64.cpu.sp = 0x0801, 0xff
    c64.run(labels['main'], 3000000)
    return c64


def atlas_bytes(m, labels):
    lo, hi = labels['art_lo'], labels['art_hi']
    for pose in range(hi - lo):
        at = m.raw[lo + pose] | m.raw[hi + pose] << 8
        start = at
        while m.raw[at] != 255:
            assert m.raw[at] & 3 < 4 and m.raw[at + 1] > 0, (pose, hex(at))
            at += 2 + 2 * m.raw[at + 1]
        assert at - start + 1 <= 512, pose
        yield from range(start, at + 1)


class Raster:
    """The real program, with a VIC raster IRQ at the start of every PAL frame."""
    def __init__(self, c64):
        self.c64 = c64
        self.next = c64.cpu.processorCycles + FRAME
        self.pending = False
        self.frame = 0
        self.ticks = []                          # the SID registers as each IRQ begins

    def run(self, frames, stop=(), on_frame=None):
        cpu, m = self.c64.cpu, self.c64.mem
        end = cpu.processorCycles + frames * FRAME
        while cpu.processorCycles < end:
            if cpu.pc in stop:
                return cpu.pc
            if cpu.processorCycles >= self.next:
                self.next += FRAME
                self.frame += 1
                if on_frame:
                    on_frame(self.frame)
                if m.io[0x01a] & 1:
                    self.pending = True
                    m.io[0x019] |= 0x81
            if self.pending and not cpu.p & cpu.INTERRUPT:
                self.pending = False
                self.ticks.append(self.c64.sids())
                cpu.irq()
            cpu.step()
        return None


def direct(c64, labels, ticks):
    """play_audio once a tick, as the IRQ calls it; the registers after each tick."""
    out = []
    for _ in range(ticks):
        c64.call(labels['play_audio'])
        out.append(c64.sids())
    return out


def returned(c64, why):
    m = c64.mem
    assert c64.cpu.pc == 0x0100, why
    assert m.raw[1] == 0x35, why
    assert m.io[0x418] == 0 and m.io[0x011] == 0x0b and m.io[0x015] == 0, why
    assert m.io[0x01a] == 0 and m.io[0xd00] & 3 == 3 and m.io[0x018] == 0x15, why


def check(prg_path, sym_path, track):
    reference = json.loads(Path(__file__).with_name('sid_reference.json').read_text())
    song = json.loads((ROOT / 'music' / 'tracks.json').read_text())[track - 1]
    fixture = reference[song['slug']]
    s = symbols(sym_path)
    prg = prg_path.read_bytes()

    # The atlas, pose by pose.
    c64 = boot(prg, s, False)
    m = c64.mem
    assert m[s['mono']] == 0 and m[s['current']] == track - 1
    assert m[s['view']] == 1 and m[s['gfx_ready']] == 1 and m[s['autoplay']] == 1
    verify_atlas(c64, s)

    # No usable readback of $d41b: two SIDs are assumed.
    assert boot(prg, s, True, noise=True).mem[s['mono']] == 0, 'noise on $d41b'

    # The direct run: two SIDs against the PSID, one SID against SID 1 of two.
    runs = {}
    loop = fixture['loop']['frames']
    for mirror in (False, True):
        c64 = boot(prg, s, mirror)
        m = c64.mem
        assert m[s['mono']] == int(mirror), 'second SID detection'
        direct(c64, s, 2)                            # two warm-up ticks with the envelopes at 0
        runs[mirror] = direct(c64, s, loop)
        assert m[s['autoplay_due']] == 1 and m[s['bar']] == 3, 'the end of the track is seen'
        assert not m.under_io and not m.atlas_writes, (sorted(m.under_io)[:4], sorted(m.atlas_writes)[:4])
    digest = hashlib.sha256()
    for tick, registers in enumerate(runs[False]):
        digest.update(bytes(registers))
        if tick + 1 == fixture['frames']:
            assert digest.hexdigest() == fixture['sha256'], 'four bars against the PSID'
    assert digest.hexdigest() == fixture['loop']['sha256'], 'the whole loop against the PSID'
    assert [r[:25] for r in runs[True]] == [r[:25] for r in runs[False]], 'SID 1 alone as with two'
    print(f'{song["title"]}: {loop} ticks match the PSID on two SIDs; on one SID, SID 1 plays the same.')

    # The real main loop and its raster IRQ, V and H, then on to the end of the track.
    c64 = boot(prg, s, False)
    m = c64.mem
    raster = Raster(c64)
    keys = {20: 0x7f, 24: 0xff, 60: 0xdf, 64: 0xff}       # V, release, H, release

    def press(frame):
        if frame in keys:
            m.io[0xc01] = keys[frame]
    flips, scene, wiped = 0, m[s['scene']], False
    for _ in range(3 * song['bar_ticks']):
        page = m[s['back_page']]
        assert raster.run(1, stop=(0x0100,), on_frame=press) is None
        flips += m[s['back_page']] != page
        wiped |= bool(m[s['cached_wipe']])
    assert m[s['scene']] == (scene + 1) % s['NUM_SCENES'] and wiped, 'V: the next scene, with the wipe'
    assert m[s['overlay']] == 1, 'H: the HUD'
    assert flips > song['bar_ticks'] // 2, f'only {flips} flips'
    assert m.io[0x015] == 0x3f, 'sprites'
    front = 0x4800 + (4 ^ m[s['back_page']]) * 256
    assert any(118 <= c < 192 or c >= 236 for c in m[front:front + 1000]), 'mesh on the screen'
    played = raster.ticks[3:]                        # (the first IRQ starts the clock; two warm-ups)
    assert played == runs[False][:len(played)], 'the IRQ plays as the direct run'
    print(f'Main loop: {len(raster.ticks)} raster IRQs, {flips} flips, V and H; the IRQ plays tick for tick.')
    assert raster.run(2, stop=(s['main'],)) == s['main']      # (a clean point of the loop)
    while not m[s['autoplay_due']]:
        c64.call(s['play_audio'])
    c64.cpu.pc, c64.cpu.sp = s['main'], 0xff
    assert raster.run(3, stop=(0x0100,)) == 0x0100, 'no return at the end of the track'
    returned(c64, 'end of the track')
    assert not m.under_io and not m.atlas_writes

    # SPACE ends the chapter at once.
    c64 = boot(prg, s, True)
    raster = Raster(c64)
    raster.run(30)
    c64.mem.io[0xc01] = 0xef
    assert raster.run(3, stop=(0x0100,)) == 0x0100, 'SPACE'
    returned(c64, 'SPACE')
    print(f'Returns to $0100 after bar {song["bars"]} and on SPACE; the stub, the RAM under the '
          'I/O and the atlas are never written.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prg', type=Path)
    parser.add_argument('symbols', type=Path)
    parser.add_argument('--track', type=int, default=14)
    args = parser.parse_args()
    check(args.prg, args.symbols, args.track)
