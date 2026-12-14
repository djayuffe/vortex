"""Project and tile six original scenes for the VIC-II raster player."""

from collections import Counter, defaultdict
from itertools import product
from math import cos, pi, sin, tau
from random import Random
import struct

WIDTH, HEIGHT = 160, 100
FRAMES = 12
START_ROW = 0
TILE_LIMIT = 159
SCENES = ('Prism Engine', 'Vector Tunnel', 'Orbital Mesh', 'Wave Matrix', 'Starfall Array', 'Helix Reactor')
# Each authored row gives the base and peak depth shades. The warm
# midpoint keeps the foreground illuminated while the dim colors settle.
PALETTE_ENDS = (
    (11, 6, 4, 14, 3, 13, 15, 1, 12, 6, 14, 3, 13, 15, 7, 1),
    (11, 9, 4, 2, 10, 8, 7, 15, 12, 4, 2, 10, 8, 7, 15, 1),
    (11, 6, 11, 14, 4, 3, 15, 1, 12, 6, 14, 4, 3, 13, 7, 1),
    (11, 6, 5, 14, 3, 13, 7, 15, 12, 5, 6, 14, 3, 13, 7, 1),
    (11, 6, 4, 14, 10, 3, 15, 1, 12, 6, 14, 4, 10, 3, 7, 1),
    (11, 6, 4, 14, 10, 3, 7, 15, 12, 4, 14, 10, 3, 7, 15, 1),
)
PALETTES = tuple(row[:8] + row[:3] + row[11:14] + row[6:8] + row[8:]
                 for row in PALETTE_ENDS)
# The generated atlas origin is also checked against the end of the executable.
SPRITE_START = 0x4400
ZONES = ((0xB000, 0xFFF0), (0x5800, 0x6000), (0x0800, 0x1100), (0x4500, 0x4800))
FRAME_MAX = 512


class Pixels:
    def __init__(self):
        self.points = {}

    def dot(self, x, y, ink):
        x, y = round(x), round(y)
        if 0 <= x < WIDTH and 0 <= y < HEIGHT:
            self.points[x, y] = ink

    def line(self, a, b, ink, dash=0):
        x, y = map(round, a)
        bx, by = map(round, b)
        dx, dy = abs(bx-x), -abs(by-y)
        sx, sy = (1 if x < bx else -1), (1 if y < by else -1)
        error = dx + dy
        i = 0
        while True:
            if not dash or i % dash != dash - 1:
                self.dot(x, y, ink)
            if x == bx and y == by:
                return
            e = 2 * error
            if e >= dy:
                error += dy
                x += sx
            if e <= dx:
                error += dx
                y += sy
            i += 1

    def polyline(self, vertices, ink, close=True, dash=0):
        sequence = [*vertices, vertices[0]] if close else vertices
        for a, b in zip(sequence, sequence[1:]):
            self.line(a, b, ink, dash)

    def face(self, vertices, ink, spacing):
        # Projected convex facets, filled with a native two-color stipple.
        ymin = max(0, round(min(y for _, y in vertices)))
        ymax = min(HEIGHT-1, round(max(y for _, y in vertices)))
        for y in range(ymin, ymax+1):
            cross = []
            for (ax, ay), (bx, by) in zip(vertices, vertices[1:] + vertices[:1]):
                if min(ay, by) <= y < max(ay, by):
                    cross.append(ax + (bx-ax) * (y-ay) / (by-ay))
            if len(cross) == 2:
                x0, x1 = sorted(cross)
                for x in range(max(0, round(x0)), min(WIDTH-1, round(x1)) + 1):
                    if (x + y * 2) % spacing == 0:
                        self.dot(x, y, ink)


def rotate(v, yaw, tilt, roll=0):
    x, y, z = v
    x, z = x*cos(yaw) + z*sin(yaw), z*cos(yaw) - x*sin(yaw)
    y, z = y*cos(tilt) - z*sin(tilt), z*cos(tilt) + y*sin(tilt)
    return x*cos(roll) - y*sin(roll), y*cos(roll) + x*sin(roll), z


def project(v, focal=38, distance=56, center=(80, 50)):
    x, y, z = v
    scale = focal / (distance + z)
    return center[0] + x*scale, center[1] + y*scale


