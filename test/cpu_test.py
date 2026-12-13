"""Exercise the 6510 loader and compare its registers with the original PSIDs."""

import argparse
import hashlib
import json
import re
import struct
from pathlib import Path

from py65.devices.mpu6502 import MPU


def symbols(path):
    return {key: int(value, 16) for key, value in
            re.findall(r'^\s*([\w.]+)\s*=\s*\$([0-9a-f]+)', path.read_text(), re.M)}


class BankedRAM:
    """Keep RAM under I/O separate from the emulated SID registers."""
    def __init__(self):
        self.raw = [0] * 65536
        self.io = [0] * 4096

    def __getitem__(self, address):
        if isinstance(address, slice):
            return [self[i] for i in range(*address.indices(65536))]
        if 0xd000 <= address < 0xe000 and self.raw[1] & 7 in (5, 6, 7):
            return self.io[address - 0xd000]
        return self.raw[address]

    def __setitem__(self, address, value):
        if isinstance(address, slice):
            for i, v in zip(range(*address.indices(65536)), value, strict=True):
                self[i] = v
        elif 0xd000 <= address < 0xe000 and self.raw[1] & 7 in (5, 6, 7):
            self.io[address - 0xd000] = value
        else:
            self.raw[address] = value


class C64:
    def __init__(self, files=None):
        self.cpu = MPU(memory=BankedRAM() if files is not None else None)
        self.mem = self.cpu.memory
        self.files = files
        self.name = ''

    def load(self, binary):
        addr, = struct.unpack_from('<H', binary)
        self.mem[addr:addr+len(binary)-2] = binary[2:]

    def run(self, stop, max_cycles):
        before = self.cpu.processorCycles
        while self.cpu.pc != stop:
            if self.files is not None and self.cpu.pc in (0xffbd, 0xffba, 0xffd5):
                if self.cpu.pc == 0xffbd:
                    start = self.cpu.x | self.cpu.y << 8
                    self.name = bytes(self.mem[start:start+self.cpu.a]).decode()
                if self.cpu.pc == 0xffd5:
                    image = self.files.get(self.name)
                    if image is None:
                        self.cpu.p |= 1
                    else:
                        self.load(image)
                        self.cpu.p &= 254
                self.cpu.pc = self.cpu.stPopWord() + 1
                self.cpu.processorCycles += 6
            else:
                self.cpu.step()
            if self.cpu.processorCycles - before > max_cycles:
                raise RuntimeError(f'Runaway at ${self.cpu.pc:04x}')
        return self.cpu.processorCycles - before

    def call(self, address, max_cycles=350000):
        self.cpu.pc, self.cpu.sp = address, 255
        self.cpu.stPushWord(0xfffe)
        return self.run(0xffff, max_cycles)

    def sids(self):
        return self.mem[0xd400:0xd419] + self.mem[0xd420:0xd439]


