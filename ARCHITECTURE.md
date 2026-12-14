# Vortex architecture

Vortex boots as a standalone D64. The disk contains the BASIC-launchable `OUTWORLD` program, packed tracks `T01`–`T14`, and eight pieces of a shared graphics atlas. The bootstrap copies the resident program into higher RAM, sets up the VIC-II and KERNAL interrupt vector, then loads the atlas once. Track selection loads approximately 3–4 KB from the same disk. A graphics load error leaves the track menu usable and enables an atlas retry with **R**.

The disk is named `OUT OF THIS WRLD`. Its art is stored in `G00`–`G07`, which load to the same staging address as the music before being copied into their atlas regions.

## Memory and I/O

| Address | Use |
| --- | --- |
| `$0800–$10FF` | Atlas RAM reused after the bootstrap relocates. The BASIC entry is at `$0801`. |
| `$1100–$2FFF` | Left SID driver and score region. |
| `$3000–$43FF` | Right SID driver and score region. |
| `$4400–$44FF` | Sprite area in VIC bank `$4000–$7FFF`. |
| `$4500–$47FF` | Atlas RAM. |
| `$4800–$4FFF` | Two character screen pages at `$4800` and `$4C00`, including their sprite pointers. |
| `$5000–$57FF` | Character set for the menu, HUD, and scene tiles. |
| `$5800–$5FFF` | Atlas RAM. |
| `$6000–$70FF` | KERNAL disk staging. During playback, `$6000–$63FF` holds the pending color plane. |
| `$7100–$AFFF` | Resident program, tables, and the two reusable SID bank templates. |
| `$B000–$FFEF` | Upper atlas region, including RAM under ROM and I/O. |
| `$D400`, `$D420` | Left and right 8580 register blocks when I/O is mapped in. |
| `$D800–$DBFF` | VIC-II color RAM when I/O is mapped in. |

The build checks that each track and atlas piece fits the disk staging area and that the right score stops below the sprite area. The assembler checks that the program fits below the upper atlas. During atlas copying and plotting, the program briefly masks IRQs and selects all-RAM mapping. It restores the KERNAL and I/O mapping before returning.

## Audio and frame timing

The VIC-II interrupts at PAL raster line 250. The handler clocks both SID banks once per frame, observes the tracker and kick counters, updates the six sprites during playback, and advances the foreground frame clock. CIA interrupts still reach the KERNAL keyboard handler. The foreground owns disk loads, keyboard commands, and drawing, so painting the track list does not slow the active tune.

A track file contains two little-endian address/length/data segments followed by entries of address low byte, address high byte, and replacement value. A zero high byte ends the patch list. The loader copies the bank templates into their playback regions, installs both score segments, and applies the patches. Playback waits for two silent PAL ticks after initializing both chips. The driver prepares each fresh attack early enough for two ticks with AD/SR and gate reset, including on the fastest track. Legato and slide events retain the playing envelope. Pause freezes the sequencers while the volume ramps down, and resume ramps the volume back in.

At startup `sid2_detect` holds voice 3 of the first SID with its test bit, so 256 reads of `$D41B` (that voice's oscillator) must give zero; if they do not, the readback is of no use (some emulators without sound) and two chips are assumed. Then it runs voice 3 at `$D420` as a sawtooth at the top frequency. With a second chip, `$D41B` stays zero. With a single chip, `$D420` mirrors `$D400`, the write clears the test bit and the oscillator moves. Then `mono` is set: bank 1 is neither initialized nor clocked, nothing writes `$D420–$D438` (a mirror would hit the first chip's volume and filter), and the kick, the right-hand sprites and the HUD's right-hand meters follow bank 0 or stay dark.

## Scene renderer

`mesh.py` projects and depth-shades 12 poses per scene offline. It converts each pose into a sparse list of VIC-II character cells, grouped by screen page and shade. `art.py` generates the glyphs, palette tables, sprite data, menu, and pose indexes. The 6510 selects a pose from the tracker row and its midpoint. Kicks move the depth shading through three levels, and the particles follow a two-bar orbit.

