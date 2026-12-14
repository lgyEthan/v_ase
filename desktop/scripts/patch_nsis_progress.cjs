'use strict';
/* One continuous installer progress bar, and a Cancel button that works.
 *
 * electron-builder's assisted installer removes the previous version first,
 * then copies the packed app, extracts it with Nsis7z (which resets the bar
 * and cannot be stopped), copies the files with no progress at all, and lets
 * NSIS move the bar back to its own instruction count. Cancel stays disabled.
 *
 * This adds optional hooks to two templates; assets/installer.nsh defines them:
 *
 * - installSection.nsh: `vasePrepareFiles` runs before the previous version is
 *   removed. It extracts the app into the installer's temporary folder while
 *   Cancel stays enabled, so cancelling at any point before the files are
 *   moved into place leaves the computer as it was.
 * - extractAppPackage.nsh: when the files were staged that way
 *   (VASE_STAGED_PACKAGE), the packed app is not embedded a second time and
 *   the extraction hooks only move the staged files into place. Otherwise the
 *   hooks draw the same progress bar around the template's own extraction.
 * - uninstaller.nsh: `vaseChooseAppData` runs just before electron-builder's
 *   own app data removal, so the uninstaller's "Also delete my settings"
 *   box can switch it on. It is off unless ticked, and never on in an update.
 *
 * Templates without the hooks behave exactly as before. The patch is
 * idempotent and stops the build if a template no longer matches.
 */
const fs = require('node:fs');
const path = require('node:path');

const MARK = '; v_ase progress hooks';
const STAGE_MARK = '; v_ase staged install';
const DATA_MARK = '; v_ase data choice';

function templateDirectory(projectDir) {
    const lib = path.dirname(require.resolve('app-builder-lib/package.json', { paths: [projectDir] }));
    return path.join(lib, 'templates', 'nsis');
}

function templateChanged() {
    return new Error('The electron-builder NSIS template changed; review scripts/patch_nsis_progress.cjs.');
}

function patchSource(source) {
    let text = source.replace(/\r\n/g, '\n');
    let changed = false;
    if (!text.includes(MARK)) {
        const extract = '  SetOutPath "$PLUGINSDIR\\7z-out"\n  Nsis7z::Extract "${FILE}"\n  Pop $R0\n  SetOutPath $R0\n';
        const done = '  DoneExtract7za:\n!macroend';
        if (!text.includes(extract) || !text.includes(done)) throw templateChanged();
        text = text
            .replace(extract, `  SetOutPath "$PLUGINSDIR\\7z-out"\n  ${MARK}\n  !ifmacrodef vaseExtractArchive\n    !insertmacro vaseExtractArchive "\${FILE}"\n  !else\n    Nsis7z::Extract "\${FILE}"\n  !endif\n  Pop $R0\n  SetOutPath $R0\n  !ifmacrodef vaseBeforeCopy\n    !insertmacro vaseBeforeCopy\n  !endif\n`)
            .replace(done, '  DoneExtract7za:\n  !ifmacrodef vaseAfterCopy\n    !insertmacro vaseAfterCopy\n  !endif\n!macroend');
        changed = true;
    }
    if (!text.includes(STAGE_MARK)) {
        const files = '  !insertmacro identify_package\n  !insertmacro compute_files_for_current_arch\n';
        if (!text.includes(files)) throw templateChanged();
        text = text.replace(files, `  !insertmacro identify_package\n  ${STAGE_MARK}: the packed app was already copied out\n  !ifndef VASE_STAGED_PACKAGE\n    !insertmacro compute_files_for_current_arch\n  !endif\n`);
        changed = true;
    }
    return { source: changed ? text : source, changed };
}

function patchInstallSection(source) {
    if (source.includes(STAGE_MARK)) return { source, changed: false };
    const text = source.replace(/\r\n/g, '\n');
    const uninstall = '!insertmacro uninstallOldVersion SHELL_CONTEXT\n!insertmacro handleUninstallResult SHELL_CONTEXT\n';
    if (text.split(uninstall).length !== 2 || !text.includes('!insertmacro installApplicationFiles\n')) throw templateChanged();
    const patched = text.replace(uninstall, `${STAGE_MARK}: extract while Cancel still works, before anything is removed\n!ifmacrodef vasePrepareFiles\n  !insertmacro vasePrepareFiles\n!endif\n\n${uninstall}`);
    return { source: patched, changed: true };
}

function patchUninstaller(source) {
    if (source.includes(DATA_MARK)) return { source, changed: false };
    const text = source.replace(/\r\n/g, '\n');
    const check = '  ${if} $isDeleteAppData == "1"\n';
    if (text.split(check).length !== 2 || !text.includes('  StrCpy $isDeleteAppData "0"\n')) throw templateChanged();
    const patched = text.replace(check, `  ${DATA_MARK}: the uninstaller page can switch the removal on\n  !ifmacrodef vaseChooseAppData\n    !insertmacro vaseChooseAppData\n  !endif\n\n${check}`);
    return { source: patched, changed: true };
}

function patchTemplate(projectDir = path.resolve(__dirname, '..')) {
    const directory = templateDirectory(projectDir);
    const targets = [
        [path.join(directory, 'include', 'extractAppPackage.nsh'), patchSource],
        [path.join(directory, 'installSection.nsh'), patchInstallSection],
        [path.join(directory, 'uninstaller.nsh'), patchUninstaller],
    ];
    // Check every template before writing any, so a half-patched template never ships.
    const results = targets.map(([file, patch]) => ({ file, ...patch(fs.readFileSync(file, 'utf8')) }));
    for (const { file, source, changed } of results) {
        if (changed) fs.writeFileSync(file, source);
    }
    return { files: results.map(result => result.file), changed: results.some(result => result.changed) };
}

/* 7-Zip's console program for the installer, so unpacking runs in a process
 * Cancel can stop. It is the checksum-verified copy electron-builder downloads
 * for its own use (7-Zip, GNU LGPL; its licence is copied alongside), and is
 * only run from the installer's temporary folder, never installed. On a
 * non-Windows build host the copy would not run on Windows, so the installer
 * falls back to the plugin instead (assets/installer.nsh). */
async function stageExtractor(projectDir = path.resolve(__dirname, '..'), host = process.platform) {
    const target = path.join(projectDir, '.cache', 'nsis-7za');
    fs.rmSync(target, { recursive: true, force: true });
    if (host !== 'win32') return null;
    const toolset = require.resolve('app-builder-lib/out/toolsets/7zip', { paths: [projectDir] });
    const executable = await require(toolset).getPath7za();
    fs.mkdirSync(target, { recursive: true });
    fs.copyFileSync(executable, path.join(target, '7za.exe'));
    for (const name of ['LICENSE.txt', 'COPYING']) {
        const notice = path.join(path.dirname(path.dirname(executable)), name);
        if (fs.existsSync(notice)) fs.copyFileSync(notice, path.join(target, name));
    }
    return path.join(target, '7za.exe');
}

module.exports = { patchSource, patchInstallSection, patchUninstaller, patchTemplate, stageExtractor, MARK, STAGE_MARK, DATA_MARK };

if (require.main === module) {
    const { files, changed } = patchTemplate();
    console.log(`${changed ? 'Patched' : 'Already patched'}: ${files.join(', ')}`);
}