def verify(prg, labels, songs, albums):
    reference = json.loads(Path(__file__).with_name('sid_reference.json').read_text())
    info = json.loads((songs/'tracks.json').read_text())
    s = symbols(labels)
    data = {f'T{i:02}': (songs/f't{i:02}.prg').read_bytes() for i in range(1, 15)}
    data.update({file.stem.upper(): file.read_bytes()
                 for file in songs.parent.joinpath('generated').glob('g[0-9][0-9].prg')})
    c64 = C64(data)
    c64.load(prg.read_bytes())
    c64.cpu.pc = 0x080d
    c64.run(s['main'], 1600000)
    assert c64.mem[s['gfx_ready']] == 1
    c64.mem[1] = 0x34
    for key, stream in data.items():
        if key.startswith('G'):
            address, length = struct.unpack_from('<HH', stream, 2)
            assert bytes(c64.mem[address:address+length]) == stream[6:], key
    c64.mem[1] = 0x36
    peak = 0
    for i, song in enumerate(info):
        c64.mem[s['selected']] = i
        c64.call(s['launch'])
        assert c64.mem[s['current']] == i
        ptr = 2
        stream = data[f'T{i+1:02}']
        for _ in range(2):
            addr, length = struct.unpack_from('<HH', stream, ptr)
            ptr += 4
            got = bytes(c64.mem[addr:addr+length])
            wanted = stream[ptr:ptr+length]
            assert got == wanted, (i, hex(addr), [(j,a,b) for j,(a,b) in enumerate(zip(got,wanted)) if a!=b][:10])
            ptr += length
        ref = None
        if albums:
            (sid,) = albums[i >= 8].glob('*_' + song['slug'] + '.sid')
            ref = C64()
            ref.load(sid.read_bytes()[0x7c:])
            ref.call(0x1000)
        digest = hashlib.sha256()
        frames = 4 * song['bar_ticks']
        frame_peak = 0
        outgoing = None
        transition_started = 0
        transition_frames = 0
        last_clip = 0
        m = c64.mem
        for tick in range(frames):
            if m[s['flip_pending']]:
                m[s['back_page']] ^= 4
                m[s['flip_pending']] = 0
            cycles = c64.call(0x1103) + c64.call(0x3003)
            registers = c64.sids()
            if ref is not None:
                ref.call(0x1003)
                assert registers == ref.sids(), (i, tick)
            digest.update(bytes(registers))
            cycles += c64.call(s['observe'])
            if tick == song['bar_ticks'] // 2:
                assert m[s['last_row']] != 0
                old = m[s['scene']]
                cycles += c64.call(s['queue_scene'])
                assert m[s['scene']] == old
                assert m[s['requested_scene']] == (old+1)%s['NUM_SCENES']
            if tick == song['bar_ticks'] + 10:
                m[s['overlay']] = 1
            if m[s['wipe_clone']]:
                assert m[s['last_row']] == 0
                assert m[s['bar']] == 1
                transition_started += 1
                front = 0x4800 + (4 ^ m[s['back_page']]) * 256
                outgoing = bytes(m[front:front+1000])
                m[s['wipe_clone']] = 0
                m[s['render_stage']] = 0
                cycles += c64.call(s['clone_front'])
                assert bytes(m[0x4800:0x4be8]) == bytes(m[0x4c00:0x4fe8])
            elif m[s['render_stage']] == 0:
                cycles += c64.call(s['prepare_art'])
                if m[s['cached_wipe']]:
                    m[s['render_stage']] = 1
                else:
                    cycles += c64.call(s['clear_art'])
                    m[s['render_stage']] = 2
            elif m[s['render_stage']] == 1:
                cycles += c64.call(s['clear_art'])
                m[s['render_stage']] = 2
            else:
                cycles += c64.call(s['art'])
                m[s['render_stage']] = 0
                cutoff = m[s['cached_wipe']]
                if cutoff:
                    assert cutoff >= last_clip
                    last_clip = cutoff
                    transition_frames += 1
                    if not m[s['overlay']]:
                        back = 0x4800 + m[s['back_page']] * 256
                        for cell in range(1000):
                            if cell//40 + cell%40 > cutoff:
                                assert m[back+cell] == outgoing[cell], (i, tick, cell)
            if c64.mem[s['bank0_sp_pp']] == 0 or c64.mem[s['bank1_sp_pp']] == 0:
                assert c64.mem[s['kick']] == s['KICK_TAIL']
            frame_peak = max(frame_peak, cycles)
        fixture = reference[song['slug']]
        assert fixture['frames'] == frames and fixture['sha256'] == digest.hexdigest()
        assert transition_started == 1 and transition_frames >= 15
        assert c64.mem[s['wipe_active']] == 0
        assert c64.mem[s['bar']] == 3
        front = 0x4800 + (4 ^ m[s['back_page']]) * 256
        assert any(118 <= c < 192 or c >= 236 for c in m[front:front+1000])
        if 'encore' in fixture:
            total = fixture['encore']['frames']
            assert total == (song['bars'] + 4) * song['bar_ticks']
            c64.mem[s['view']] = 0
            for _ in range(frames, total):
                c64.call(0x1103)
                c64.call(0x3003)
                digest.update(bytes(c64.sids()))
                c64.call(s['observe'])
            assert digest.hexdigest() == fixture['encore']['sha256']
            assert c64.mem[s['bar']] == 3 and c64.mem[s['last_row']] == 15
            frames = total
        peak = max(peak, frame_peak)
        print(f'{i+1:02} {song["title"]:22} {frames} matching ticks, {transition_frames:2} wipe frames, {frame_peak:5} cycles peak', flush=True)
    assert peak < 17800, f'Frame budget exceeded: {peak}'
    print(f'All 14 match; peak {peak} cycles before VIC stalls and the KERNAL IRQ.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('prg', type=Path)
    p.add_argument('sym', type=Path)
    p.add_argument('songs', type=Path)
    p.add_argument('--albums', type=Path, nargs=2)
    opts = p.parse_args()
    verify(opts.prg, opts.sym, opts.songs, opts.albums)
