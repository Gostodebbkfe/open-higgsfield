#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="$ROOT/.venv/bin/python"
SITE="$($PY -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
STUBS="$SITE/bpy/stubs"
LIB="$SITE/bpy/lib"
if [ ! -f "$STUBS/libGL.so.1" ]; then
  mkdir -p "$STUBS"
  cp "$ROOT/scripts/kwid-video/stubs.c" "$STUBS/stubs.c"
  for lib in libXrender.so.1 libXfixes.so.3 libXi.so.6 libxkbcommon.so.0 libSM.so.6 libICE.so.6 libGL.so.1; do
    gcc -shared -fPIC -O2 -Wl,-soname,"$lib" -o "$STUBS/$lib" "$STUBS/stubs.c"
  done
fi
export LD_LIBRARY_PATH="$STUBS:$LIB:${LD_LIBRARY_PATH:-}"
exec "$PY" "$ROOT/scripts/kwid-video/render.py" "$@"
