"""Generate character art and sparse animation frames for the VIC-II."""

import json
from math import cos, sin, tau
from pathlib import Path

from mesh import FRAMES, PALETTES, SCENES, SPRITE_START, ZONES, build_atlas
SPACE = 32
RULE = 112
METER_EMPTY = 113
METER_FULL = 114
MARKER = 115
PROGRESS_EMPTY = 116
PROGRESS_FULL = 117
LOGO_FONT = {
    'O': (14, 17, 17, 17, 17, 17, 14), 'U': (17, 17, 17, 17, 17, 17, 14),
    'T': (31, 4, 4, 4, 4, 4, 4), 'F': (31, 16, 16, 30, 16, 16, 16),
    'H': (17, 17, 17, 31, 17, 17, 17), 'I': (31, 4, 4, 4, 4, 4, 31),
    'S': (15, 16, 16, 14, 1, 1, 30), 'W': (17, 17, 17, 21, 21, 21, 10),
    'R': (30, 17, 17, 30, 20, 18, 17), 'L': (16, 16, 16, 16, 16, 16, 31),
    'D': (30, 17, 17, 17, 17, 17, 30),
}


def screen_code(s):
    return [ord(c.upper()) - 64 if c.isalpha() else ord(c) for c in s]


class Screen:
    def __init__(self):
        self.codes = bytearray([SPACE] * 1000)
        self.colors = bytearray([11] * 1000)

    def put(self, row, col, text, color):
        if isinstance(text, str):
            text = screen_code(text)
        assert 0 <= col and col + len(text) <= 40 and 0 <= row < 25, (row, col, text)
        at = row * 40 + col
        self.codes[at:at + len(text)] = bytes(text)
        self.colors[at:at + len(text)] = bytes([color] * len(text))

    def rule(self, row, color=11):
        self.put(row, 1, [RULE] * 38, color)


def make_logo():
    glyphs = []
    mapping = {}
    for letter, rows in LOGO_FONT.items():
        mapping[letter] = 192 + len(glyphs)
        bitmap = [0] * 16
        for y, row in enumerate(rows):
            for x in range(5):
                if row & 1 << (4 - x):
                    mask = 3 << (12 - x * 2)
                    bitmap[1 + y * 2] |= mask
                    bitmap[2 + y * 2] |= mask
        for half in (bitmap[:8], bitmap[8:]):
            for shift in (8, 0):
                glyphs.append(bytes(row >> shift & 255 for row in half))
    return b''.join(glyphs), mapping


def menus(tracks):
    logo, glyph = make_logo()
    menu = Screen()
    title = 'OUT OF THIS WORLD'
    for x, letter in enumerate(title):
        if letter != ' ':
            n = glyph[letter]
            menu.put(0, 3 + x * 2, [n, n + 1], 14 if x < 6 else 3)
            menu.put(1, 3 + x * 2, [n + 2, n + 3], 3 if x < 6 else 14)
    menu.put(2, 2, 'VORTEX / FULLSCREEN', 1)
    menu.put(2, 25, '2SID / PAL', 12)
    menu.rule(3, 14)
    menu.put(4, 3, 'KEY  TRACK                       BPM', 12)
    for i, track in enumerate(tracks):
        r = 5 + i
        accent = 14 if i < 8 else 13
        menu.put(r, 3, chr(65 + i), accent)
        menu.put(r, 5, f'{i + 1:02}', accent)
        menu.put(r, 8, track['title'], 15)
        menu.put(r, 35, f'{track["bpm"]:3}', accent)
        if track.get('encore_bars'):
            menu.put(r, 32, '+', 7)
    menu.rule(19, 14)
    menu.put(20, 2, 'CURSOR UP/DOWN   RETURN TO PLAY', 1)
    menu.put(21, 2, 'A-N TRACK   1-6 SCENE  H HUD  T AUTO', 12)
    menu.put(22, 2, 'A-H  DARKPSY', 14)
    menu.put(22, 22, 'I-N  PSYTECHNO', 13)
    menu.rule(23)
    menu.put(24, 2, 'DJAYUFFE', 12)
    menu.put(24, 26, 'C64 VORTEX 2', 12)

    return menu, logo


