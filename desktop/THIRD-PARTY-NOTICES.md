# Desktop third-party notices

v_ase source and its license are available from the versioned GitHub release.
The scientific package embedded in the app matches that release's PyPI wheel.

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
- Video export uses a separately installed FFmpeg command-line executable.
  The embedded Python runtime has no FFmpeg command-line encoder. Electron
  includes multimedia libraries covered by `LICENSES.chromium.html`.

The source repository documents the packaging procedure and the licenses for
example structures, screenshots and figures.
