'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const { patchSource, patchInstallSection, patchUninstaller, stageExtractor, MARK, STAGE_MARK, DATA_MARK } = require('../scripts/patch_nsis_progress.cjs');

const root = path.resolve(__dirname, '..');
const template = [
    '!macro extractEmbeddedAppPackage',
    '  !insertmacro identify_package',
    '  !insertmacro compute_files_for_current_arch',
    '  !insertmacro decompress',
    '!macroend',
    '',
    '!macro extractUsing7za FILE',
    '  Push $OUTDIR',
    '  CreateDirectory "$PLUGINSDIR\\7z-out"',
    '  ClearErrors',
    '  SetOutPath "$PLUGINSDIR\\7z-out"',
    '  Nsis7z::Extract "${FILE}"',
    '  Pop $R0',
    '  SetOutPath $R0',
    '',
    '  DoneExtract7za:',
    '!macroend',
    '',
].join('\n');

test('installer extraction gains optional progress hooks exactly once', () => {
    const { source, changed } = patchSource(template);
    assert.equal(changed, true);
    assert.ok(source.includes(MARK));
    assert.match(source, /!ifmacrodef vaseExtractArchive\n\s+!insertmacro vaseExtractArchive "\$\{FILE\}"\n\s+!else\n\s+Nsis7z::Extract "\$\{FILE\}"/);
    assert.match(source, /!ifmacrodef vaseBeforeCopy/);
    assert.match(source, /DoneExtract7za:\n\s+!ifmacrodef vaseAfterCopy/);
    // The stack contract is unchanged: the saved $OUTDIR is still restored.
    assert.match(source, /!endif\n\s+Pop \$R0\n\s+SetOutPath \$R0/);
    // A staged install does not embed the packed app a second time.
    assert.match(source, /identify_package\n.*v_ase staged install.*\n\s+!ifndef VASE_STAGED_PACKAGE\n\s+!insertmacro compute_files_for_current_arch\n\s+!endif/);
    assert.deepEqual(patchSource(source), { source, changed: false });
});

test('a template patched by the previous build gains the staging hook too', () => {
    const old = patchSource(template).source.replace(/  ; v_ase staged install[^\n]*\n  !ifndef VASE_STAGED_PACKAGE\n    (!insertmacro compute_files_for_current_arch)\n  !endif\n/, '  $1\n');
    assert.ok(old.includes(MARK) && !old.includes(STAGE_MARK));
    const { source, changed } = patchSource(old);
    assert.equal(changed, true);
    assert.equal(source.split(MARK).length, 2);
    assert.ok(source.includes(STAGE_MARK));
});

const section = [
    '!insertmacro setLinkVars',
    '!insertmacro uninstallOldVersion SHELL_CONTEXT',
    '!insertmacro handleUninstallResult SHELL_CONTEXT',
    '',
    'SetOutPath $INSTDIR',
    '!insertmacro installApplicationFiles',
    '',
].join('\n');

test('files are unpacked before the previous version is removed', () => {
    const { source, changed } = patchInstallSection(section);
    assert.equal(changed, true);
    const prepare = source.indexOf('!insertmacro vasePrepareFiles');
    assert.ok(prepare > 0 && prepare < source.indexOf('!insertmacro uninstallOldVersion SHELL_CONTEXT'));
    assert.ok(source.indexOf('!ifmacrodef vasePrepareFiles') < prepare);
    assert.deepEqual(patchInstallSection(source), { source, changed: false });
    assert.throws(() => patchInstallSection(section.replace('SHELL_CONTEXT\n!insertmacro handle', 'HKEY_CURRENT_USER\n!insertmacro handle')), /template changed/);
});

const uninstallSection = [
    '  Var /GLOBAL isDeleteAppData',
    '  StrCpy $isDeleteAppData "0"',
    '',
    '  ${if} $isDeleteAppData == "1"',
    '    RMDir /r "$APPDATA\\${APP_FILENAME}"',
    '  ${endif}',
    '',
].join('\n');

test('the uninstaller page can switch on app data removal, after the variable is reset', () => {
    const { source, changed } = patchUninstaller(uninstallSection);
    assert.equal(changed, true);
    const hook = source.indexOf('!insertmacro vaseChooseAppData');
    assert.ok(source.indexOf('StrCpy $isDeleteAppData "0"') < hook);
    assert.ok(hook < source.indexOf('${if} $isDeleteAppData == "1"'));
    assert.ok(source.includes(DATA_MARK));
    assert.deepEqual(patchUninstaller(source), { source, changed: false });
    assert.throws(() => patchUninstaller(uninstallSection.replace('== "1"', '== 1')), /template changed/);
});

