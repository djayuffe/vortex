# Out of This World · Vortex Fullscreen: PAL C64 + a second SID at $D420.
# Needs Python 3.10+, ACME and VICE's c1541 on the path.
PYTHON ?= python3
VICE ?= x64sc
VERSION = $(shell cat VERSION)
DISK = build/Out_of_This_World_Vortex_Fullscreen.d64

all: $(DISK)

$(DISK): build.py art.py mesh.py demo.asm $(wildcard music/*)
	mkdir -p build
	$(PYTHON) build.py $(DISK) --symbols build/vortex.sym --program build/vortex.prg

test: $(DISK)
	$(PYTHON) test/cpu_test.py build/vortex.prg build/vortex.sym music

test-vice: $(DISK)
	$(PYTHON) test/vice_test.py $(DISK) build/vortex-check --symbols build/vortex.sym --vice $(VICE)

test-1541: $(DISK)
	$(PYTHON) test/vice_test.py $(DISK) build/vortex-1541 --symbols build/vortex.sym --vice $(VICE) --true-drive

# One track as a load unit for the full demo of c64-effects-2 (Helix Foundry closes it)
TM_TRACK ?= 14
TRACKMO = build/vortex_tm.prg

trackmo: $(TRACKMO)

$(TRACKMO): build.py art.py mesh.py demo.asm $(wildcard music/*)
	mkdir -p build
	$(PYTHON) build.py --trackmo $(TM_TRACK) $(TRACKMO) --symbols build/vortex_tm.sym

test-trackmo: $(TRACKMO)
	$(PYTHON) test/trackmo_test.py $(TRACKMO) build/vortex_tm.sym --track $(TM_TRACK)

release: $(DISK) $(TRACKMO)
	rm -rf build/release && mkdir -p build/release/vortex-$(VERSION)/screenshots
	cp $(DISK) $(TRACKMO) run_demo.sh README.md ARCHITECTURE.md DESIGN.md CHANGELOG.md LICENSE build/release/vortex-$(VERSION)/
	cp screenshots/*.png build/release/vortex-$(VERSION)/screenshots/
	$(PYTHON) export_sids.py build/release/vortex-$(VERSION)/SID
	cd build/release && zip -qr vortex-$(VERSION).zip vortex-$(VERSION)
	cp $(DISK) $(TRACKMO) build/release/
	cd build/release && sha256sum vortex-$(VERSION).zip Out_of_This_World_Vortex_Fullscreen.d64 vortex_tm.prg > SHA256SUMS
	ls -l build/release

run: $(DISK)
	./run_demo.sh

clean:
	rm -rf build generated generated_tm

.PHONY: all test test-vice test-1541 trackmo test-trackmo release run clean
