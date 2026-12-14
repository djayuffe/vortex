"""Verify the 6510 loader, envelope attacks, raster budget and published frames."""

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
        self.watch = {}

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
                observer = self.watch.get(self.cpu.pc)
                if observer is not None:
                    observer()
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


def verify_atlas(c64, labels):
    """Compare all prepared poses at all three palette levels with the atlas."""
    m = c64.mem
    lo, hi = (labels[name] for name in ('art_lo', 'art_hi'))
    scene_count = labels['NUM_SCENES']
    pose_count = hi - lo
    assert pose_count % scene_count == 0
    poses_per_scene = pose_count // scene_count
    for pose in range(pose_count):
        address = m[lo + pose] | m[hi + pose] << 8
        scene = pose // poses_per_scene
        palette = labels['palette'] + scene * 24
        m[labels['cached_art']:labels['cached_art'] + 2] = [address & 255, address >> 8]
        m[labels['cached_scene']] = scene
        image = bytearray([32] * 1000)
        shaded = {}
        cursor = address
        while m.raw[cursor] != 255:
            group, count = m.raw[cursor:cursor + 2]
            cursor += 2
            page = (group & 3) * 256
            for index in range(count):
                cell = page + m.raw[cursor + index]
                image[cell] = m.raw[cursor + count + index]
                shaded[cell] = group >> 2
            cursor += 2 * count
        assert shaded
        for level, kick in enumerate((0, 4, 8)):
            m[labels['kick']] = kick
            c64.call(labels['clear_art'])
            c64.call(labels['art'])
            c64.call(labels['publish_frame'])
            front = 0x4800 + (4 ^ m[labels['back_page']]) * 256
            assert bytes(m[front:front + 1000]) == image, (scene, pose, level)
            for cell, shade in shaded.items():
                assert m[0xd800 + cell] & 15 == m[palette + 8 * level + shade], (scene, pose, cell)
    print(f'All {pose_count} native atlas poses match at three lighting levels.', flush=True)