def tables(tracks, folder, zones=ZONES, trackmo=False):
    """art.inc and its binaries in folder. With trackmo (the full-demo load unit) the atlas
    goes to the given RAM zones without disk assets and the blocks are returned; else the
    names of the disk assets."""
    folder.mkdir(parents=True, exist_ok=True)
    menu, logo = menus(tracks)
    for name, payload in (
        ('menu.scr', menu.codes), ('menu.col', menu.colors),
        ('logo.chr', logo),
    ):
        (folder / name).write_bytes(payload)

    glyphs = bytearray()
    for level in range(8):
        glyphs.extend([0] * (7 - level) + [0x3c] * level + [0x7e])
    glyphs.extend(bytes(8 * 8))
    for glyph in ([0, 0, 0, 0xFF, 0, 0, 0, 0], [0, 0, 0, 0x44, 0, 0, 0, 0],
                  [0, 0xEE, 0xEE, 0xEE, 0xEE, 0xEE, 0, 0], [0, 8, 12, 0xFE, 12, 8, 0, 0],
                  [0, 0, 0, 0, 0x11, 0, 0, 0], [0, 0, 0, 0xFF, 0xFF, 0, 0, 0]):
        glyphs.extend(glyph)
    (folder / 'graphics.chr').write_bytes(glyphs)

    sprite = bytearray()
    for shape in ((0x08, 0x08, 0x3e, 0x08, 0x08), (0x02, 0x0c, 0x3f, 0x0c, 0x02)):
        sprite.extend(bytes(3 * 8))
        for row in shape:
            sprite.extend((0, row, 0))
        sprite.extend(bytes(3 * 8 + 1))
    (folder / 'sparks.spr').write_bytes(sprite)

    def data(label, values):
        rows = [f'{label}:']
        for start in range(0, len(values), 16):
            rows.append('    !byte ' + ','.join(f'${n:02x}' for n in values[start:start + 16]))
        return rows

    addresses, pieces, blocks = build_atlas(folder, zones, files=not trackmo)
    lines = data('art_lo', [pos&255 for pos in addresses])
    lines += data('art_hi', [pos>>8 for pos in addresses])
    lines += data('beat_phase', [step * FRAMES // 16 for step in range(16)])
    lines += data('palette', [value for row in PALETTES for value in row])
    lines += data('palette_offsets', [i * 24 for i in range(len(SCENES))])
    orbit_x = [round(174 + 132 * cos(i * tau / 64)) for i in range(64)]
    orbit_y = [round(136 + 64 * sin(i * tau / 64) + 21 * sin(2 * i * tau / 64))
               for i in range(64)]
    lines += data('spark_x', [x & 255 for x in orbit_x])
    lines += data('spark_x_hi', [x >> 8 for x in orbit_x])
    lines += data('spark_y', orbit_y)
    lines += [f'SPRITE_START = ${SPRITE_START:04x}',
              f'ATLAS_START = ${zones[0][0]:04x}',
              f'NUM_SCENES = {len(SCENES)}',
              f'NUM_GFX_FILES = {len(pieces)}',
              'gfx_names: !text "' + ''.join(pieces) + '"' if pieces else 'gfx_names:']
    lines += data('song_title', sum([screen_code(t['title'].ljust(24)) for t in tracks], []))
    lines += data('scene_names', sum([screen_code(x.upper().ljust(14)) for x in SCENES], []))
    lines += data('bar_count', [t['bars'] for t in tracks])
    lines += data('initial_scene', [i % len(SCENES) for i in range(len(tracks))])
    lines += data('title_offset_lo', [(i * 24) & 255 for i in range(len(tracks))])
    lines += data('title_offset_hi', [i * 24 >> 8 for i in range(len(tracks))])
    lines += data('track_tens', [ord(str(i + 1).zfill(2)[0]) for i in range(len(tracks))])
    lines += data('track_ones', [ord(str(i + 1).zfill(2)[1]) for i in range(len(tracks))])
    for i in range(3):
        lines += data(f'bpm_{i}', [ord(str(t['bpm'])[i]) for t in tracks])
    lines += data('scene_start', [i * FRAMES for i in range(len(SCENES))])
    lines += data('scene_offsets', [i * 14 for i in range(len(SCENES))])
    lines += data('wipe_rows_lo', [(i*40)&255 for i in range(25)])
    lines += data('wipe_rows_hi', [i*40>>8 for i in range(25)])
    lines += ['    !align $ff, 0, 0']
    lines += data('wipe_ranks', [i//40+i%40 for i in range(1024)])
    lines += data('pitch_levels', [sum(pitch * 4 >= n for n in (8, 12, 20, 32, 52, 80))
                                    for pitch in range(64)])
    lines += data('bar_tens', [48 + i // 10 for i in range(100)])
    lines += data('bar_ones', [48 + i % 10 for i in range(100)])
    lines += ['menu_row_lo: !byte ' + ','.join(f'<(SCREEN + {r} * 40)' for r in range(5, 19)),
              'menu_row_hi: !byte ' + ','.join(f'>(SCREEN + {r} * 40)' for r in range(5, 19)),
              *(('screen_menu = 0', 'color_menu = 0') if trackmo else
                (f'screen_menu: !binary "{folder.name}/menu.scr"',
                 f'color_menu: !binary "{folder.name}/menu.col"')),
              f'logo_art: !binary "{folder.name}/logo.chr"',
              'logo_end:',
              f'glyph_art: !binary "{folder.name}/graphics.chr"',
              'glyph_end:',
              f'mesh_lo: !binary "{folder.name}/mesh_lo.chr"',
              'mesh_lo_end:',
              f'mesh_hi: !binary "{folder.name}/mesh_hi.chr"',
              'mesh_hi_end:',
              f'sprite_art: !binary "{folder.name}/sparks.spr"',
              'sprite_end:']
    (folder / 'art.inc').write_text('\n'.join(lines) + '\n')
    return blocks if trackmo else pieces


if __name__ == '__main__':
    root = Path(__file__).resolve().parent
    tables(json.loads((root / 'music/tracks.json').read_text()), root / 'generated')
