# Design

Why the Vortex disk is built the way it is. The layout itself is in [ARCHITECTURE.md](ARCHITECTURE.md).

## Goals

- **Music first.** The 14 dual-SID tracks advance once per PAL frame while playing, even when the track list is being redrawn.
- **Full screen, no borders cut away.** The scenes use the whole 40 × 25 text screen; the border carries the kick.
- **One disk, any drive.** The KERNAL loader, a stock 1541 (or VICE with or without true drive emulation), no fast loader that a drive could refuse.
- **Every byte checked.** The tests compare the 6510 player with the corrected tracker model register by register and drive the actual disk image in VICE.

## Character-based pictures

A bitmap screen costs 8000 bytes a buffer and a plot per pixel. Here the scene is drawn at 160 × 100 "dots" and each 4 × 4 block of dots becomes one character: a picture is at most 1000 screen bytes, double buffering costs 2 KB, and a cell is drawn with one store to the screen and one to the staged colour plane. The 16-bit masks of all 72 frames are counted, and the 94 free character codes (118–191, 236–255) get the 16 single dots, the full block and then the most frequent masks. Any other mask is drawn with the nearest glyph, where a missing dot costs twice as much as an extra one, so thin lines stay connected.

## Precomputed animation, played back

The six scenes (Prism Engine, Vector Tunnel, Orbital Mesh, Wave Matrix, Starfall Array, Helix Reactor) are rotated, projected and shaded in Python (`mesh.py`): 12 poses per scene, each a loop. The 6510 reads a projected pose from the atlas and plots it. That leaves the frame's time to the two players, the wipe and the HUD, and makes the busiest frame measurable (17,238 CPU cycles).

A frame is stored as groups of cells that share a screen page and a depth shade, so one colour and one page byte are patched per group and the inner loop is five instructions. Frames are at most 512 bytes; all 72 take 24,762 bytes across four RAM regions, including space under the KERNAL and I/O, read with `$01 = $34` and interrupts off.

## Two drivers, one clock

Each SID has its own copy of the driver and its own score; both are called by the VIC-II interrupt at PAL raster line 250, so their ticks never drift apart and the kick, row and gate state the visuals read is from the same tick on both chips. A track file restores both driver banks from the master copies first and then patches single bytes, so a track never inherits state or patches from the one before it, and a file stays small (13–17 blocks).

## Following the music

The visuals never keep their own tempo: they read the driver. The row of bank 0 gives the beat and the bar; the kick counters of both banks give the accent. That keeps the scenes on the beat at every BPM from 134 to 188, through pauses and track changes, with no tempo table to get wrong.

- **Kick lighting** brightens the scene in three steps that fade over eight frames (peak, middle, then base colour): a short, hard flash that settles through a middle shade instead of blinking.
- **Scene changes** happen only on a downbeat, after eight bars in the current scene or after a request with 1–6 or V, so a cut always lands with the music.

## The diagonal wipe

A scene change is a diagonal reveal over exactly one bar. The outgoing picture is copied to both screens once; after that only the incoming side is cleared and drawn, cell by cell against a rank table (x + y), and the frontier follows the row and the half row of the driver. The old picture stays complete on the other side and both buffers flip as usual, so there is never a torn frame. The new scene keeps moving while it is revealed. Prepare, clear, and plot get a frame each. The foreground publishes the completed character page and copies the staged colors in raster order.

## One SID, and the last chapter of the full demo

Most C64s have one SID. Rather than play half a track into a mirror of the first chip, the demo checks for the second chip once at startup and then leaves bank 1 alone: the first chip carries bass, kick and lead, which is the half that holds a track together.

The same program, assembled with `TRACKMO`, is the closing chapter of the c64-effects-2 trackmo. Everything one track needs is in one file that the trackmo loads while its own tune plays, so nothing is loaded on the C64 side and no KERNAL is needed. The free RAM between the banks, the screens and the program is filled with the atlas, and the regions the trackmo needs afterwards are never written, so it can take over at `$0100` as after any of its chapters.

## Loading without stopping

The 3D atlas loads once, at boot, behind the menu, so a track change only loads one small file (the tune is muted for that moment). A failed atlas load still leaves every track playable without the scenes; a failed track load keeps the menu and asks for the disk.
