# Changelog

All notable changes to Out of This World · Vortex Fullscreen. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.0] - 2026-12-13

The first release as a repository of its own (split out of [djayuffe/c64-effects-2](https://github.com/djayuffe/c64-effects-2) with its history).

### Added

- One D64 for a PAL C64 with a second SID at `$D420`: 14 darkpsy and psytechno tracks (134–188 BPM), each on both SIDs, from Below the Carrier to Helix Foundry.
- Six full-screen 3D scenes from 4 × 4-dot character cells (Prism Engine, Vector Tunnel, Orbital Mesh, Wave Matrix, Starfall Array, Helix Reactor), 66 precomputed frames in a 22710-byte atlas loaded once at boot into RAM under the KERNAL and the I/O.
- Scene changes on the downbeat every eight bars (or on V) with a one-bar diagonal reveal that follows the driver's row; the incoming scene moves while it is revealed.
- Kick lighting from both SIDs: the palette brightens in three steps and fades over eight frames, the border pulses.
- Menu with track selection (cursor keys, Return, A–N), playback keys (left / right, M, V, H, Space, T), a HUD with track, BPM, beat lamps and the six voice gates, and autoplay.
- Helix Reactor (twisting 3D rails) and the eight-bar Helix Foundry encore (new lead, acid replies, percussion fills; 84 bars in all).
- `test/cpu_test.py`: the linked program on py65, four bars of every track and Helix Foundry's whole loop against SID register fingerprints of the original PSIDs, wipe checks and the busiest frame. `test/vice_test.py`: the real disk in VICE, all 14 tracks, scene changes and keys, and a true-drive boot.
- `prepare_music.py` and `encore.py` regenerate the music assets bit for bit from the album sources.
- Standalone build: `make`, `make test`, `make test-vice`, `make test-1541`, `make run`; `run_demo.sh` finds the disk in `build/`.
- README, ARCHITECTURE.md, DESIGN.md, this changelog.

[Unreleased]: https://github.com/djayuffe/vortex/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/djayuffe/vortex/releases/tag/v1.0.0
