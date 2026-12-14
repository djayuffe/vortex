"""Boot the actual D64, drive the KERNAL keyboard buffer, and inspect the VIC-II."""

import argparse
import json
import os
import re
import socket
import struct
import subprocess
import time
import zlib
from pathlib import Path

PORT = 16732
COLORS = [(0,0,0),(255,255,255),(104,55,43),(112,164,178),
          (111,61,134),(88,141,67),(53,40,121),(184,199,111),
          (111,79,37),(67,57,0),(154,103,89),(68,68,68),
          (108,108,108),(154,210,132),(108,94,181),(149,149,149)]
HERE = Path(__file__).resolve().parent


class Monitor:
    def __init__(self, port):
        for _ in range(120):
            try:
                self.socket = socket.create_connection(('127.0.0.1', port), timeout=3)
                break
            except OSError:
                time.sleep(.15)
        else:
            raise RuntimeError('VICE monitor did not start')
        self.rid = 0

    def recv(self, size):
        data = bytearray()
        while len(data) < size:
            chunk = self.socket.recv(size - len(data))
            if not chunk:
                raise EOFError('VICE monitor disconnected')
            data.extend(chunk)
        return data

    def cmd(self, opcode, payload=b''):
        self.rid += 1
        self.socket.sendall(struct.pack('<BBIIB', 2, 2, len(payload), self.rid, opcode) + payload)
        while True:
            magic, version, length, op, error, rid = struct.unpack('<BBIBBI', self.recv(12))
            assert (magic, version) == (2, 2)
            result = self.recv(length)
            if rid == self.rid:
                if error:
                    raise RuntimeError(f'Monitor {opcode:02x} returned {error:02x}')
                return result

    def mem(self, a, b=None):
        b = a if b is None else b
        return self.cmd(1, struct.pack('<BHHBH', 0, a, b, 0, 0))[2:]

    def write(self, addr, data):
        self.cmd(2, struct.pack('<BHHBH', 0, addr, addr + len(data) - 1, 0, 0) + data)

    def key(self, key):
        self.cmd(0x72, bytes([len(key)]) + key)
        self.resume()

    def resume(self):
        self.cmd(0xAA)

    def capture(self, path):
        result = self.cmd(0x84, bytes([1, 0]))
        fields = struct.unpack('<IHHHHHHB', result[:17])
        offset, width, height, x, y, w, h, depth = fields
        assert depth == 8, fields
        raster = result[4 + offset:]
        assert len(raster) >= width * (y + h), fields
        rows = []
        for i in range(y - 8, y + h + 8):
            row = raster[i*width+x-8:i*width+x+w+8]
            expanded = b''.join(bytes(COLORS[c & 15]) * 2 for c in row)
            rows.extend((b'\0' + expanded, b'\0' + expanded))

        def chunk(kind, payload):
            return (struct.pack('>I', len(payload)) + kind + payload
                    + struct.pack('>I', zlib.crc32(kind + payload)))

        hdr = struct.pack('>IIBBBBB', 2*(w + 16), 2*(h + 16), 8, 2, 0, 0, 0)
        path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', hdr)
                         + chunk(b'IDAT', zlib.compress(b''.join(rows))) + chunk(b'IEND', b''))


def read_symbols(path):
    table = re.findall(r'^\s*([\w.]+)\s*=\s*\$([0-9a-f]+)', path.read_text(), re.M)
    return {name: int(value, 16) for name, value in table}


def text(data):
    return ''.join(chr((x & 127) + 64) if 1 <= (x & 127) <= 26 else chr(x & 127) for x in data)


def atlas_images(source, symbols, monitor):
    atlas = bytearray(65536)
    for piece in source.joinpath('generated').glob('g[0-9][0-9].prg'):
        file = piece.read_bytes()
        address, size = struct.unpack_from('<HH', file, 2)
        atlas[address:address + size] = file[6:]
    count = symbols['art_hi'] - symbols['art_lo']
    lo = monitor.mem(symbols['art_lo'], symbols['art_lo'] + count - 1)
    hi = monitor.mem(symbols['art_hi'], symbols['art_hi'] + count - 1)
    pictures = []
    for low, high in zip(lo, hi, strict=True):
        cursor = low | high << 8
        screen = bytearray([32] * 1000)
        while atlas[cursor] != 255:
            group, cells = atlas[cursor:cursor + 2]
            cursor += 2
            for index in range(cells):
                position = (group & 3) * 256 + atlas[cursor + index]
                screen[position] = atlas[cursor + cells + index]
            cursor += 2 * cells
        pictures.append(bytes(screen))
    frames_per_scene = count // symbols['NUM_SCENES']
    return [set(pictures[first:first + frames_per_scene])
            for first in range(0, count, frames_per_scene)]