test('settings and downloaded data are kept unless the box is ticked, and always in an update', () => {
    const script = fs.readFileSync(path.join(root, 'assets/installer.nsh'), 'utf8').replace(/\r\n/g, '\n');
    const welcome = script.slice(script.indexOf('!macro customUnWelcomePage'), script.indexOf('!macroend', script.indexOf('!macro customUnWelcomePage')));
    assert.ok(welcome.indexOf('MUI_UNPAGE_WELCOME') < welcome.indexOf('UninstPage custom un.vaseDataPage un.vaseDataPageLeave'));
    const page = script.slice(script.indexOf('Function un.vaseDataPage\n'), script.indexOf('FunctionEnd', script.indexOf('Function un.vaseDataPage\n')));
    // Skipped in an update, and when there is nothing to keep.
    assert.ok(page.indexOf('${if} ${isUpdated}') < page.indexOf('nsDialogs::Create'));
    assert.match(page, /\$\{ifNot\} \$\{FileExists\} "\$R9\\\*\.\*"\n\s+Abort/);
    // Unticked unless the person ticked it before going Back.
    assert.match(page, /\$\{if\} \$vaseRemoveData == "1"\n\s+\$\{NSD_Check\} \$vaseDataBox/);
    const choose = script.slice(script.indexOf('!macro vaseChooseAppData'), script.indexOf('!macroend', script.indexOf('!macro vaseChooseAppData')));
    assert.match(choose, /\$\{if\} \$vaseRemoveData == "1"\n\s+\$\{andIfNot\} \$\{isUpdated\}\n[^]*StrCpy \$isDeleteAppData "1"/);
    assert.doesNotMatch(choose, /RMDir|Delete /);
});
test('a changed electron-builder template stops the build instead of shipping a stale patch', () => {
    assert.throws(() => patchSource(template.replace('Nsis7z::Extract', 'Nsis7z::ExtractNew')), /template changed/);
    assert.throws(() => patchSource(template.replace('compute_files_for_current_arch', 'compute_files')), /template changed/);
});

test('installer script defines every hook and the art it loads exists for each scale', () => {
    const script = fs.readFileSync(path.join(root, 'assets/installer.nsh'), 'utf8');
    for (const hook of ['vaseExtractArchive', 'vaseBeforeCopy', 'vaseAfterCopy', 'vaseInstallProgress', 'vasePrepareFiles', 'vaseCancelPoint']) {
        assert.match(script, new RegExp(`!macro ${hook}\\b`));
    }
    assert.match(script, /ManifestDPIAware true/);
    const scales = [...script.matchAll(/vase-\$\{KIND\}-(\d+)\.bmp/g)].map(match => match[1]);
    assert.ok(scales.length >= 6);
    for (const kind of ['sidebar', 'header']) {
        for (const scale of scales) {
            assert.ok(fs.existsSync(path.join(root, `assets/installer-art/${kind}-${scale}.bmp`)), `${kind}-${scale}.bmp`);
        }
    }
});

