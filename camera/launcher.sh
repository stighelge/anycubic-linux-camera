#!/bin/bash
# SPDX-License-Identifier: MIT
# Start Anycubic Slicer Next (AUR: anycubicslicernext-bin) with the camera add-on.
set -eu
here=@LIBDIR@
app=${ACNEXT_APP:-/opt/AnycubicSlicerNext}
plain=${ACNEXT_PLAIN:-/usr/bin/AnycubicSlicerNext}

cache="${XDG_CACHE_HOME:-$HOME/.cache}/acnext-camera"
install -d -m 700 "$cache"

# The slicer takes over this process ID, so the helper stops together with it.
exec 3< <(exec python3 -I "$here/bridge.py" $$ "$here/agora.js" 2>"$cache/events.log")
if ! read -r -t 5 -u 3 AC2_ENDPOINT; then
  exec 3<&-
  echo 'Camera helper did not start. Starting the slicer without it.' >&2
  exec "$plain" "$@"
fi
exec 3<&-
export AC2_ENDPOINT AC2_SCRIPT="$here/camera.js"

# Same environment as the launcher in anycubicslicernext-bin.
export LD_LIBRARY_PATH="$app/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export __EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json
export WEBKIT_DISABLE_DMABUF_RENDERER=0 WEBKIT_DISABLE_COMPOSITING_MODE=0
export WEBKIT_DMABUF_RENDERER_FORCE_SHM=1
export LD_PRELOAD="$here/camera.so:$app/lib/acnext-workbench-fix.so:$app/lib/acnext-login-render-fix.so"
exec "$app/usr/bin/AnycubicSlicerNext" "$@"
