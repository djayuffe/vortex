# Architecture

How the Vortex disk is laid out, how the program boots, loads, plays and draws. For the reasons behind the choices see [DESIGN.md](DESIGN.md); for the history see [CHANGELOG.md](CHANGELOG.md).

## Repository

    demo.asm              the whole 6510 program (ACME): boot, loader, menu, players, frame loop,
                          scene renderer, diagonal wipe, HUD, keys
    mesh.py               the six 3D scenes (geometry, projection, 160 x 100 dots), the 4 x 4 cell
                          masks, the glyph choice and the animation atlas (66 frames)
    art.py                menu and player screens, logo, tables for demo.asm (generated/art.inc)
    build.py              mesh/art -> generated/, ACME -> outworld, c1541 -> the D64
    music/                bank0.bin / bank1.bin (the two driver banks), t01..t14.prg (one file per
                          track), state.inc (driver state addresses), tracks.json (titles, BPM, bars)
    prepare_music.py      regenerates music/ bit for bit from the two album folders (SIDs + sources)
    encore.py             regenerates the eight-bar Helix Foundry encore
    test/cpu_test.py      the linked program on py65 against the original PSIDs
    test/vice_test.py     the real D64 in VICE: boot, menu, all 14 tracks, scenes, keys
    test/sid_reference.json   SID register fingerprints of the original PSIDs
    run_demo.sh           x64sc with the second SID at $D420
    generated/            build output of mesh.py / art.py (not in git)
    build/                the D64, PRG and symbols (not in git)

## Disk

One D64, `OUT OF THIS WRLD`, 292 blocks free:

| file | blocks | what |
|---|---:|---|
| `OUTWORLD` | 58 | the program, loaded at `$0801` |
| `T01` .. `T14` | 13–17 each | one track: the score data of both banks and the patches to the drivers, loaded to `$6000` |
| `G00` .. `G06` | 6–18 each | the animation atlas, 66 frames in 22710 bytes, loaded to `$6000` once at boot and copied to its zone |

No file is longer than `$1102` bytes, so every load fits the staging area `$6000-$7101` below the program.

## Memory

| range | use |
|---|---|
| `$0500-$06ff` | `FRAMEBUF`: the frame being drawn, copied out of the atlas (at most 512 bytes) |
| `$0801` | boot stub: copies the image to `$7100` and jumps there |
| `$0800-$10ff` | atlas zone 3 (after boot) |
| `$1100-$2fff` | bank 0, SID 1 (`$D400`): the driver `$1100-$1d7f` (init `$1100`, play `$1103`), the track's score from `$1d80` (to about `$2560`) |
| `$3000-$47ff` | bank 1, SID 2 (`$D420`): the driver `$3000-$3c7f` (init `$3000`, play `$3003`), the score from `$3c80` (to about `$43f0`) |
| `$4800` / `$4c00` | the two text screens (VIC bank 1, `$DD00` = `%xx10`) |
| `$5000-$57ff` | the character set: the ROM font, the glyphs of the HUD, the logo and the 94 mesh glyphs (codes 118–191 and 236–255) |
| `$5800-$5fff` | atlas zone 2 |
| `$6000-$70ff` | load staging |
| `$7100-$a9ff` | the program (`app_start` .. `app_end`), including the master copies of both driver banks (`bank_a` `$90b4`, `bank_b` `$9d34`) |
| `$b500-$feff` | atlas zone 1, partly under the KERNAL and the I/O: read with `$01 = $34` |

The atlas zones are filled in order by `mesh.build_atlas`: a frame never straddles two zones, and the build fails if the frames do not fit.

## Boot

1. `OUTWORLD` runs from BASIC, copies itself (`image`) to `$7100` and jumps there with `$01 = $36` (BASIC off, KERNAL and I/O on: the KERNAL loader and `GETIN` are used throughout).
2. The drive number comes from `$BA` (8–11, else 8). Sprites, IRQ sources and colours off; VIC bank 1; screen `$4800`, font `$5000` (`$D018 = $24`).
3. The ROM font is copied with `$01 = $33`, then the generated glyphs, logo and mesh glyphs over it.
4. The NMI vector points at an `RTI` (RESTORE does nothing).
5. The menu is painted, the screen switched on, and the atlas loaded: `G00` .. `G06` to `$6000` each, then copied to their zones with interrupts off and `$01 = $34`.

## Loading a track

Return or A–N in the menu picks a track; left / right switch tracks in playback. The current tune is muted (`$D418`, `$D438`), `Txx` loaded to `$6000`, and:

1. Both driver banks are restored from their master copies in the program (`bank_a` -> `$1100`, `bank_b` -> `$3000`), so every track starts from a clean driver.
2. Two chunks `<destination, length, data>` put the score of each bank in place.
3. A patch list `<address lo, address hi, value>` (ended by a zero high byte) changes single driver bytes for this track (0 for Below the Carrier, 138 for Helix Foundry).
4. Both drivers are initialised (`jsr $1100`, `jsr $3000`); the scene is the track's first one.

## Music

Two copies of one tracker driver, one per SID, each with its own score. Both are called once per PAL frame (`jsr $1103`, `jsr $3003`) right after the flip, so they tick at 50 Hz in step. `music/state.inc` names the driver state the program reads:

| symbol | read for |
|---|---|
| `bank0_sp_rp` | the row in the bar: bar counting, scene changes on the downbeat, the wipe's progress |
| `bank0_sp_rt` | the row timer: half-row resolution of the wipe |
| `bank0_sp_pp`, `bank1_sp_pp` | the kick counters of both banks: the kick lighting |
| `bank0_sp_gate`, `bank1_sp_gate` | the six voice gates of the HUD |
| `bank0_sp_ticks` | the tick counter (tests) |

A track's tempo is a whole number of ticks per bar (`bar_ticks` in `tracks.json`: 64 at 188 BPM to 90 at 134 BPM). `bar_count` holds each track's length in bars; with autoplay (T) the next track starts at the end.

## The frame loop

`main` waits for the top of the frame (`$D011` bit 7 set, then clear), then in this order:

1. **Flip** if a picture was completed: `$D018` to the other screen (`$24` / `$34`).
2. **Music**: both drivers, then `observe` (kick lighting, row and bar tracking, scene changes).
3. **Keys**: KERNAL `GETIN`.
4. **One render stage** of the scene (when the player view is shown and not paused).

A picture takes two frames: stage 0 copies the frame from the atlas to `FRAMEBUF` (`prepare_art`) and clears the back screen (`clear_art`), stage 2 plots it (`art`) and sets the flip for the next frame. During a wipe the clear and the plot get a frame each, so a picture takes three frames, and the music never waits.

### Frame format (atlas)

A frame is a list of groups, ended by `255`:

    group byte   bits 0-1: screen page (0..3), bits 2-7: depth shade
    count        cells in the group
    positions    count bytes, the cell's low address byte in that page
    glyphs       count bytes, the character codes

All cells of a group share a screen page and a colour, so the plot loop is `lda pos,y / tax / lda glyph,y / sta screen,x / lda #ink / sta colour,x` with the page and ink patched in per group.

### Palette and kick lighting

Each scene has 16 shades (`palette`): 8 base shades and the brighter variants. A kick on either SID sets `kick = 8`; it counts down one per frame, and the plot adds 7 to the shade index while `kick >= 3` and 14 while `kick >= 6`, so a kick lights the scene in three steps. The border follows `border_pulse`.

### Scene changes and the diagonal wipe

Scenes change on a downbeat (row 0 of a bar): every eight bars by themselves, or on the next downbeat after V. At the change the outgoing picture is copied to both screens once (`clone_front`); for one bar only the revealed side is cleared and drawn. `wipe_ranks` gives every cell its rank on the diagonal (x + y), and the frontier is `4 × row + 2`, plus 1 in the second half of the row. Cells below it are cleared and plotted from the new scene, a bright two-pixel tile marks the edge, and the rest of the screen still shows the old picture.

### HUD

H draws a status line into the back screen after each plot: track number, title and BPM, four beat lamps and the six voice gates of both SIDs.

## Keys

| key | menu | playback |
|---|---|---|
| cursor up / down, Return | choose, start | |
| A – N | start track 1 – 14 | |
| cursor left / right, `<` `>` | | previous / next track |
| M | | back to the menu |
| V | | next scene on the next downbeat |
| H | | HUD on / off |
| Space | | pause / resume |
| T | | autoplay on / off |

## Tests

- **`make test`** (`test/cpu_test.py`): the linked program on py65 with RAM under the I/O kept apart from the SID registers. For each track it runs the loader on the real `Txx` file and plays four bars (all of Helix Foundry's revised loop), and compares all 50 SID registers with fingerprints of the original PSIDs (`sid_reference.json`). It checks that a wipe starts on row zero and leaves the unrevealed side alone, and reports the busiest frame (15612 cycles before VIC stalls and the KERNAL IRQ).
- **`make test-vice`** (`test/vice_test.py`): boots the D64 in VICE x64sc (dual SID, binary monitor), types into the KERNAL keyboard buffer, plays all 14 selections, checks the six scene changes, the controls and the screen. `--true-drive` boots with the 1541 emulated.