def prism(p, angle):
    # A 90-degree turn closes cleanly because the cube is symmetric about Y.
    yaw = pi / 8 + angle / 4
    tilt = -.43 + .09 * sin(angle)
    roll = .10 * cos(angle)
    vertices = [rotate(v, yaw, tilt, roll) for v in product((-23, 23), repeat=3)]
    xy = [project(v, 59, 70) for v in vertices]
    faces = [((0, 2, 3, 1), (-1, 0, 0)), ((4, 5, 7, 6), (1, 0, 0)),
             ((0, 1, 5, 4), (0, -1, 0)), ((2, 6, 7, 3), (0, 1, 0)),
             ((0, 4, 6, 2), (0, 0, -1)), ((1, 3, 7, 5), (0, 0, 1))]
    faces.sort(key=lambda face: sum(vertices[i][2] for i in face[0]), reverse=True)
    for indices, normal in faces:
        nx, ny, nz = rotate(normal, yaw, tilt, roll)
        face = [xy[i] for i in indices]
        if nz > 0:
            p.polyline(face, 1, dash=3)
        else:
            shade = 2 + int(nx > 0) + int(ny < -.25)
            p.face(face, shade, 3 + int(ny > 0))
            p.polyline(face, shade + 3)
    # Separate cubes give the projection a clear near and far scale.
    for side in (-1, 1):
        shell = [rotate(v, -yaw, -.28, .12*side) for v in product((-10, 10), repeat=3)]
        shell = [project(v, 50, 58, (80 + 53 * side, 50 + 21*side)) for v in shell]
        for i, node in enumerate(shell):
            for j in (1, 2, 4):
                if not i & j:
                    p.line(node, shell[i | j], 4 if side < 0 else 3, dash=3)
    for n in range(8):
        x = -25 + n * 30
        p.line((80,63), (x,99), 2, dash=5)
    for y in (70, 78, 88, 98):
        p.line((max(0,120-2*y),y), (min(159,40+2*y),y), 2, dash=5)


def tunnel(p, angle):
    count = 7
    rings = []
    for i in range(count):
        z = 8 + (i * 15 - angle * 15/tau)
        if z < 4:
            z += count * 15
        twist = z*.013 + .07*sin(angle)
        poly = []
        for n in range(8):
            rad = n*tau/8 + twist
            scale = 23/(z+10)
            x = 80 + 9*sin(z*.043+angle) + 53*scale*cos(rad)
            y = 50 + 8*cos(z*.046+angle) + 48*scale*sin(rad)
            poly.append((x,y))
        rings.append((z, poly))
    rings.sort(reverse=True)
    previous = None
    for z, poly in rings:
        shade = 1 if z > 69 else 2 if z > 47 else 3 if z > 28 else 5 if z > 11 else 7
        if previous:
            for i in (0, 2, 4, 6):
                p.line(previous[i], poly[i], max(1, shade-2), dash=4)
        p.polyline(poly, shade, dash=0 if z < 55 else 3)
        if z < 18:
            p.polyline([(80+(x-80)*1.06, 50+(y-50)*1.06) for x,y in poly], shade-2)
        previous = poly


def orbital(p, angle):
    def sphere(lat, lon):
        return 30*cos(lat)*sin(lon), 30*sin(lat), 30*cos(lat)*cos(lon)

    for near in (False, True):
        for lat in (-1.0, -.55, 0, .55, 1.0):
            ring = [rotate(sphere(lat, n*tau/48+angle), 0, .38, -.18)
                    for n in range(49)]
            for a, b in zip(ring, ring[1:]):
                if (a[2] + b[2] < 0) == near:
                    p.line(project(a, 50), project(b, 50), 5 if near else 1, dash=3 if not near else 0)
        for lon in range(0, 8, 2):
            arc = [rotate(sphere(-pi/2+n*pi/28, lon*tau/8+angle), 0, .38, -.18)
                   for n in range(29)]
            for a, b in zip(arc, arc[1:]):
                if (a[2] + b[2] < 0) == near:
                    p.line(project(a, 50), project(b, 50), 4 if near else 1, dash=3 if not near else 0)
    for size, tilt in ((66,.40), (74,-.37)):
        ring = [(80 + size*cos(i*tau/72), 50 + 15*sin(i*tau/72)+tilt*size*cos(i*tau/72))
                for i in range(72)]
        p.polyline(ring, 3, dash=4)
        n = int(angle/tau*72) % 72
        x,y = ring[n]
        for dx, dy in ((0,0),(1,0),(-1,0),(0,1),(0,-1)):
            p.dot(x+dx,y+dy,7)