`demo.asm` prepares, clears, and plots on separate frames. It writes the incoming character page and a pending color plane in ordinary RAM. At the next publication boundary it flips the character page and copies colors in raster order, ahead of the VIC-II's displayed rows. A queued transition starts on row zero. The renderer clones the outgoing picture and changes only the cells reached by the diagonal front. The front follows the row and half-row through one bar. Automatic changes wait eight bars from the last scene change.

Each atlas pose consists of groups, with `$FF` marking the end. A group starts with the screen page in bits 0–1 and the shade in bits 2–7. The next byte is its cell count, followed by that many low address bytes and then the same number of character codes. A pose takes at most 512 bytes and never crosses an atlas zone boundary.

## Full-demo load unit

`build.py --trackmo N` (`make trackmo`) builds one track as a single load unit for the c64-effects-2 trackmo. Its kit depacks the unit to `$0801` while its own tune plays, then jumps there with `$01 = $35`. The kit keeps its packed master copy in the RAM under the I/O at `$D000–$DFFF` and its stub at `$0100–$01DF`, so the unit fills `$0801–$CFFF` and never writes either. `demo.asm` is assembled with `TRACKMO` and `TM_TRACK` defined.

| Address | Use |
| --- | --- |
| `$0801` | `jmp app_start`. |
| `$0820–$1057` | Atlas. |
| `$1100–$2508` | Bank 0 with the track's score and patches in place. |
| `$2509–$2EC7` | Atlas. |
| `$3000–$437C` | Bank 1 likewise. |
| `$4400–$447F` | The two sprite shapes (built at startup). |
| `$4480–$45E6` | Atlas. |
| `$4800–$57FF` | Screens and character set (built at startup). |
| `$6000–$63FF` | Pending color plane. |
| `$6400–$81FF` | The program: no bank templates, menus or loader data. |
| `$8200–$CF5B` | Atlas (to `$CFFF` at most). |

The addresses are those of Helix Foundry. The build assembles once to learn where the program ends (the atlas tables have a fixed size), then fills the zones from there to `$D000`, `$0820–$10FF`, the rest of each bank, `$4480–$47FF` and `$5800–$5FFF` in that order, as far as the 72 poses need them. It assembles again and overlays the program, the banks and the atlas into one image, failing on any overlap or on a byte outside `$0801–$CFFF`.

Without the KERNAL the unit sets the hardware IRQ vector to the raster handler, which saves and restores the registers itself; the kit's CIA and raster interrupts are switched off first and the NMI vector points at an `RTI`. Keys come straight from the CIA 1 matrix: **V** queues the next scene, **H** toggles the HUD, **Space** ends the chapter. Autoplay is on, so the end of the track (bar 84 of Helix Foundry) ends it as well. `tm_exit` then turns off the raster IRQ, the sprites and both SIDs, blanks the screen, selects VIC bank 0 and the default character set and jumps to `$0100`, where the stub depacks the kit again.

## Build and verification

```sh
make test
make test-vice
make test-1541
```

The CPU test compares all 50 SID registers against independent tracker fingerprints through each complete loop and four repeat bars. It checks fresh attack timing, legato counts, wipe boundaries, and all 72 poses at three lighting levels. The VICE test boots the disk, loads all 14 tracks, checks the visible pose in each scene, and verifies that menu redraws keep the PAL music clock running. The true-drive run checks boot and loading with 1541 emulation.

`make test-trackmo` starts the load unit as the trackmo does and runs its main loop with a raster IRQ every PAL frame. The IRQ plays tick for tick like the direct run, frames flip, **V** brings the next scene with its wipe and **H** the HUD. The direct run matches the PSID fingerprints through the whole Helix Foundry loop, and with `$D420` mirroring `$D400` SID 1 plays the same registers as with two chips. All 72 poses are checked at three lighting levels. After bar 84 and on **Space** the unit is back at `$0100` with the SIDs, sprites, raster IRQ and screen off. It never writes the stub, the RAM under the I/O or the atlas.

To regenerate the packed scores, pass the two original album directories to `python3 prepare_music.py`, then run `python3 encore.py /path/to/psytechno/source` to restore the Helix Foundry encore and its tracker fixture. The importer first verifies the original standalone PSIDs, then checks the repaired driver's score data against the original. `export_sids.py` reconstructs the standalone stereo files from the same packed data as the disk.