test('Cancel works while unpacking and cleans up after itself', () => {
    const script = fs.readFileSync(path.join(root, 'assets/installer.nsh'), 'utf8').replace(/\r\n/g, '\n');
    const welcome = script.slice(script.indexOf('!macro customWelcomePage'), script.indexOf('!insertmacro MUI_PAGE_WELCOME'));
    assert.match(welcome, /!define MUI_CUSTOMFUNCTION_ABORT vaseOnUserAbort/);
    assert.match(script, /!define MUI_PAGE_CUSTOMFUNCTION_LEAVE vaseInstFilesLeave/);
    // The abort handler runs on the window's thread while the install runs on
    // another, so it must not touch shared registers, the stack or plugins.
    const handler = script.slice(script.indexOf('Function vaseOnUserAbort'), script.indexOf('FunctionEnd', script.indexOf('Function vaseOnUserAbort')));
    assert.doesNotMatch(handler, /\$R?\d\b|\bPush\b|\bPop\b|::/);
    // Request first, then check the stage; the install leaves stage 1 first and checks again.
    assert.ok(handler.indexOf('StrCpy $vaseCancel 1') < handler.lastIndexOf('StrCmp $vaseStage 1'));
    const prepare = script.slice(script.indexOf('!macro vasePrepareFiles'), script.indexOf('!macroend', script.indexOf('!macro vasePrepareFiles')));
    const extract = prepare.indexOf('Call vaseExtractStaged');
    assert.ok(prepare.indexOf('EnableWindow $vaseCancelButton 1') < extract);
    const commit = prepare.indexOf('StrCpy $vaseStage 2');
    assert.ok(extract < commit && commit < prepare.indexOf('EnableWindow $vaseCancelButton 0'));
    assert.ok(prepare.lastIndexOf('!insertmacro vaseCancelPoint') > commit);
    const cancel = script.slice(script.indexOf('Function vaseCancelInstall'), script.indexOf('FunctionEnd', script.indexOf('Function vaseCancelInstall')));
    for (const step of ['Call vaseStopExtractor', 'vaseRemoveFolder \"$PLUGINSDIR\\7z-out\"', 'Delete \"$vaseArchive\"', 'RMDir \"$INSTDIR\"', 'Quit']) {
        assert.ok(cancel.includes(step), step);
    }
    assert.ok(cancel.indexOf('Call vaseStopExtractor') < cancel.indexOf('vaseRemoveFolder'));
    assert.doesNotMatch(cancel, /RMDir \/r \"$INSTDIR/);
    assert.match(script, /kernel32::TerminateProcess/);
    // Builds without 7-Zip's program fall back to the plugin with no unused code.
    assert.match(script, /!if \/FileExists \"\$\{VASE_7ZA\}\"/);
});

test('an incomplete extraction cannot reach the installer replacement stage', () => {
    const script = fs.readFileSync(path.join(root, 'assets/installer.nsh'), 'utf8');
    const start = script.indexOf('!macro vasePrepareFiles');
    const prepare = script.slice(start, script.indexOf('!macroend', start));
    const commit = prepare.indexOf('StrCpy $vaseStage 2');
    for (const entry of ['${APP_EXECUTABLE_FILENAME}', 'resources\\app.asar']) {
        const check = prepare.indexOf('IfFileExists "$PLUGINSDIR\\7z-out\\' + entry + '" 0 vasePrepareInvalid');
        assert.ok(check > 0 && check < commit, entry);
    }
    assert.match(prepare.slice(0, commit), /vasePrepareInvalid:\s+MessageBox[^\n]+\s+SetErrorLevel 2\s+Quit/);
});

test('files moved into place get the install folder permissions, not the staging folder ones', () => {
    // An elevated (all users) install stages files where only Administrators
    // can read them; a rename keeps that, so the app would not start.
    const script = fs.readFileSync(path.join(root, 'assets/installer.nsh'), 'utf8').replace(/\r\n/g, '\n');
    const move = script.slice(script.indexOf('Function vaseMoveStaged'), script.indexOf('FunctionEnd', script.indexOf('Function vaseMoveStaged')));
    const rename = move.indexOf('Rename "$PLUGINSDIR\\7z-out\\$1" "$OUTDIR\\$1"');
    const reset = move.indexOf(`nsExec::Exec '"$SYSDIR\\icacls.exe" "$OUTDIR\\$1" /reset /T /C /Q'`);
    assert.ok(rename > 0 && reset > rename, 'each renamed item is reset, all the way down');
    assert.ok(move.slice(rename, reset).includes('IfErrors vaseMoveSkip'), 'only items that were actually moved');
    assert.doesNotMatch(move, /icacls\.exe" "\$OUTDIR"/, 'never the whole install folder');
});
test('7-Zip is copied for Windows builds only', async t => {
    const projectDir = fs.mkdtempSync(path.join(os.tmpdir(), 'vase-7za-'));
    t.after(() => fs.rmSync(projectDir, { recursive: true, force: true }));
    const stale = path.join(projectDir, '.cache', 'nsis-7za');
    fs.mkdirSync(stale, { recursive: true });
    fs.writeFileSync(path.join(stale, '7za.exe'), 'stale');
    assert.equal(await stageExtractor(projectDir, 'darwin'), null);
    assert.equal(fs.existsSync(stale), false);
});

test('the bundled electron-builder templates accept the patch', { skip: !fs.existsSync(path.join(root, 'node_modules/app-builder-lib')) }, () => {
    const templates = path.join(root, 'node_modules/app-builder-lib/templates/nsis');
    const { source } = patchSource(fs.readFileSync(path.join(templates, 'include/extractAppPackage.nsh'), 'utf8'));
    assert.ok(source.includes(MARK) && source.includes(STAGE_MARK));
    assert.ok(patchInstallSection(fs.readFileSync(path.join(templates, 'installSection.nsh'), 'utf8')).source.includes(STAGE_MARK));
    assert.ok(patchUninstaller(fs.readFileSync(path.join(templates, 'uninstaller.nsh'), 'utf8')).source.includes(DATA_MARK));
});

test('interactive finish page offers a checked, user-session launch', () => {
    const config = require('../package.json').build.nsis;
    assert.equal(config.oneClick, false);
    assert.equal(config.runAfterFinish, true);
    const script = fs.readFileSync(path.join(root, 'assets/installer.nsh'), 'utf8');
    const finish = script.split('!macro customFinishPage')[1].split('!macroend')[0];
    assert.match(finish, /MUI_FINISHPAGE_RUN_TEXT "Launch v_ase"/);
    assert.match(finish, /MUI_FINISHPAGE_RUN_FUNCTION "StartApp"/);
    assert.match(finish, /StdUtils.ExecShellAsUser/);
    assert.doesNotMatch(finish, /MUI_FINISHPAGE_RUN_NOTCHECKED/);
});