def run(disk, output, vice, true_drive, source, sym):
    port = PORT + int(true_drive)
    output.mkdir(parents=True, exist_ok=True)
    symbols = read_symbols(sym)
    tracks = json.loads((source / 'music/tracks.json').read_text())
    cmd = [vice, '-console', '-default', ('-warp' if true_drive else '+warp'), '-sound', '-sounddev', 'wav',
           '-soundarg', str(output/'sound.wav'), '-soundoutput', '2', '-sidenginemodel', '257',
           '-sidextra', '1', '-sid2address', '54304', '-drive8type', '1541',
           ('-drive8truedrive' if true_drive else '+drive8truedrive'),
           ('+virtualdev8' if true_drive else '-virtualdev8'),
           '+autostart-warp', '+autostart-handle-tde',
           '-binarymonitor', '-binarymonitoraddress', f'ip4://127.0.0.1:{port}',
           '-autostart', str(disk)]
    env = dict(os.environ, XDG_STATE_HOME=str(output))
    with (output / 'vice.log').open('w') as log:
        emulator = subprocess.Popen(cmd, stdout=log, stderr=log, env=env)
        try:
            monitor = Monitor(port)
            v = lambda name: monitor.mem(symbols[name])[0]
            ticks_address = symbols['bank0_sp_ticks']
            ticks = lambda: int.from_bytes(monitor.mem(ticks_address, ticks_address+2), 'little')

            def wait(predicate, label, limit=12):
                end = time.monotonic() + limit
                while time.monotonic() < end:
                    if predicate():
                        return
                    monitor.resume()
                    time.sleep(.075)
                print('State', {key: v(key) for key in
                      ('current', 'view', 'selected', 'bar', 'paused', 'drive')}, 'ticks', ticks(), flush=True)
                print('Screen', *(row(i) for i in (0, 2, 3, 4, 20, 21, 24)), sep=' | ', flush=True)
                monitor.capture(output / 'failure.png')
                raise RuntimeError(f'Timeout: {label}')

            def row(number):
                at = 0x4800 + number * 40
                return text(monitor.mem(at, at+39)).strip()

            def play_key(index):
                monitor.key(bytes([65 + index]))
                wait(lambda: v('current') == index and v('view') == 1 and ticks() >= 16,
                     f'track {index+1} started')
                # These immutable score tables must match the disk asset after patch and load.
                score = (source / 'music' / f't{index+1:02}.prg').read_bytes()
                ptr = 2
                for _ in range(2):
                    addr, size = struct.unpack_from('<HH', score, ptr)
                    ptr += 4
                    got = monitor.mem(addr, addr+size-1)
                    wanted = score[ptr:ptr+size]
                    if got != wanted:
                        diff = [(f'{addr+i:04x}', a, b) for i, (a, b) in enumerate(zip(got, wanted)) if a != b]
                        monitor.capture(output / 'score-failure.png')
                        print('Score', index, hex(addr), size, len(got), diff[:30], flush=True)
                        print('First source bytes from loader:', monitor.mem(0x6000,0x601f).hex(), score[2:34].hex(), flush=True)
                        raise AssertionError('score mismatch')
                    ptr += size
                print('Played', tracks[index]['title'], flush=True)

            wait(lambda: 'TRACK' in row(4) and v('gfx_ready') == 1 and monitor.mem(0x48ca)[0] == 115,
                 'menu and graphics boot', limit=110 if true_drive else 55)
            assert v('mono') == 0, 'the second SID at $D420 was not found'
            monitor.resume()
            time.sleep(.15)
            monitor.capture(output / 'menu.png')
            if true_drive:
                play_key(13)
                print('Boot and track load passed with true 1541 emulation.', flush=True)
                monitor.cmd(0xBB)
                return
            pictures = atlas_images(source, symbols, monitor)
            assert len(pictures) == symbols['NUM_SCENES'] and all(pictures)

            def visible_picture():
                address = 0x4800 + (4 ^ v('back_page')) * 256
                return bytes(monitor.mem(address, address + 999))

            if v('selected') != 0:
                raise AssertionError('first track must be selected on boot')
            monitor.key(b'\x11')
            wait(lambda: v('selected') == 1, 'cursor down')
            monitor.key(b'\x91')
            wait(lambda: v('selected') == 0, 'cursor up')
            monitor.key(b'\x91')
            wait(lambda: v('selected') == 13, 'cursor wrap')
            monitor.key(b'\r')
            wait(lambda: v('current') == 13 and v('view') == 1 and ticks() >= 16,
                 'Return loads highlighted track')
            monitor.key(b'>')
            wait(lambda: v('current') == 0 and v('view') == 1 and ticks() >= 16,
                 'next wraps to first track')
            monitor.key(b'<')
            wait(lambda: v('current') == 13 and v('view') == 1 and ticks() >= 16,
                 'previous wraps to last track')

            for index in range(14):
                monitor.key(b'M')
                wait(lambda: v('view') == 0 and 'TRACK' in row(4), 'return to list')
                play_key(index)

            monitor.key(b' ')
            wait(lambda: v('paused') == 1, 'pause')
            frozen = ticks()
            monitor.resume()
            time.sleep(.15)
            assert ticks() == frozen
            monitor.key(b' ')
            wait(lambda: v('paused') == 0 and ticks() > frozen, 'resume')
            before = ticks()
            clock_before = v('frame_clock')
            monitor.key(b'M')
            wait(lambda: v('view') == 0 and ticks() >= before + 6, 'menu while playing')
            clock_delta = (v('frame_clock') - clock_before) & 255
            assert abs(ticks() - before - clock_delta) <= 1, 'music lost PAL frames during menu redraw'
            monitor.key(b'\r')
            wait(lambda: v('view') == 1 and ticks() > before, 'rejoin current track')
            assert v('current') == 13

            wait(lambda: v('last_row') >= 4 and v('wipe_active') == 0, 'stable art before tests')
            assert v('overlay') == 0
            monitor.resume()
            time.sleep(.13)
            monitor.capture(output/'fullscreen.png')
            assert monitor.mem(0x4bf8, 0x4bfd) == bytes([16, 16, 16, 17, 17, 17])
            spark_phase = v('spark_phase')
            wait(lambda: v('spark_phase') != spark_phase, 'VIC-II particles follow the music')
            monitor.key(b'H')
            wait(lambda: v('overlay') == 1, 'HUD toggle on')
            monitor.resume()
            time.sleep(.16)
            monitor.capture(output/'hud.png')
            monitor.key(b'H')
            wait(lambda: v('overlay') == 0, 'HUD toggle off')

            for target in range(symbols['NUM_SCENES'] - 1, -1, -1):
                wait(lambda: 5 <= v('last_row') <= 11 and v('wipe_active') == 0,
                     'stable row in middle of bar', limit=5)
                scene = v('scene')
                if target == scene:
                    monitor.key(b'V')
                    alternate = (scene+1) % symbols['NUM_SCENES']
                    wait(lambda: v('scene') == alternate and v('wipe_active') == 0,
                         'advance scene with V', limit=8)
                    wait(lambda: 5 <= v('last_row') <= 11, 'stable row after V', limit=5)
                    scene = alternate
                monitor.key(bytes([49 + target]))
                wait(lambda: v('requested_scene') == target and v('scene') == scene,
                     'scene request is queued', limit=4)
                wait(lambda: v('wipe_active') == 1 and v('scene') == target
                     and 20 <= v('cached_wipe') < 49, 'mid-bar diagonal wipe', limit=6)
                monitor.capture(output/f'wipe{target}.png')
                wait(lambda: v('wipe_active') == 0 and v('cached_wipe') == 0,
                     'wipe was completed', limit=5)
                wait(lambda: v('scene') == target and visible_picture() in pictures[target],
                     'complete atlas pose is visible on the VIC', limit=5)
                monitor.resume()
                time.sleep(.09)
                monitor.capture(output/f'scene{target}.png')
            wait(lambda: v('kick') != 0, 'visual kick follows player', limit=7)
            monitor.key(b'T')
            wait(lambda: v('autoplay') == 1, 'autoplay toggle')
            wait(lambda: v('current') == 0 and v('view') == 1 and ticks() >= 16,
                 'autoplay rolls over on actual loop', limit=150)
            print(f'All 14 loaded. Keys, fullscreen, {symbols["NUM_SCENES"]} diagonal wipes and autoplay passed.', flush=True)
            monitor.cmd(0xBB)
        finally:
            if emulator.poll() is None:
                emulator.terminate()
            emulator.wait(timeout=5)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('disk', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--vice', default='x64sc')
    parser.add_argument('--source', type=Path, default=HERE.parent)
    parser.add_argument('--symbols', type=Path, default=HERE / 'demo.sym')
    parser.add_argument('--true-drive', action='store_true')
    args = parser.parse_args()
    run(args.disk.resolve(), args.output.resolve(), args.vice, args.true_drive, args.source.resolve(), args.symbols.resolve())
