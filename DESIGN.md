# Design

Why the Vortex disk is built the way it is. The layout itself is in [ARCHITECTURE.md](ARCHITECTURE.md).

## Goals

- **Music first.** Fourteen dual-SID tracks must play at 50 Hz without a missed tick, whatever is drawn, loaded or pressed.
- **Full screen, no borders cut away.** The scenes use the whole 40 × 25 text screen; the border carries the kick.
- **One disk, any drive.** The KERNAL loader, a stock 1541 (or VICE with or without true drive emulation), no fast loader that a drive could refuse.
- **Every byte checked.** The tests compare the music on the 6510 with the original PSIDs register by register, and drive the real disk in VICE.

## Pictures from characters, not a bitmap

A bitmap screen costs 8000 bytes a buffer and a plot per pixel. Here the scene is drawn at 160 × 100 "dots" and each 4 × 4 block of dots becomes one character: a picture is at most 1000 screen bytes, double buffering costs 2 KB, and a cell is drawn with one store to the screen and one to colour RAM. The 16-bit masks of all 66 frames are counted, and the 94 free character codes (118–191, 236–255) get the 16 single dots, the full block and then the most frequent masks. Any other mask is drawn with the nearest glyph, where a missing dot costs twice as much as an extra one, so thin lines stay connected.

## Precomputed animation, played back

The six scenes (Prism Engine, Vector Tunnel, Orbital Mesh, Wave Matrix, Starfall Array, Helix Reactor) are rotated, projected and shaded in Python (`mesh.py`): 11 frames a scene, each a loop. The 6510 does not do the 3D; it copies a frame out of the atlas and plots it. That leaves the frame's time to the two players, the wipe and the HUD, and makes the busiest frame measurable (15612 cycles).

A frame is stored as groups of cells that share a screen page and a depth shade, so one colour and one page byte are patched per group and the inner loop is five instructions. Frames are at most 512 bytes; all 66 take 22710 bytes and live in three zones of RAM that nothing else uses, two of them under the KERNAL and the I/O, read with `$01 = $34` and interrupts off.

## Two drivers, one clock

Each SID has its own copy of the driver and its own score; both are called right after the flip at the top of the frame, so their ticks never drift apart and the kick, row and gate state the visuals read is from the same tick on both chips. A track file restores both driver banks from the master copies first and then patches single bytes, so a track never inherits state or patches from the one before it, and a file stays small (13–17 blocks).

## Following the music

The visuals never keep their own tempo: they read the driver. The row of bank 0 gives the beat and the bar; the kick counters of both banks give the accent. That keeps the scenes on the beat at every BPM from 134 to 188, through pauses and track changes, with no tempo table to get wrong.

- **Kick lighting** brightens the scene in three steps that fade over eight frames (`+14`, then `+7`, then the base shade): a short, hard flash that settles through a middle shade instead of blinking.
- **Scene changes** happen only on a downbeat, every eight bars, or on the next downbeat after V, so a cut always lands with the music.

## The diagonal wipe

A scene change is a diagonal reveal over exactly one bar. The outgoing picture is copied to both screens once; after that only the incoming side is cleared and drawn, cell by cell against a rank table (x + y), and the frontier follows the row and the half row of the driver. The old picture stays complete on the other side and both buffers flip as usual, so there is never a torn frame. The new scene keeps moving while it is revealed. Fetch, clear and plot get a frame each during the wipe, which keeps every frame inside its budget.

## Loading without stopping

The 3D atlas loads once, at boot, behind the menu, so a track change only loads one small file (the tune is muted for that moment). A failed atlas load still leaves every track playable without the scenes; a failed track load keeps the menu and asks for the disk.