def verify(prg, labels, songs, sids):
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
    verify_atlas(c64, s)
    attacks = [0, 0]
    legato_notes = [0, 0]
    zero_ticks = [0] * 6

    def age_envelopes(registers):
        for chip in range(2):
            for voice in range(3):
                base = chip * 25 + 7 * voice
                at = chip * 3 + voice
                gate, ad, sr = registers[base + 4:base + 7]
                zero_ticks[at] = zero_ticks[at] + 1 if not (gate & 1 or ad or sr) else 0

    def watch_attack(chip):
        reg_start = (0xd400, 0xd420)[chip]
        notes = s[f'bank{chip}_sp_pn1']
        legato = s[f'bank{chip}_sp_pl1']

        def check():
            voice = c64.cpu.x
            if c64.mem[notes + voice] >= 0x60:
                return
            if c64.mem[legato + voice]:
                legato_notes[chip] += 1
                return
            control = reg_start + 7 * voice + 4
            assert c64.mem[control] & 1 == 0, (chip, voice, 'gate already on')
            assert c64.mem[control + 1:control + 3] == [0, 0], (chip, voice, 'unprepared envelope')
            assert zero_ticks[chip * 3 + voice] >= 2, (chip, voice, 'short hard restart')
            attacks[chip] += 1

        return check

    c64.watch = {s[f'bank{chip}_sp_play']: watch_attack(chip) for chip in range(2)}
    peak = 0
    checks_total = 0
    attacks_total = 0
    legato_total = 0
    for i, song in enumerate(info):
        attacks[:] = [0, 0]
        legato_notes[:] = [0, 0]
        zero_ticks[:] = [0] * 6
        c64.mem[s['selected']] = i
        c64.call(s['launch'])
        assert c64.mem[s['current']] == i
        for _ in range(2):
            c64.call(s['play_audio'])
            age_envelopes(c64.sids())
        assert c64.mem[s['bank0_sp_ticks']] == c64.mem[s['bank1_sp_ticks']] == 0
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
        if sids:
            (sid,) = sids.glob('*_' + song['slug'] + '.sid')
            ref = C64()
            ref.load(sid.read_bytes()[0x7c:])
            ref.call(0x1000)
            for _ in range(2):
                ref.call(0x1003)
                assert ref.sids() == [0] * 50
        digest = hashlib.sha256()
        frames = 4 * song['bar_ticks']
        frame_peak = 0
        outgoing = None
        transition_started = 0
        transition_frames = 0
        last_clip = 0
        m = c64.mem
        for tick in range(frames):
            cycles = c64.call(s['play_audio']) + c64.call(s['animate_sparks'])
            published = m[s['flip_pending']]
            if published:
                cycles += c64.call(s['publish_frame'])
                assert [c & 15 for c in m[0xd800:0xdbe8]] == [c & 15 for c in m[0x6000:0x63e8]]
            color_front = m[0xd800:0xdbe8]
            registers = c64.sids()
            age_envelopes(registers)
            if ref is not None:
                ref.call(0x1003)
                assert registers == ref.sids(), (i, tick)
            digest.update(bytes(registers))
            if tick == song['bar_ticks'] // 2:
                assert m[s['last_row']] != 0
                old = m[s['scene']]
                cycles += c64.call(s['queue_scene'])
                assert m[s['scene']] == old
                assert m[s['requested_scene']] == (old+1)%s['NUM_SCENES']
            if tick == song['bar_ticks'] + 10:
                m[s['overlay']] = 1
            if m[s['wipe_clone']] and published:
                continue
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
                m[s['render_stage']] = 1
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
                    if not m[s['visible_overlay']]:
                        back = 0x4800 + m[s['back_page']] * 256
                        for cell in range(1000):
                            if cell//40 + cell%40 > cutoff:
                                assert m[back+cell] == outgoing[cell], (i, tick, cell)
            if c64.mem[s['bank0_sp_pp']] == 0 or c64.mem[s['bank1_sp_pp']] == 0:
                assert c64.mem[s['kick']] == s['KICK_TAIL']
            assert m[0xd800:0xdbe8] == color_front, (i, tick, 'color RAM changed during draw')
            frame_peak = max(frame_peak, cycles)
        fixture = reference[song['slug']]
        assert fixture['frames'] == frames and fixture['sha256'] == digest.hexdigest()
        assert transition_started == 1 and transition_frames >= 15
        assert c64.mem[s['wipe_active']] == 0
        assert c64.mem[s['bar']] == 3
        front = 0x4800 + (4 ^ m[s['back_page']]) * 256
        assert any(118 <= c < 192 or c >= 236 for c in m[front:front+1000])
        loop = fixture['loop']
        total = loop['frames']
        assert total == (song['bars'] + 4) * song['bar_ticks']
        c64.mem[s['view']] = 0
        for tick in range(frames, total):
            c64.call(s['play_audio'])
            registers = c64.sids()
            age_envelopes(registers)
            digest.update(bytes(registers))
            assert m[s['bank0_sp_rp']] == m[s['bank1_sp_rp']], (i, tick, 'SID row mismatch')
            assert m[s['bank0_sp_rt']] == m[s['bank1_sp_rt']], (i, tick, 'SID tempo mismatch')
            if ref is not None:
                ref.call(0x1003)
                assert registers == ref.sids(), (i, tick)
        assert digest.hexdigest() == loop['sha256'], song['slug']
        assert sum(attacks) == fixture['attacks']['attacks'] and all(attacks), song['slug']
        assert sum(legato_notes) == fixture['attacks']['legato'], song['slug']
        attacks_total += sum(attacks)
        legato_total += sum(legato_notes)
        assert m[s['bar']] == 3 and m[s['last_row']] == 15
        for hold in (1, 0):
            before = [m[s[f'bank{sid}_sp_ticks']] for sid in range(2)]
            m[s['paused']] = hold
            for level in (range(3, -1, -1) if hold else range(1, 5)):
                c64.call(s['play_audio'])
                age_envelopes(c64.sids())
                assert m[s['audio_level']] == level
                for sid, register in enumerate((0xd418, 0xd438)):
                    assert m[register] & 0xf0 == m[s[f'bank{sid}_sp_fm']]
                    if hold and level == 0:
                        assert m[register] & 15 == 0
            after = [m[s[f'bank{sid}_sp_ticks']] for sid in range(2)]
            assert after == [(tick + (0 if hold else 4)) % 256 for tick in before]
        frames = total
        checks_total += frames
        peak = max(peak, frame_peak)
        print(f'{i+1:02} {song["title"]:22} {frames} matching ticks, {transition_frames:2} wipe frames, {frame_peak:5} cycles peak', flush=True)
    c64.watch.clear()
    m[s['view']] = 1
    c64.cpu.a = ord('1')
    c64.call(s['keys'])
    assert m[s['requested_scene']] == 0
    c64.cpu.a = ord('T')
    c64.call(s['keys'])
    assert m[s['autoplay']] == 1
    c64.cpu.a = ord('>')
    c64.call(s['keys'])
    assert m[s['current']] == m[s['selected']] == 0

    # A direct scene choice near an eight-bar boundary gets its own full run.
    m[s['autoplay']] = 0
    m[s['scene']] = 3
    m[s['bar']] = 6
    m[s['scene_age']] = 6
    m[s['requested_scene']] = 2
    m[s['bank0_sp_rp']] = 0
    m[s['last_row']] = 15
    c64.call(s['observe'])
    assert m[s['bar']] == 7 and m[s['scene']] == 2 and m[s['scene_age']] == 0
    m[s['last_row']] = 15
    c64.call(s['observe'])
    assert m[s['bar']] == 8 and m[s['scene']] == 2 and m[s['scene_age']] == 1

    c64.cpu.a = ord('M')
    c64.call(s['keys'])
    assert m[s['view']] == 0

    # Boot can still play music when an atlas asset is missing, and R
    # reloads the full atlas after the correct disk becomes available.
    art_piece = data.pop('G00')
    m[s['gfx_ready']] = 0
    c64.call(s['load_graphics'])
    assert m[s['gfx_fault']] == 1
    data['G00'] = art_piece
    c64.cpu.a = ord('R')
    c64.call(s['keys'], max_cycles=1000000)
    assert m[s['gfx_ready']] == 1 and m[s['gfx_fault']] == 0

    assert peak < 17800, f'Frame budget exceeded: {peak}'
    print(f'All 14 match across {checks_total:,} music ticks and {attacks_total:,} clean fresh attacks.')
    print(f'{legato_total:,} legato events preserved.')
    print(f'Peak {peak:,} CPU cycles before VIC stalls and the KERNAL IRQ.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('prg', type=Path)
    p.add_argument('sym', type=Path)
    p.add_argument('songs', type=Path)
    p.add_argument('--sids', type=Path, help='also compare against the exported standalone PSIDs')
    opts = p.parse_args()
    verify(opts.prg, opts.sym, opts.songs, opts.sids)
