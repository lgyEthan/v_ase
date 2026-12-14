# Install the desktop app

[Browse all 65 illustrated steps in English and Korean](tutorial.md).

Use v_ase on macOS or Windows without installing Python. The desktop app includes
the scientific tools and uses your system's file dialogs and keyboard shortcuts.

## Choose a download

Choose the installer for your processor, or use the ZIP to run a copy from a
folder you own. You can also browse the [desktop releases on GitHub](https://github.com/lgyEthan/v_ase/releases).

| Your computer | Version | Installer | ZIP |
| --- | --- | --- | --- |
| Apple silicon Mac (M-series), macOS 15+ | v0.6.4 | [DMG][mac-arm64.dmg] | [ZIP][mac-arm64.zip] |
| Intel Mac, macOS 15+ | v0.6.4 | [DMG][mac-x64.dmg] | [ZIP][mac-x64.zip] |
| Windows 10/11, Intel or AMD 64-bit | v0.6.4 | [EXE][win-x64.exe] | [ZIP][win-x64.zip] |

On a Mac, **Apple menu → About This Mac** shows your chip or processor.
Windows users can check **Settings → System → About → System type**.
There is no native Windows ARM or 32-bit build. For Linux, or a compatible
Python environment on another system, use [Python installation](installation.md#python-installation).

## Install on macOS

1. Download and open the matching `.dmg` file.
2. Quit v_ase and let any renders finish. If the disk image contains
   **Install v_ase.pkg**, open it. The installer updates **v_ase.app** in
   **Applications**. Select **Cycles renderer** if you want offline rendering.
   Review your choices before clicking **Install** and authorize the installation
   when macOS asks.
3. If the disk image instead contains **v_ase.app**, drag it to **Applications**.
4. Eject the image. For a package install, open **v_ase.app** in **Applications** and choose
   **File → Open** (`Command+O`).

To add Cycles later, quit v_ase, run **Install v_ase.pkg** again and check
**Cycles renderer**. Leaving the box unchecked keeps an installed renderer. Reopen the app and choose **Render → Renderer → Cycles**. A separate
Blender installation is unnecessary.

## Install on Windows

1. Download and run the Windows installer from the table above.
2. Choose a dedicated application folder. You can cancel while the installer
   unpacks its files. The final replacement step runs to completion.
3. Open **v_ase** from the Start menu.
4. Choose **File → Open** (`Ctrl+O`) to open your structure or project.

The Windows installer is currently unsigned, so SmartScreen may show
**Windows protected your PC**. If you downloaded it from the release above,
**More info → Run anyway** may be available. If your organisation blocks it,
ask your administrator; do not disable Windows protection.

## Learn with the guided tutorial

The first time v_ase starts, and after an update that adds tutorial steps, a
card offers a short guided tour. **Start tutorial** opens it in a separate
window with its own sample structures, so your documents are never changed.
Follow the highlight as it moves from one control to the next. For example,
when you drop a file, the guide points to **Open** in the file dialog.
**Show me** demonstrates the actions. **Next** works even if you skip a
task. Completed controls lose their highlight so you can inspect the result.
**×** folds the guide above the lower-left category bar. Click there to
reopen it, or move to a new step to bring the guide back automatically. If a step needs a different renderer or a panel you have
hidden, the card offers a button to restore it.

Begin with **View & camera**, then try atom appearance and editing. Use the
numbered bar at the bottom to jump to any category and step. **Show me** moves
a pointer through the controls and displays the keys it uses.

Under **Advanced tools**, import the three CHGCAR files into the same
document. Each folder gets a check as its file loads. Combine the densities,
inspect the isosurface, then open a **2D slice** through the adsorption site.

In **Place atoms and molecules in a cell**, try 20 water molecules in the
whole cell. Scroll down the right panel to **Place molecules**. Look for
molecules between the Cu layers. The whole cell includes the slab. In the
next example use **Allow** to select space above a four-layer Cu(111) slab
and **Reject** to exclude a patch. Try 100 oxygen atoms and up to 150 steps
of Repulsion. You can change the count and CPU threads. Compare the
[orange relaxation track and the source movie](trajectories.md#timeline-controls).

**Displacements between frames** follows an eight-frame C₆₀ contraction.
In **Distances, angles & dihedrals**, trace a path around a ferrocene ring.
In **Prepare an initial path for NEB**, drag two optimized structures into
one trajectory and [interpolate the path](trajectories.md#prepare-an-initial-path-for-neb).

In **Tutorial → Basics → 4. Files, tabs & playback**, drag `ferrocene.traj`
into the viewport and click **Open**.
Click `C60_relax_01.xyz` in the sample window, then hold **Shift** and
click `C60_relax_08.xyz`. Drag any selected row onto the viewport.
Choose **One trajectory**, check the order
from 01 to 08 and click **Open trajectory**. If you cancel, the files stay
selected so you can drag them again.

C₆₀ opens in its own tab beside ferrocene. Switch to another tab, then press
**Next** to return to C₆₀. Click **Play**
and use the loop icon to repeat playback. Drag the timeline slider to compare
individual frames. Use **+** to open an empty document. Click another tab
or press **Command+Option+←/→** on Mac or **Ctrl+Alt+←/→** on Windows.

To edit a single structure, right-click its dot on the timeline and select
**Copy frame … to new tab**. Check the frame number in the menu. Right-click
in the viewport to copy the current frame. Editing the new tab preserves
the atom count and order in the original movie.

In **Edit structure**, select the ten atoms in the upper ring of ferrocene.

1. Press **G**, move the mouse back and forth, then click to place the ring.
2. Press **R**, move the mouse in an arc and click. The default pivot,
   **Selection centroid**, is the average position of those ten atoms.
   To see the ring from above, press **Z** before **R**. Pressing **Z** after
   **R** locks the rotation to the Z axis.
3. Under **Build → Transform → Pivot**, choose **Active atom (last selected)**.
   Press **Esc** to return focus to the viewport. Keep the ring selected and
   **Shift**-click Fe. Press **R** and move the mouse. Watch the ring swing
   around Fe, then click to keep the new angle.
4. Press **S** and move the pointer toward and away from the pivot. Click
   when the spacing looks right. The atom radii and cell stay unchanged.

:::{tip}
For an exact angle, use **R → Y → 30 → Enter**. For a 10% expansion, use
**S → 1.1 → Enter**. Both inputs are optional.
:::

**G**, **R** and **S** switch the right panel to **Build → Transform** without
opening a hidden panel. **Esc** cancels a preview and shows those controls.
The toolbar tools stay selected between drags. Click **Select** to resume
selecting atoms. A zero increment allows continuous motion.

- Close a category preview with **×** to start its first step. Use **Back** at
  the first step to revisit the preceding category. During a step, **×** collapses the instructions.
  Click the small guide to restore them. Choose **Exit tutorial** beside the
  progress bar to leave.
- Each category opens with a short preview of what it covers and the sample it
  loads. **Next** / **Prev** move between steps; **Skip category** jumps to the
  next topic and **Previous category** goes back. The progress bar is docked
  along the bottom of the window, so it never covers a control. It shows the
  category and step; click its label or a category number to pick any step
  of that category.
- The card keeps its place relative to the window and the highlighted
  control when you move or resize the tutorial window.
- When you finish or close the tutorial, its window stays open with the sample
  documents so you can keep exploring.
- **Skip tutorial** marks all steps as seen. **Continue tutorial** resumes at
  the first unfinished step from your last position, returning to earlier
  unfinished steps when needed.
- Replay any time from the **Tutorial** menu: **Continue tutorial**,
  **Restart from the beginning**, or one category under **Basics** or
  **Advanced tools**. In a browser, use the **⋯** document menu ▸ **Tutorial**.

Use **Advanced tools** to change bond styles, compare the images in a
repeated cell or move an RDF plot into the viewport. In **Planar average
of a grid**, move across the Cu(111) potential plot to preview each plane
in the cell. Click to pin a plane. To remove it, hover near its vertical line
and click the minus sign. In **Charge density difference**, import and name
three CHGCAR files, then subtract the slab and molecule densities from the
combined system and adjust the resulting isosurface.

## Interface language

v_ase starts in English. To change it, open **Settings** (desktop: **Settings…**
in the menu bar, Ctrl+, on Windows and Linux, ⌘, on macOS; browser: **⋯ ▸
Preferences ▸ Settings…**) and choose **English**, **한국어** or **Follow system**
under **General ▸ Language**. The change applies at once to every open window,
the tutorial and, in the desktop app, the menu bar.

**Tutorial language** is separate. By default it is **Same as interface**; choose
**English** or **한국어** to read the tutorial in that language whatever the
interface uses. The tutorial window has the same choice on its card and its
progress bar.
Names of buttons and menus inside the tutorial always match the screen. Renderer names and
established scientific terms such as Isosurface and Isovalue stay in English.
File formats, saved projects and the Python, CLI and AI interfaces do not
depend on the language.

## Open your files

Use **File → Open**, or drag a file into the editor. v_ase reads structures such
as `.xyz`, `.extxyz`, `.vasp`, `.cif` and `.traj`, as well as its own `.vase`
projects. [Supported formats](formats.md).

A `.vase` project restores its saved view, appearance, frame and Edit/View mode.
It opens in a new tab when you are already working on another document.
Structure files also default to **Open in new tab** when a document is open.
Replacing the current structure or adding frames to its trajectory requires an
explicit choice. An empty document needs no destination choice.

Select several files in Finder and press **Command+O**, or in Windows Explorer
and press **Enter** (after choosing v_ase as their opener). v_ase uses one window
and offers **Separate tabs** or **One trajectory**. To extend an open
document, drop files on its viewport and select **Append to current tab**. File → Open also accepts
multiple files. The confirmation names the number of new tabs, for example
**Open 15 tabs**. One trajectory combines every file's frames into one new tab.
Check the listed tab or trajectory order; use the arrows to rearrange it.
A combined trajectory is a new unsaved document, never a replacement for a source file.

Use **Save** (`Command/Ctrl+S`) to save a project and **Save As**
(`Command/Ctrl+Shift+S`) to make a separate copy. [Saving and sharing](save-projects.md).
For calculations, **File → Export POSCAR…** and **File → Export ASE Pickle…**
write the structure with its real elements; display labels are not exported.

## Open .vase by default

If double-clicking a `.vase` file does not open v_ase, choose the app once in
your operating system:

### macOS file association

1. In Finder, select a `.vase` file and press `Command+I` for **Get Info**.
2. Under **Open with**, choose **v_ase**. If needed, choose **Other…** and
   select it from Applications.
3. Click **Change All…** to use v_ase for other `.vase` files.

### Windows file association

1. Right-click a `.vase` file and choose **Open with → Choose another app**.
2. Select **v_ase**, or browse to the installed `v_ase.exe` if it is not listed.
3. Choose **Always**, or **Always use this app** on Windows 10.

Choose the installed application, not the downloaded installer.

## Open .vasp and other structure files

Supported structure types appear under macOS **Recommended Applications** and
Windows **Open with** while keeping their existing default application. To change one,
use the same **Open with** steps on a file of that type. You can also use
**Open with** just once without changing its default.

For extensionless `POSCAR` or `CONTCAR`, use **File → Open**. If the reader is
not recognised, choose **POSCAR / CONTCAR** in the import dialog.
Keep ordinary HTML files associated with your browser; use v_ase's **File → Open**
for an editable v_ase HTML project.

## Settings

**Settings…** (Ctrl+, / ⌘,) opens one window for app-wide choices:

- **General**: interface language and tutorial language.
- **Appearance**: System, Light or Dark, and the Graphite, Slate, Stone or Moss
  palette. These color the interface only.
- **Viewport defaults**: projection, background, viewport rendering, atom
  smoothness, anti-aliasing, Cartesian axes and grid for new documents and
  tabs. Open tabs keep their look; **Apply to this tab** copies the defaults to
  the current one, **Use this tab's look** saves the current tab's appearance,
  lighting and framing as the default, and **Restore v_ase defaults** (press
  twice) goes back to the built-in look.

Everything applies at once, with no Save button, and reaches every open window.
**Help → About this runtime** shows the version of the running app.

## Work with documents

Use the **+** button to create a tab. Drag a tab below the tab bar to move it to
its own window, or choose **File → Move tab to new window**.
Drag a document window by its title bar to align an edge with a nearby v_ase
window on the same display. Keep dragging to release the alignment.

`Command+W` on Mac or `Ctrl+W` on Windows closes the active document. Closing
the last document leaves an empty tab. Press the shortcut again to close the
window. Closing the last window quits the app. Unsaved changes offer **Save**,
**Discard** or **Cancel**. [Workspace](workspace.md) · [All shortcuts](shortcuts.md).

## Update or uninstall

To update, quit v_ase and download the newer installer from
[GitHub Releases](https://github.com/lgyEthan/v_ase/releases).
On Mac, quit the app and run the matching installer. A copy in
`/Applications/v_ase.app` updates in place. The installer leaves your personal
settings and tutorial progress in your Library. If it reports another copy in
`/Applications/v_ase/v_ase.app`, move that copy to a safe location first. On Windows, run the new installer.
Keep your projects outside the application folder. There are no automatic updates.

For a Mac package installation, choose **v_ase → Uninstall v_ase…** or open
**Applications → v_ase → Uninstall v_ase** in Finder. You can eject the DMG
after installation.

1. Save open work and finish any renders. Select the components to remove.
   To remove just Cycles, clear the app and cache selections.
2. Review the estimated space and the selected items. App and packaged
   renderer changes affect everyone on this Mac. Presets, preferences and
   tutorial progress belong to your account and are kept by default.
3. Confirm removal and authorize system changes when prompted. If you keep
   the packaged renderer, the uninstaller stays available in Applications.

Your project files, exported presets and external renderers stay in place.
If a package file has changed, the uninstaller stops so you can inspect it.
For a drag-installed app, move the app to Trash.

On Windows, remove the app through **Settings → Apps**. A separate Python
or Jupyter installation is unaffected.

The Windows uninstaller asks whether to also delete your settings and
downloaded data: preferences, tutorial progress, caches and a Cycles renderer
downloaded from the app, all in `%APPDATA%\v_ase\`. It shows their size. They
are kept unless you tick the box, so installing v_ase again picks up where you
left off. A normal update keeps these settings. Store projects outside the
installation and profile folders. Uninstalling removes the installation folder
and choosing the extra cleanup also removes the profile folder. For a silent uninstall that also removes them, run
`"Uninstall v_ase.exe" /S --delete-app-data` from the install folder.

## Run from a ZIP

Choose a ZIP from the table above and extract it. On Mac, move **v_ase.app** to
Applications. If that folder requires administrator access, you can move the app
to `~/Applications` or another folder you own and open it there. On Windows, run
**v_ase.exe** from the extracted folder with its adjacent files.
The Windows ZIP does not create Start-menu entries or file associations.

## Python, Jupyter and agents

Use a separate [Python installation](installation.md#python-installation) for
Jupyter or custom calculators. Exchange complete documents with the desktop app
using `.vase` files. Python and ASE are already included in the desktop app;
Blender is only needed if you want to run a [Blender export](export-structures.md#blender).

To connect an agent to your open desktop document, use
**Help → Copy agent connection URL** and follow the [connection guide](ai-cli.md).

## Diagnostics

If the app does not open, check that the download matches your computer.
On Mac, launch the Applications copy after ejecting the DMG. On Windows,
reinstall or extract the whole ZIP rather than copying only the executable.

For other problems, include **Help → About this runtime**, your OS version and
the error message in a [bug report](https://github.com/lgyEthan/v_ase/issues).
If a log is requested, `backend.log` is in:

- Mac: `~/Library/Application Support/v_ase/`
- Windows: `%APPDATA%\v_ase\`

Check logs for private paths before sharing them.

[mac-arm64.dmg]: https://github.com/lgyEthan/v_ase/releases/download/v0.6.4/v_ase-0.6.4-mac-arm64.dmg
[mac-arm64.zip]: https://github.com/lgyEthan/v_ase/releases/download/v0.6.4/v_ase-0.6.4-mac-arm64.zip
[win-x64.exe]: https://github.com/lgyEthan/v_ase/releases/download/v0.6.4/v_ase-0.6.4-win-x64.exe
[win-x64.zip]: https://github.com/lgyEthan/v_ase/releases/download/v0.6.4/v_ase-0.6.4-win-x64.zip
[mac-x64.dmg]: https://github.com/lgyEthan/v_ase/releases/download/v0.6.4/v_ase-0.6.4-mac-x64.dmg
[mac-x64.zip]: https://github.com/lgyEthan/v_ase/releases/download/v0.6.4/v_ase-0.6.4-mac-x64.zip
