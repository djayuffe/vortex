# Out of This World · Vortex Fullscreen

A standalone PAL Commodore 64 music demo: 14 darkpsy and psytechno tracks on two SID chips, and six full-screen 3D scenes that change on the downbeat with a one-bar diagonal reveal. The scenes move to the music, SID kicks light the palette, and the whole thing fits one D64.

**Version 1.0.0** · MIT licence · own code, built with ACME and Python · [ARCHITECTURE.md](ARCHITECTURE.md) (memory, loader, frame loop, formats) · [DESIGN.md](DESIGN.md) (why it is built this way) · [CHANGELOG.md](CHANGELOG.md)

![A diagonal reveal from Prism Engine to Vector Tunnel in VICE](wipe.png)

- [Run](#run)
- [Keys](#keys)
- [Tracks](#tracks)
- [Scenes](#scenes)
- [Build and test](#build-and-test)
- [Licence](#licence)

## Run

**VICE** (3.7 or later, from the command line):

```sh
make                         # build/Out_of_This_World_Vortex_Fullscreen.d64
./run_demo.sh -fullscreen    # or: make run
X64=/path/to/x64sc ./run_demo.sh
```

`run_demo.sh` starts `x64sc` with PAL timing, stereo, two 8580s (the second at `$D420`) and fast virtual 1541 access. Extra arguments go to `x64sc`.

**Real hardware:** a PAL C64 with two SIDs at `$D400` and `$D420` (8580s give the intended filter) and a 1541. Write the D64 to a disk, then `LOAD"OUTWORLD",8,1` and `RUN`. The 3D atlas loads once at startup (seven files, behind the menu); a track change loads one file of 3–4 KB.

## Keys

| key | in the menu | in playback |
|---|---|---|
| cursor up / down, Return | choose a track, start it | |
| A – N | start track 1 – 14 | |
| cursor left / right, `<` `>` | | previous / next track |
| M | | back to the menu |
| V | | next scene on the next downbeat (otherwise every eight bars) |
| H | | HUD: track, BPM, beat lamps, the six voice gates |
| Space | | pause / resume |
| T | | autoplay: the next track at the end of this one |

## Tracks

| key | # | title | BPM | bars | length |
|---|---:|---|---:|---:|---:|
| A | 1 | Below the Carrier | 150 | 88 | 2:20 |
| B | 2 | Null Mycelium | 154 | 84 | 2:11 |
| C | 3 | Graveyard Protocol | 158 | 84 | 2:07 |
| D | 4 | Black Pollen | 163 | 92 | 2:16 |
| E | 5 | Night Cartography | 167 | 88 | 2:06 |
| F | 6 | Mantis Circuit | 172 | 88 | 2:03 |
| G | 7 | The Seventh Spore | 177 | 80 | 1:49 |
| H | 8 | Redline Sepulchre | 188 | 88 | 1:52 |
| I | 9 | Basalt Semaphore | 134 | 60 | 1:48 |
| J | 10 | Phase Orchard | 137 | 68 | 1:59 |
| K | 11 | Mercury Loom | 138 | 68 | 1:58 |
| L | 12 | Negative Current | 140 | 68 | 1:57 |
| M | 13 | Tessellated Fog | 143 | 72 | 2:01 |
| N | 14 | Helix Foundry | 147 | 84 | 2:17 |

Helix Foundry carries an eight-bar encore (new lead, acid replies, percussion fills) before its outro.

## Scenes

Prism Engine, Vector Tunnel, Orbital Mesh, Wave Matrix, Starfall Array and Helix Reactor: 11 animation frames each, drawn at 160 × 100 dots with 4 × 4-dot characters across the whole 40 × 25 screen, two PAL frames per picture. Each scene has its own depth palette; a kick on either SID brightens it in three steps that fade over eight frames, and the border pulses with it.

![Helix Reactor rendered in VICE](reactor.png)

## Build and test

Needs Python 3.10+, [ACME](https://sourceforge.net/projects/acme-crossass/) and VICE's `c1541`; the tests need `py65` (`pip install py65`) and, for the VICE runs, `x64sc`.

```sh
make              # mesh.py / art.py -> generated/, ACME -> outworld, c1541 -> the D64
make test         # the linked 6510 program on py65: 4 bars of every track against the original PSIDs
make test-vice    # the real D64 in VICE: menu, all 14 tracks, scene changes, keys
make test-1541    # boot and a track load with true 1541 emulation
make release      # build/release: the D64, a zip with the D64 and the launcher, SHA256SUMS
VICE=/path/to/x64sc make test-vice
```

`make test` runs the program in py65 for four bars of each song and the complete revised Helix loop. It compares all 50 SID registers with fingerprints from the original PSIDs, checks that a wipe starts on row zero and leaves the unrevealed side alone, and measures the busiest frame (15612 cycles before VIC stalls and the KERNAL IRQ). The VICE test boots the disk, plays all 14 selections, checks the six scene changes and exercises the playback keys.

`python3 encore.py /path/to/psytechno/source` regenerates the Helix encore asset and its tracker-model reference (`--sid` also writes the revised song as a PSID). `prepare_music.py` regenerates `music/` from the two album folders holding the original SID files and their sources. The build generates the graphics atlas from the geometry in `mesh.py`.

How the disk, the memory, the loader, the two players, the frame loop, the atlas and the wipe work: [ARCHITECTURE.md](ARCHITECTURE.md). Why: [DESIGN.md](DESIGN.md).

## Licence

MIT, see [LICENSE](LICENSE). This demo was split out of [djayuffe/c64-effects-2](https://github.com/djayuffe/c64-effects-2) with its history.
