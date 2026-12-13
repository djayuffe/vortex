# Out of This World · Vortex Fullscreen: PAL C64 + a second SID at $D420.
# Needs Python 3.10+, ACME and VICE's c1541 on the path.
PYTHON ?= python3
DISK = build/Out_of_This_World_Vortex_Fullscreen.d64

all: $(DISK)

$(DISK): build.py art.py mesh.py demo.asm $(wildcard music/*)
	mkdir -p build
	$(PYTHON) build.py $(DISK) --symbols build/vortex.sym --program build/vortex.prg

test: $(DISK)
	$(PYTHON) test/cpu_test.py build/vortex.prg build/vortex.sym music

test-vice: $(DISK)
	$(PYTHON) test/vice_test.py $(DISK) build/vortex-check --symbols build/vortex.sym

run: $(DISK)
	./run_demo.sh

clean:
	rm -rf build generated

.PHONY: all test test-vice run clean
