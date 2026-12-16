# Desktop third-party notices

The v_ase repository contains its source code and license.

- On macOS builds that include the optional Cycles engine, see
  `cycles-optional/cycles-addon.json` for the engine revision and dependency
  versions, `cycles-optional/LICENSES/` for notices and
  `cycles-optional/source/` for source materials.

- Electron and Chromium notices ship as `LICENSE.electron.txt` and
  `LICENSES.chromium.html` in the application layout. Their exact Electron
  version is declared in the release's `desktop/package-lock.json`. [Electron source](https://github.com/electron/electron)
- The embedded Python runtime's `third-party-python.json` records its build
  release, original archive digest, Python package versions, license declarations
  and paths to installed notices. It also records the version-specific source
  archives and digests for ASE, matscipy and certifi. Copies of these archives
  ship in `python/third-party-sources/`. Notice paths in that file
  are relative to the Python directory.
- macOS ships the relocatable Vulkan loader in the Electron framework. See
  `graphics/SOURCE.txt` and `graphics/LICENSES/` for the exact revisions,
  archive digests and notices. Intel runtime builds use OpenSSL when building
  the pinned cryptography package. [OpenSSL source and licensing](https://openssl-library.org/source/)
- The local browser application includes Three.js and pako. Their respective MIT
  and zlib texts ship in `v_ase/static/vendor/`.
- The video encoder in `video/` combines FFmpeg and x264 under GPL v2 or
  later. The directory includes the corresponding source archives, license
  texts, build script and configuration.
- The Windows installer unpacks the app with 7-Zip (GNU LGPL, with the unRAR
  restriction and BSD parts described in its license). It is used only during
  installation and is not installed. [7-Zip source and license](https://www.7-zip.org/)

The source repository documents the packaging procedure and the licenses for
example structures, screenshots and figures.

### Local order analysis on macOS and Windows

Local crystallinity uses freud-analysis with parsnip-cif, more-itertools and
rowan for Voronoi neighborhoods. For PTM the bundled CPython runs mdapy
2.2.1 with a separate copy of NumPy 2 and Polars. The unmodified mdapy
source is included in python/third-party-sources under MPL 2.0.
Package metadata, versions and license paths are in python/third-party-python.json.