def waves(p, angle):
    layers = []
    for layer in range(5):
        z = (layer-2)*6
        vertices = []
        for x in range(-79, 80, 3):
            y = (17 + 14*cos(x*pi/160))*sin(x*.059 + angle + layer*.44)
            vertices.append(project((x, y + .35*z, z + 7*sin(x*.043-angle)),
                                    focal=66, distance=70))
        layers.append(vertices)
    for layer, vertices in reversed(list(enumerate(layers))):
        if layer:
            for n in range(3, len(vertices), 8):
                p.line(vertices[n], layers[layer-1][n], 1 + (layer < 3), dash=3)
        for a, b in zip(vertices, vertices[1:]):
            p.line(a, b, 6-layer, dash=0 if layer < 3 else 3)
        if layer in (0, 2):
            for n in range(3, len(vertices), 8):
                x, y = vertices[n]
                p.dot(x+1, y, 7)
                p.dot(x, y+1, 7)


def starfall(p, angle):
    rng = Random(0x8580)
    for i in range(46):
        x, y = rng.uniform(-75,75), rng.uniform(-46,46)
        z = (rng.uniform(0,115)-angle*115/tau) % 115 + 5
        ax,ay = project((x,y,z), 64, 8)
        bx,by = project((x,y,z + 4 + int(z < 30)*6), 64, 8)
        shade = 2 if z > 75 else 3 if z > 48 else 5 if z > 25 else 7
        if -20 < ax < 180 and -12 < ay < 112:
            p.line((ax,ay),(bx,by),shade, dash=3 if z > 53 else 0)
    # Rotating inner gate. Its six-fold symmetry closes the animation.
    for radius, hue in ((39,3), (30,5), (16,7)):
        ring = [(80 + radius*cos(i*tau/6+angle/6),50 + radius*.92*sin(i*tau/6+angle/6))
                for i in range(6)]
        p.polyline(ring,hue,dash=4 if radius > 20 else 3)
    p.line((74,50),(86,50),5)
    p.line((80,44),(80,56),5)


def reactor(p, angle):
    # A pair of counter-facing helices and depth-sorted rungs. Rotating
    # the viewpoint around the cable keeps the screen projection moving.
    count = 32

    def node(i, side):
        y = -44 + 88 * i / count
        theta = angle + i * .32 + side * pi
        radius = 27 + 4*cos(i * .23)
        return rotate((radius*cos(theta), y, radius*sin(theta)),
                      .18*sin(angle), -.11, .13)

    helix = [[node(i, side) for i in range(count+1)] for side in range(2)]
    drawing = []
    for rail in helix:
        for i, (a,b) in enumerate(zip(rail, rail[1:])):
            depth = (a[2] + b[2])*0.5
            shade = 7 if depth < -11 else 5 if depth < 7 else 3
            drawing.append((depth, a, b, shade, int(depth > 10)*4))
    for i in range(2,count,4):
        a,b = helix[0][i],helix[1][i]
        mid = tuple((u+v)*0.5 for u,v in zip(a,b))
        for end in (a,b):
            depth = (end[2] + mid[2])*0.5
            drawing.append((depth, end, mid, 4 if depth < 0 else 2, 3))
    for _,a,b,shade,dash in sorted(drawing, reverse=True):
        p.line(project(a, 62, 78), project(b, 62, 78), shade, dash=dash)
    for side in (-1,1):
        x = 80+56*side
        p.polyline([(x-10,27),(x+10,27),(x+14,38),(x+14,62),
                    (x+10,73),(x-10,73),(x-14,62),(x-14,38)], 2, dash=5)
        y = 50 + 16*sin(angle + side)
        p.line((x-9,y),(x+9,y),5)
        p.line((x,y-3),(x,y+3),6)


