# SPDX-License-Identifier: MIT
PREFIX ?= /usr
LIBDIR = $(PREFIX)/lib/anycubic-linux-camera
AGORA ?= agora.js
CFLAGS ?= -O2 -Wall -Wextra

camera.so: camera/workbench.c
	$(CC) $(CFLAGS) -fPIC -shared -o $@ $< $$(pkg-config --cflags webkit2gtk-4.1) $(LDFLAGS) -ldl

check: camera.so
	node --check camera/camera.js
	node --check camera/receiver.js
	bash -n camera/launcher.sh
	node tests/adapter.mjs
	python3 -I tests/unit.py

# Optional: real headless Chromium with a drawn test picture instead of a printer.
check-browser:
	python3 -I tests/pipeline.py $(AGORA)

install: camera.so
	install -Dm755 camera.so $(DESTDIR)$(LIBDIR)/camera.so
	install -Dm644 -t $(DESTDIR)$(LIBDIR) camera/bridge.py camera/camera.js camera/receiver.js camera/receiver.html
	install -Dm644 $(AGORA) $(DESTDIR)$(LIBDIR)/agora.js
	install -d $(DESTDIR)$(PREFIX)/bin
	sed 's|@LIBDIR@|$(LIBDIR)|' camera/launcher.sh > $(DESTDIR)$(PREFIX)/bin/anycubic-slicer-next-camera
	chmod 755 $(DESTDIR)$(PREFIX)/bin/anycubic-slicer-next-camera
	install -Dm644 -t $(DESTDIR)$(PREFIX)/share/applications camera/anycubic-slicer-next-camera.desktop
	install -Dm644 -t $(DESTDIR)$(PREFIX)/share/licenses/anycubic-linux-camera LICENSE

.PHONY: check check-browser install
