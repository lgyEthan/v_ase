# Desktop icon source

Open `castle.vase` in v_ase to edit the castle, figure and flag. Render the
square artwork with `capture_logo` in `scripts/capture_readme_screenshots.py`,
then run `python desktop/scripts/build_icons.py` to encode the platform icons.

## Document icons

`document.svg` is the editable vector document silhouette with the unchanged
castle PNG inset. A teal VASE footer denotes projects; a slate ATOM footer
identifies structure files. These are separate from the full castle app icon.
Run `python desktop/scripts/build_document_icons.py` (Playwright Chromium and
Pillow) to regenerate PNG/ICNS/ICO variants. It embeds the original PNG without
network access or AI modification. File associations use Mac Alternate rank and
Windows OpenWithProgids for structures; regenerate Windows registration with
`python desktop/scripts/generate_file_associations.py` and validate `--check`.

Registration follows [Microsoft Open With guidance](https://learn.microsoft.com/en-us/windows/win32/shell/how-to-include-an-application-on-the-open-with-dialog-box) and keeps user-chosen defaults intact.