def tile_scene(scene, frame):
    p = Pixels()
    backdrop = Random(0xD420 + scene)
    for n in range(28):
        x, y = backdrop.randrange(WIDTH), backdrop.randrange(HEIGHT)
        drift = round(2 * sin(frame * tau / FRAMES + n * .31))
        p.dot((x + drift) % WIDTH, y, 0)
    (prism, tunnel, orbital, waves, starfall, reactor)[scene](p, frame*tau/FRAMES)
    tiles = {}
    for (x,y), ink in p.points.items():
        pos = (y//4+START_ROW)*40+x//4
        mask, high = tiles.get(pos,(0,0))
        tiles[pos] = mask | 1 << ((y&3)*4+(x&3)), max(high,ink)
    prioritized = sorted(tiles.items(), key=lambda item: (-item[1][1],
                              -item[1][0].bit_count(), (item[0]*73) % 1009))
    return dict(prioritized[:TILE_LIMIT])


def glyph(mask):
    output = bytearray()
    for y in range(4):
        row = 0
        for x in range(4):
            if mask & 1 << (4*y+x):
                row |= 3 << (6-2*x)
        output.extend((row,row))
    return output


def build_atlas(directory, zones=ZONES, files=True):
    """Tile every frame and lay the frames out in the RAM zones, in order (a frame never
    straddles two zones). Returns the frames' addresses, the names of the disk assets
    (written to directory when files is set) and the blocks [(address, bytes)] per zone."""
    frames = [tile_scene(s,f) for s in range(len(SCENES)) for f in range(FRAMES)]
    codes = [*range(118,192), *range(236,256)]
    counts = Counter(mask for frame in frames for mask,_ in frame.values())
    masks = list(dict.fromkeys([*(1<<n for n in range(16)),0xFFFF,
                                *(mask for mask,_ in counts.most_common())]))[:len(codes)]
    lookup = {mask: code for mask,code in zip(masks,codes)}
    for mask in counts.keys() - lookup.keys():
        best = min(masks,key=lambda m:(2*(mask & ~m).bit_count()+(m & ~mask).bit_count(),-counts[m]))
        lookup[mask] = lookup[best]
    charset = b''.join(glyph(mask) for mask in masks)
    directory.joinpath('mesh_lo.chr').write_bytes(charset[:74*8])
    directory.joinpath('mesh_hi.chr').write_bytes(charset[74*8:])

    stream = bytearray()
    offsets, sizes = [], []
    for tilemap in frames:
        groups = defaultdict(list)
        for at,(mask,ink) in sorted(tilemap.items()):
            groups[(at>>8) | ink<<2].append((at&255,lookup[mask]))
        data = bytearray()
        for group, cells in sorted(groups.items()):
            data.extend((group,len(cells)))
            data.extend(pos for pos,_ in cells)
            data.extend(code for _,code in cells)
        data.append(255)
        assert len(data) <= FRAME_MAX, len(data)
        offsets.append(len(stream))
        sizes.append(len(data))
        stream.extend(data)

    addresses = []
    pieces = []
    blocks = []
    frame_index = 0
    for dest, end in zones:
        block = bytearray()
        while frame_index < len(sizes) and len(block) + sizes[frame_index] <= end-dest:
            size = sizes[frame_index]
            offset = offsets[frame_index]
            addresses.append(dest + len(block))
            block.extend(stream[offset:offset+size])
            frame_index += 1
        blocks.append((dest, bytes(block)))
        if not files:
            continue
        for x in range(0,len(block),0x10E0):
            part = block[x:x+0x10E0]
            name = f'G{len(pieces):02}'
            payload = struct.pack('<HHH',0x6000,dest+x,len(part)) + part
            directory.joinpath(name.lower()+'.prg').write_bytes(payload)
            pieces.append(name)
    if frame_index < len(sizes):
        raise ValueError(f'Animation atlas exceeds C64 memory by {sum(sizes[frame_index:])} bytes')
    if files:
        for old in directory.glob('g[0-9][0-9].prg'):
            if old.stem.upper() not in pieces:
                old.unlink()
        print(f'Built {len(sizes)} frames, {len(stream)} bytes in {len(pieces)} disk assets')
    else:
        print(f'Built {len(sizes)} frames, {len(stream)} bytes in {len(blocks)} RAM zones')
    return addresses, pieces, blocks
