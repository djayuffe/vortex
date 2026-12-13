# Out of This World · Vortex Fullscreen

A standalone PAL C64 music demo with 14 dual-SID darkpsy and psytechno tracks. The five 3D scenes fill the VIC-II's 40×25 display. A diagonal reveal starts on a downbeat and runs for one bar. The next scene moves as it is revealed, and its palette still responds to SID kicks.

![A diagonal reveal from Prism Engine to Vector Tunnel in VICE](wipe.png)

## Run

Run `make vortex` from the repository root with Python 3.10+, ACME and VICE's `c1541` on your path. Then run `vortex/run_demo.sh -fullscreen`. The launcher enables PAL timing, stereo, and fast virtual 1541 access. Set `X64` if `x64sc` is elsewhere.

On a PAL C64 with two 8580s at `$D400` and `$D420`, insert `build/Out_of_This_World_Vortex_Fullscreen.d64` in drive 8. Use `LOAD"OUTWORLD",8,1` and `RUN`. The geometry atlas loads once at startup. Track changes load roughly 3–4 KB of music data from the same disk.

- In the menu, use cursor up/down and Return, or choose tracks 01–14 with A–N.
- In playback, use left/right to change tracks and M to return to the menu.
- V queues a scene change for the next downbeat. Auto scene changes happen every eight bars.
- H toggles track info, beat lamps and six voice gates. Space pauses or resumes playback. T toggles autoplay at the end of a track.

## Build and verify

`make test-vortex` runs the linked 6510 program in py65 for four bars of each song. It checks the 50 SID registers against fingerprints from the original PSIDs, verifies the wipe starts on row zero, checks the unrevealed side of the screen and measures the busiest frames. The VICE integration test also boots the disk, plays all 14 selections, checks the scene changes and exercises playback controls.

```sh
python3 vortex/test/vice_test.py build/Out_of_This_World_Vortex_Fullscreen.d64 \
    build/vortex-check --symbols build/vortex.sym
```

Pass `--true-drive` for the 1541 boot-and-load check. The build generates the graphics atlas from geometry in `mesh.py`. The checked-in music assets include the shared driver banks and packed score data. `prepare_music.py` can regenerate them from the two album folders holding the original SID files and their sources.

Normal animation uses two PAL frames per image. The one-bar transition separates atlas fetch, clear and plot into three frames to keep music ticking at 50 Hz.
