# Out of This World · Vortex Fullscreen

Vortex is a standalone PAL Commodore 64 music demo with 14 original darkpsy and psytechno tracks for two MOS 8580 SIDs. Six fullscreen 3D scenes move with the tracker. Kick accents light the palette and six VIC-II sprites, and scene changes sweep diagonally across the screen over one bar.

![Vortex's 14-track selection menu captured in VICE](screenshots/track-select.png)

[Download the verified PAL refinement](https://github.com/djayuffe/c64-effects-2/releases/tag/vortex-v1.0.0) · [Architecture](ARCHITECTURE.md) · [Design](DESIGN.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)

## Run the demo

Unpack the C64 ZIP, open a terminal in that folder, and run the launcher with VICE's `x64sc` on your path.

```sh
./run_demo.sh -fullscreen
```

From a source checkout, first run `make` to build the disk. The launcher selects PAL timing, two 8580s with the second chip at `$D420`, and stereo output. Set `X64` to the executable path if needed.

On a PAL C64 with 8580s at `$D400` and `$D420`, mount the included D64 in drive 8 and enter these commands.

```basic
LOAD"OUTWORLD",8,1
RUN
```

With only one SID, the demo notices at startup that `$D420` mirrors `$D400` and plays the first chip's half of every track (bass, kick and lead) on its own.

Helix Foundry also closes the full demo of [c64-effects-2](https://github.com/djayuffe/c64-effects-2), built from this repository with `make trackmo`. There **V** and **H** work as here, and **Space** ends the chapter.

| Key | Action |
| --- | --- |
| **A–N** or **↑ / ↓**, then **Return** | Select a track from the menu. The letter keys play it immediately. |
| **← / →** | Change tracks during playback. |
| **1–6** or **V** | Queue a scene on the next downbeat. **V** selects the next scene. The scene also advances automatically after eight bars. |
| **H** | Toggle the title, bar counter, beat markers, and six SID pitch meters. |
| **Space** | Pause or resume with a short volume ramp. |
| **T** | Toggle automatic playback of the next track at the end of the loop. |
| **M** | Return to the menu while the current track plays. |
| **R** | Retry the scene atlas from the menu after a graphics load error. |

## Soundtrack

The C64 ZIP includes 14 standalone stereo PSIDs. The MP3 ZIP contains the same tracks rendered with two emulated 8580s. Every newly attacked note gets two PAL ticks with its gate and envelope rates reset. The original legato and slides retain their envelopes.

| # | Darkpsy | BPM | Bars | Length | Description |
| --- | --- | ---: | ---: | ---: | --- |
| 01 | Below the Carrier | 150 | 88 | 2:20 | Hollow pulses and tight half-step movement in E Phrygian. |
| 02 | Null Mycelium | 154 | 84 | 2:11 | A ring-modulated pluck over an F♯ Locrian bass that keeps landing on the diminished fifth. |
| 03 | Graveyard Protocol | 158 | 84 | 2:07 | Staccato pulses open into a C♯ harmonic-minor hook. |
| 04 | Black Pollen | 163 | 92 | 2:16 | Octatonic plucks cut across a syncopated, filtered saw bass. |
| 05 | Night Cartography | 167 | 88 | 2:06 | Long D Phrygian dominant slides over steady sixteenth notes. |
| 06 | Mantis Circuit | 172 | 88 | 2:03 | Hard sync, octave jumps, and clipped metallic fills. |
| 07 | The Seventh Spore | 177 | 80 | 1:49 | A minor arpeggio grouped 3+3+3+3+4 against the kick. |
| 08 | Redline Sepulchre | 188 | 88 | 1:52 | A fast B Phrygian finale with chromatic riffs and sharp sync replies. |

| # | Psytechno | BPM | Bars | Length | Description |
| --- | --- | ---: | ---: | ---: | --- |
| 09 | Basalt Semaphore | 134 | 60 | 1:48 | Shortwave calls, broken offbeat bass, and minor stabs across both chips. |
| 10 | Phase Orchard | 137 | 68 | 1:59 | C Dorian plucks cycle in threes over a straight kick and rubbery filter bass. |
| 11 | Mercury Loom | 138 | 68 | 1:58 | Gliding A Phrygian dominant phrases and acid replies build to a long second drop. |
| 12 | Negative Current | 140 | 68 | 1:57 | A D♯ octatonic bass and metallic percussion drive an eight-bar broken groove. |
| 13 | Tessellated Fog | 143 | 72 | 2:01 | A low G minor haze opens into suspended pulse chords. |
| 14 | Helix Foundry | 147 | 84 | 2:17 | Tight E Phrygian bass and sync stabs lead into an eight-bar encore with acid replies and percussion fills. |

## Scenes

| Prism Engine | Vector Tunnel | Orbital Mesh |
| --- | --- | --- |
| ![Prism Engine's rotating cube](screenshots/prism-engine.png) | ![Vector Tunnel's nested rings](screenshots/vector-tunnel.png) | ![Orbital Mesh's wireframe globe](screenshots/orbital-mesh.png) |
| **1** · A shaded cube rolls above a receding grid, with two smaller cubes marking the depth. | **2** · Twisted rings expand toward the viewer in a moving tunnel. | **3** · A wireframe globe spins inside two tilted orbits. |

| Wave Matrix | Starfall Array | Helix Reactor |
| --- | --- | --- |
| ![Wave Matrix's stacked waves](screenshots/wave-matrix.png) | ![Starfall Array's moving stars](screenshots/starfall-array.png) | ![Helix Reactor's rotating double spiral](screenshots/helix-reactor.png) |
| **4** · Five perspective wave layers rise and fall on a shared grid. | **5** · Streaking stars pass through a rotating gate. | **6** · Two spiraling rails twist around a shared axis, joined by depth-sorted rungs. |

[See a diagonal wipe](screenshots/helix-reactor-wipe.png) · [See the SID pitch meters](screenshots/sid-meters.png) · Screenshots captured in VICE.

## Build and verify

Use Python 3.10 or later, ACME, and VICE's `c1541`. Install `py65` for the CPU checks.

```sh
make
make test
make test-vice
make test-1541
make trackmo        # build/vortex_tm.prg: one track (TM_TRACK, 14 by default) for the c64-effects-2 trackmo
make test-trackmo
make release
```

Set `VICE` to the path of `x64sc` if needed for the integration tests. `make test-trackmo` runs the load unit on py65 with a raster IRQ, with two SIDs and with one. The release target packages the D64, the load unit, 14 regenerated PSIDs, launcher, screenshots, and guides in `build/release/`. Run `python3 export_sids.py build/sids` to build only the PSIDs. See the [architecture guide](ARCHITECTURE.md) for the score import and verification workflow.

Vortex was split out of [c64-effects-2](https://github.com/djayuffe/c64-effects-2) with its history.
