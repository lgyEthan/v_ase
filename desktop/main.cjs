'use strict';

const { app, BrowserWindow, Menu, clipboard, dialog, ipcMain, nativeTheme, screen, session, shell, powerSaveBlocker } = require('electron');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const fsp = require('node:fs/promises');
const path = require('node:path');
const readline = require('node:readline');
const { FileVault } = require('./file-vault.cjs');
const { argumentFiles, forwardedFiles } = require('./launch-files.cjs');
const { attachWindowSnapping } = require('./window-snapping.cjs');
const { createQuietWindows } = require('./quiet-windows.cjs');
const { installCycles, oneClickOffer } = require('./cycles-addon.cjs');
const { localBuildLabel, localBuildWheelSha256 } = require('./package.json');
app.setName('v_ase');
app.commandLine.appendSwitch('num-raster-threads', '1');

const smoke = process.argv.includes('--smoke-test');
if (!smoke && localBuildLabel) {
    if (!/^[a-z0-9][a-z0-9._-]{0,63}$/i.test(localBuildLabel)) throw new Error('Invalid local desktop build label.');
    // A candidate must start itself even while the public build is running.
    // Its cookies, backend log and preferences belong to a separate profile.
    const candidate = path.join(app.getPath('userData'), 'candidates', localBuildLabel);
    fs.mkdirSync(candidate, { recursive: true });
    app.setPath('userData', candidate);
}
if (smoke) {
    const profile = path.resolve(process.env.V_ASE_SMOKE_DIR || path.join(__dirname, 'smoke-output'), 'profile');
    fs.mkdirSync(profile, { recursive: true });
    app.setPath('userData', profile);
    if (process.env.V_ASE_SOFTWARE_GL === '1') {
        app.commandLine.appendSwitch('use-gl', 'angle');
        app.commandLine.appendSwitch('use-angle', 'swiftshader');
        app.commandLine.appendSwitch('enable-unsafe-swiftshader');
    }
}
const vault = new FileVault();
let win, backend, backendOrigin, handshake, exiting = false;
const windows = new Set();
const quietly = createQuietWindows({ BrowserWindow });
const smokeKeyboards = [];
const closingWindows = new Set();
let quitting = false, quitRequested = false;
const focusedWindow = () => BrowserWindow.getFocusedWindow() || [...windows].find(w => !w.isDestroyed());
let commands = {};
// The guided tutorial runs in one dedicated window with disposable samples.
let tutorialWindow = null;
// Categories as the shared web UI reports them; this fallback keeps the menu
// usable before the first window finishes loading.
let tutorialMenu = [
    ['view', 'basics', 'View & camera'],
    ['appearance', 'basics', 'Atom appearance & labels'], ['edit', 'basics', 'Edit structure: move, rotate, scale'],
    ['open', 'basics', 'Files, tabs & playback'], ['export', 'basics', 'Lighting, rendering & saving'], ['bonds', 'advanced', 'Bonds'],
    ['supercell', 'advanced', 'Supercell & replica selection'], ['overlay', 'advanced', 'Several structures in one viewport'],
    ['rdf', 'advanced', 'RDF graph'], ['planar', 'advanced', 'Planar average of a grid'],
    ['cdd', 'advanced', 'Charge density difference'],
    ['create', 'advanced', 'Add one atom or a molecule'],
    ['insertion', 'advanced', 'Place atoms in a unit cell'],
    ['displacement', 'advanced', 'Displacements between frames'],
    ['measure', 'advanced', 'Distances, angles & dihedrals'],
].map(([id, group, title]) => ({ id, group, title }));
const tutorialTarget = value => typeof value === 'string' && /^[a-z0-9][a-z0-9.:_-]{0,63}$/.test(value);
// Native menu labels follow the interface language chosen in the web UI.
let uiLanguage = 'en';
const MENU_KO = {
    'File': '파일', 'New document': '새 문서', 'Open…': '열기…', 'New window': '새 창', 'Move tab to new window': '탭을 새 창으로 이동',
    'Save': '저장', 'Save As…': '다른 이름으로 저장…', 'Export POSCAR…': 'POSCAR 내보내기…', 'Export ASE Pickle…': 'ASE Pickle 내보내기…',
    'Close document': '문서 닫기', 'Quit v_ase': 'v_ase 종료', 'Edit': '편집', 'Undo': '실행 취소', 'Redo': '다시 실행',
    'Cut': '잘라내기', 'Copy': '복사', 'Paste': '붙여넣기', 'Select all': '모두 선택',
    'Duplicate to next frame': '다음 프레임으로 복제', 'Duplicate frame to end': '프레임을 끝에 복제', 'Find tools…': '도구 찾기…',
    'Uninstall v_ase…': 'v_ase 제거…',
    'Settings…': '설정…', 'View': '보기', 'Atom properties': '원자 속성', 'Bonds': '결합', 'Supercell': 'Supercell',
    'Cell transformation': '셀 변환', 'Renderer': '렌더러', 'Window': '창', 'Previous document tab': '이전 문서 탭',
    'Next document tab': '다음 문서 탭', 'Last document tab': '마지막 문서 탭', 'Tutorial': '튜토리얼',
    'Continue tutorial': '튜토리얼 계속하기', 'Restart from the beginning': '처음부터 다시 시작', 'Basics': '기본',
    'Advanced tools': '고급 도구', 'Help': '도움말', 'Shortcuts': '단축키', 'User guide': '사용자 가이드',
    'Choose AI files folder…': 'AI 파일 폴더 선택…',
    'Stop sharing AI folder': 'AI 폴더 공유 중지',
    'Copy agent connection URL': '에이전트 연결 URL 복사', 'About this runtime': '이 런타임에 관하여',
    'Some files could not be opened': '일부 파일을 열 수 없습니다',
};
const T = label => {
    if (uiLanguage !== 'ko' || typeof label !== 'string') return label;
    if (MENU_KO[label]) return MENU_KO[label];
    const tab = label.match(/^Document tab (\d+)$/);
    return tab ? `문서 탭 ${tab[1]}` : label;
};
const localizeMenu = items => items.map(entry => ({ ...entry, ...(entry.label ? { label: T(entry.label) } : {}),
    ...(Array.isArray(entry.submenu) ? { submenu: localizeMenu(entry.submenu) } : {}) }));
const { OpenFileQueue } = require('./open-file-queue.cjs');
const readyWindows = new Set();
const openQueue = new OpenFileQueue(async filenames => {
    const focused = focusedWindow();
    // Files from the OS never open inside the tutorial's practice window.
    const target = focused && focused !== tutorialWindow && readyWindows.has(focused) ? focused
        : [...readyWindows].find(window => !window.isDestroyed() && window !== tutorialWindow);
    if (!target) return false;
    const files = await describeSelectedFiles(filenames, target);
    if (target.isDestroyed() || !readyWindows.has(target)) return false;
    if (files.length) target.webContents.send('vase:open-file', files);
    return true;
});

function pythonExecutable() {
    if (!app.isPackaged && process.env.VASE_DEV_PYTHON) return path.resolve(process.env.VASE_DEV_PYTHON);
    const root = app.isPackaged ? process.resourcesPath : path.join(__dirname, 'runtime');
    return path.join(root, 'python', process.platform === 'win32' ? 'python.exe' : 'bin/python3');
}

function localFrame(url) {
    try {
        const parsed = new URL(url);
        return parsed.origin === backendOrigin && (parsed.pathname === '/' || parsed.pathname === '/workspace');
    } catch { return false; }
}

function authorized(event) {
    const ownerWindow = BrowserWindow.fromWebContents(event.sender);
    if (!windows.has(ownerWindow) || event.senderFrame !== event.sender.mainFrame
        || !localFrame(event.senderFrame.url)) throw new Error('This operation is only available to the local v_ase workspace.');
    return event.sender.id;
}

async function describeOpenFile(filename, target = focusedWindow()) {
    const info = await fsp.stat(filename);
    if (!info.isFile()) throw new Error('Choose an atomic structure or v_ase project file.');
    const grant = await vault.authorize(target.webContents.id, filename);
    return { ...grant, ...await vault.stat(target.webContents.id, grant.token) };
}

async function describeSelectedFiles(filenames, target) {
    const files = [], errors = [];
    for (const filename of filenames) {
        try { files.push(await describeOpenFile(filename, target)); }
        catch (error) { errors.push(`${path.basename(filename)}: ${error.message}`); }
    }
    if (errors.length && !target.isDestroyed()) await dialog.showMessageBox(target, { type: 'error',
        message: T('Some files could not be opened'), detail: errors.join('\n') });
    return files;
}

function sendCommand(id, target = focusedWindow()) {
    if (target && !target.isDestroyed()) target.webContents.send('vase:command', id);
}

// Only the package installation has a companion removal app. The helper
// handles quitting through the normal unsaved-document checks after review.
function removalMenu() {
    if (process.platform !== 'darwin' || !app.isPackaged) return [];
    const helper = '/Applications/v_ase/Uninstall v_ase.app';
    if (app.getPath('exe') !== '/Applications/v_ase.app/Contents/MacOS/v_ase' ||
        !fs.existsSync(path.join(helper, 'Contents/MacOS/Uninstall v_ase'))) return [];
    return [{ label: 'Uninstall v_ase…', click: async () => {
        const reason = await shell.openPath(helper);
        if (reason) dialog.showErrorBox(T('Uninstall v_ase…'), reason);
    } }, { type: 'separator' }];
}

function createMenu(registry = {}) {
    const item = (id, label) => ({ id, label, enabled: Boolean(registry[id]),
        accelerator: registry[id] ? `CommandOrControl+${registry[id].alt ? 'Alt+' : ''}${registry[id].shift ? 'Shift+' : ''}${registry[id].code.replace(/^Key|^Digit/, '').replace('Arrow', '')}` : undefined,
        click: () => sendCommand(id) });
    const edit = (label, keyCode, shift = false) => ({ label,
        accelerator: `CommandOrControl+${shift ? 'Shift+' : ''}${keyCode}`,
        click: () => {
            const win = focusedWindow();
            if (!win || win.isDestroyed()) return;
            const modifiers = [process.platform === 'darwin' ? 'meta' : 'control', ...(shift ? ['shift'] : [])];
            win.webContents.sendInputEvent({ type: 'keyDown', keyCode, modifiers });
            win.webContents.sendInputEvent({ type: 'keyUp', keyCode, modifiers });
        } });
    const menu = [
        ...(process.platform === 'darwin' ? [{ label: 'v_ase', submenu: [
            { role: 'about' }, { label:'Settings…', accelerator:'Command+,', click:()=>sendCommand('preferences') }, { type: 'separator' }, { role: 'hide' }, { role: 'hideOthers' },
            { role: 'unhide' }, { type: 'separator' }, ...removalMenu(), { label: 'Quit v_ase', accelerator: 'Command+Q', click: () => quitSafely() },
        ] }] : []),
        { label: 'File', submenu: [
            item('new', 'New document'), item('open', 'Open…'),
            { label: 'New window', accelerator: 'CommandOrControl+Shift+N', click: () => sendCommand('new-window') },
            { label: 'Move tab to new window', click: () => sendCommand('detach-tab') },
            { type: 'separator' }, item('save', 'Save'), item('save-as', 'Save As…'),
            // Structure files for calculations; labels never replace elements.
            { label: 'Export POSCAR…', click: () => sendCommand('export-poscar') },
            { label: 'Export ASE Pickle…', click: () => sendCommand('export-pickle') },
            { type: 'separator' }, item('close', 'Close document'),
            // Alt+F4 retains the native close-current-window behavior. Explicit
            // Quit checks all windows; it must not take over that OS chord.
            ...(process.platform !== 'darwin' ? [{ type: 'separator' }, { label: 'Quit v_ase', click: () => quitSafely() }] : []),
        ] },
        { label: 'Edit', submenu: [edit('Undo', 'Z'), edit('Redo', 'Z', true), { type: 'separator' },
            edit('Cut', 'X'), edit('Copy', 'C'), edit('Paste', 'V'), edit('Select all', 'A'),
            { type: 'separator' }, item('duplicate-frame', 'Duplicate to next frame'), item('append-frame-copy', 'Duplicate frame to end'),
            {type:'separator'},item('search','Find tools…'),
            ...(process.platform !== 'darwin' ? [{ label: 'Settings…', accelerator: 'Ctrl+,',
                click: () => sendCommand('preferences') }] : [])] },
        { label: 'View', submenu: [item('appearance', 'Atom properties'), item('bonding', 'Bonds'),
            item('supercell', 'Supercell'), item('cell-transform', 'Cell transformation'), item('renderer', 'Renderer'),
            { type: 'separator' }, { role: 'togglefullscreen' }] },
        { label: 'Window', submenu: [item('previous-tab', 'Previous document tab'), item('next-tab', 'Next document tab'),
            { type: 'separator' }, ...Array.from({ length: 9 }, (_, i) => item(`tab-${i + 1}`, i === 8 ? 'Last document tab' : `Document tab ${i + 1}`))] },
        { label: 'Tutorial', submenu: tutorialMenuTemplate() },
        { label: 'Help', submenu: [{ label: 'Shortcuts', click: () => sendCommand('shortcuts') },
            { label: 'User guide', click: () => shell.openExternal(`https://v-ase.readthedocs.io/en/latest/${uiLanguage === 'ko' ? 'ko/' : ''}index.html`) },
            { label: 'Choose AI files folder…', click: async () => {
                const owner = focusedWindow();
                if (!owner) return;
                const choice = await dialog.showOpenDialog(owner, { properties: ['openDirectory'] });
                if (!choice.canceled && choice.filePaths.length) {
                    await fsp.writeFile(aiFolderFile(), JSON.stringify(choice.filePaths[0]), { mode: 0o600 });
                }
            } },
            { label: 'Stop sharing AI folder', click: () => fsp.rm(aiFolderFile(), { force: true }) },
            { label: 'Copy agent connection URL', click: () => {
                const target = focusedWindow();
                if (!target) return;
                const id = new URL(target.webContents.getURL()).searchParams.get('workspace_id');
                if (id) clipboard.writeText(`${backendOrigin}/api/ai/command/workspace/${id}`);
            } },
            { id: 'about-runtime', label: 'About this runtime', click: () => dialog.showMessageBox(focusedWindow(), { type: 'info',
                title: `v_ase ${localBuildLabel || app.getVersion()}`, message: `v_ase ${localBuildLabel || app.getVersion()}`,
                detail: 'The same v_ase GUI and Python backend, bundled with CPython 3.11.16.\n\nPython/Jupyter installations remain independent.\nSource: github.com/lgyEthan/v_ase\nLicense: AGPL-3.0-or-later' }) }] },
    ];
    Menu.setApplicationMenu(Menu.buildFromTemplate(localizeMenu(menu)));
}

function openTutorial(target) {
    if (tutorialWindow && !tutorialWindow.isDestroyed()) {
        tutorialWindow.show(); tutorialWindow.focus();
        sendCommand(`tutorial:${target}`, tutorialWindow);
        return;
    }
    // A regular window creates the practice workspace through the shared UI.
    const focused = focusedWindow();
    const owner = focused && focused !== tutorialWindow ? focused : [...windows].find(w => !w.isDestroyed() && w !== tutorialWindow);
    if (owner) sendCommand(`tutorial:${target}`, owner);
}

function tutorialMenuTemplate() {
    const entry = (lesson, index) => ({ label: `${index + 1}. ${lesson.title}`, click: () => openTutorial(lesson.id) });
    const group = name => tutorialMenu.map((lesson, index) => ({ lesson, index }))
        .filter(({ lesson }) => lesson.group === name).map(({ lesson, index }) => entry(lesson, index));
    return [
        { label: 'Continue tutorial', click: () => openTutorial('continue') },
        { label: 'Restart from the beginning', click: () => openTutorial('restart') },
        { type: 'separator' },
        { label: 'Basics', submenu: group('basics') },
        { label: 'Advanced tools', submenu: group('advanced') },
    ];
}

function cyclesAddonDirectory() {
    return path.join(app.getPath('userData'), 'renderers', 'cycles');
}

function bundledCycles() {
    if (!app.isPackaged || process.platform !== 'darwin') return null;
    const executable = path.join(process.resourcesPath, 'cycles-optional', 'cycles');
    return fs.existsSync(executable) ? executable : null;
}

async function enableBundledCycles(owner) {
    const answer = await dialog.showMessageBox(owner, {
        type:'question', title:'Cycles', message:'Enable Cycles for rendering?',
        detail:'Cycles is included in this app and runs locally. You can also enable it later from the Renderer menu.',
        buttons:['Enable Cycles','Cancel'], defaultId:0, cancelId:1, noLink:true
    });
    if (answer.response !== 0) return false;
    const folder = cyclesAddonDirectory();
    await fsp.mkdir(folder,{recursive:true});
    // Store only a preference. Executable paths always come from the signed bundle.
    await fsp.writeFile(path.join(folder,'bundled-enabled'),'1');
    return true;
}

function registerIPC() {
    ipcMain.handle('vase:cycles-offer', event => {
        authorized(event);
        return bundledCycles() ? 'bundled' : oneClickOffer() ? 'install' : 'unavailable';
    });
    ipcMain.handle('vase:install-cycles', event => {
        authorized(event);
        quietly.allowDialog(event.sender.id);
        if (bundledCycles()) return enableBundledCycles(BrowserWindow.fromWebContents(event.sender));
        return installCycles({
            dialog, window: BrowserWindow.fromWebContents(event.sender),
            directory: cyclesAddonDirectory(), python: pythonExecutable(),
            sourceRoot: app.isPackaged ? null : path.resolve(__dirname, '..'),
        });
    });
    ipcMain.handle('vase:close-window', async event => {
        authorized(event);
        return closeWindowSafely(BrowserWindow.fromWebContents(event.sender));
    });
    ipcMain.handle('vase:open-dropped-file', (event, filename) => {
        authorized(event);
        if (typeof filename !== 'string' || !path.isAbsolute(filename)) throw new Error('Drop a local file from Finder or Explorer.');
        return describeOpenFile(filename, BrowserWindow.fromWebContents(event.sender));
    });
    ipcMain.handle('vase:new-window', async (event, payload) => {
        const owner = authorized(event);
        const validId = id => typeof id === 'string' && /^[0-9a-f-]{36}$/i.test(id);
        if (!validId(payload?.workspace_id) || !validId(payload?.session_id)) throw new Error('Invalid document destination.');
        const response = await fetch(`${backendOrigin}/api/workspace/${payload.workspace_id}`);
        if (!response.ok) throw new Error('The destination workspace is unavailable.');
        const state = await response.json();
        if (!state.documents.some(doc => doc.session_id === payload.session_id)) throw new Error('Unknown destination document.');
        const tutorial = payload.tutorial == null ? null : payload.tutorial;
        if (tutorial !== null && !tutorialTarget(tutorial)) throw new Error('Invalid tutorial target.');
        const snapshot = tutorial ? null : payload.snapshot || null;
        const token = snapshot?.provenance?.desktopToken;
        if (token) vault.handle(owner, token);
        const query = `workspace_id=${payload.workspace_id}&session_id=${payload.session_id}${tutorial ? `&tutorial=${encodeURIComponent(tutorial)}` : ''}`;
        const source = BrowserWindow.fromWebContents(event.sender);
        const display = screen.getDisplayMatching(source.getBounds()).workArea;
        const target = await createEditorWindow(`${backendOrigin}/workspace?${query}`, {
            snapshot, sourceOwner: owner,
            position: tutorial ? null : payload.position,
            contentSize: tutorial ? [Math.min(1440, display.width - 40), Math.min(920, display.height - 40)] : source.getContentSize(),
            tutorial: Boolean(tutorial),
            quiet: quietly.isWorking(event.sender.id), beside: source,
        });
        if (tutorial) {
            tutorialWindow = target;
            target.on('closed', () => { if (tutorialWindow === target) tutorialWindow = null; });
            target.center();
        }
        return { windowId: target.id };
    });
    ipcMain.handle('vase:full-screen', async (event, on) => {
        authorized(event);
        const window = BrowserWindow.fromWebContents(event.sender);
        if (typeof on === 'boolean') return quietly.setFullScreen(window, on);
        return window.isFullScreen();
    });
    ipcMain.on('vase:ai-work', (event, busy) => {
        if (!windows.has(BrowserWindow.fromWebContents(event.sender))) return;
        quietly.setWorking(event.sender.id, busy === true);
    });
    ipcMain.handle('vase:focus-tutorial', (event, target) => {
        authorized(event);
        if (!tutorialWindow || tutorialWindow.isDestroyed()) return false;
        if (target != null && !tutorialTarget(target)) throw new Error('Invalid tutorial target.');
        quietly.present(tutorialWindow, quietly.isWorking(event.sender.id), BrowserWindow.fromWebContents(event.sender));
        if (target) sendCommand(`tutorial:${target}`, tutorialWindow);
        return true;
    });
    ipcMain.handle('vase:set-language', (event, language) => {
        authorized(event);
        if (!['en', 'ko'].includes(language)) return false;
        if (language !== uiLanguage) { uiLanguage = language; createMenu(commands); }
        return true;
    });
    ipcMain.handle('vase:tutorial-menu', (event, menu) => {
        authorized(event);
        if (!Array.isArray(menu) || !menu.length || menu.length > 40) return false;
        const clean = menu.filter(item => tutorialTarget(item?.id) && ['basics', 'advanced'].includes(item.group)
            && typeof item.title === 'string' && item.title.length <= 80)
            .map(({ id, group, title }) => ({ id, group, title }));
        if (clean.length !== menu.length) return false;
        if (JSON.stringify(clean) !== JSON.stringify(tutorialMenu)) { tutorialMenu = clean; createMenu(commands); }
        return true;
    });

    ipcMain.handle('vase:open-dialog', async event => {
        authorized(event);
        quietly.allowDialog(event.sender.id);
        const target = BrowserWindow.fromWebContents(event.sender);
        const result = await dialog.showOpenDialog(target, { title: 'Open structure or project', properties: ['openFile', 'multiSelections'],
            filters: [{ name: 'Structures and projects', extensions: ['vase', ...require('./file-formats.json').structureExtensions, ...require('./file-formats.json').projectImportExtensions] },
                      { name: 'All files', extensions: ['*'] }] });
        if (result.canceled) return null;
        const files = await describeSelectedFiles(result.filePaths, target);
        return files.length ? files : null;
    });
    ipcMain.handle('vase:save-dialog', async (event, options) => {
        const owner = authorized(event);
        quietly.allowDialog(event.sender.id);
        const name = typeof options?.suggestedName === 'string' ? path.basename(options.suggestedName).slice(0, 240) : 'Untitled.vase';
        const extension = path.extname(name).slice(1);
        const result = await dialog.showSaveDialog(BrowserWindow.fromWebContents(event.sender), { title: 'Save v_ase file', defaultPath: name,
            filters: /^[a-z0-9]{1,12}$/i.test(extension) ? [{ name: `${extension.toUpperCase()} file`, extensions: [extension] }] : undefined,
            properties: ['showOverwriteConfirmation', 'createDirectory'] });
        return result.canceled || !result.filePath ? null : vault.authorize(owner, result.filePath);
    });
    for (const [channel, operation] of Object.entries({ stat: 'stat', read: 'read', same: 'same', begin: 'begin', chunk: 'chunk', finish: 'finish', abort: 'abort' })) {
        ipcMain.handle(`vase:file-${channel}`, (event, ...args) => vault[operation](authorized(event), ...args));
    }
}

function aiFolderFile() {
    return path.join(app.getPath('userData'), 'ai-files-folder.json');
}

async function launchBackend() {
    const executable = pythonExecutable();
    if (!fs.existsSync(executable)) throw new Error('Bundled Python is missing. Build the runtime with desktop/scripts/prepare_runtime.py.');
    if (app.isPackaged) {
        const manifest = JSON.parse(await fsp.readFile(path.join(process.resourcesPath, 'python',
            'v_ase-desktop-runtime.json'), 'utf8'));
        if (manifest.v_ase !== app.getVersion()
            || (localBuildWheelSha256 && manifest.wheel_sha256 !== localBuildWheelSha256)) {
            throw new Error('Bundled scientific runtime does not match this desktop build. Extract or install a complete copy.');
        }
    }
    const log = fs.createWriteStream(path.join(app.getPath('userData'), 'backend.log'), { flags: 'a' });
    const environment = { ...process.env, V_ASE_FOLDER_FILE: aiFolderFile(), PYTHONUTF8: '1', PYTHONUNBUFFERED: '1',
        V_ASE_RENDER_THREADS: process.env.V_ASE_RENDER_THREADS || '2',
        V_ASE_CYCLES_ADDON_DIR: cyclesAddonDirectory() };
    const bundled = bundledCycles();
    if (bundled) environment.V_ASE_BUNDLED_CYCLES = bundled;
    // Keep numerical libraries from starting a second pool for each backend task.
    for (const key of ['OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS',
        'VECLIB_MAXIMUM_THREADS', 'NUMEXPR_NUM_THREADS']) environment[key] = '1';
    // The backend ends with this process, also after a crash.
    environment.V_ASE_DESKTOP_PID = String(process.pid);
    if (localBuildLabel) environment.V_ASE_BUILD_LABEL = localBuildLabel;
    if (smoke || localBuildLabel) environment.V_ASE_CONFIG_DIR = path.join(app.getPath('userData'), 'preferences');
    for (const key of ['PYTHONHOME', 'PYTHONPATH', 'VIRTUAL_ENV', 'CONDA_PREFIX', 'CONDA_DEFAULT_ENV']) delete environment[key];
    // -I intentionally ignores PYTHON* environment variables; -X is required
    // so Windows reads the GUI's Unicode source in UTF-8 as macOS does.
    // Signed/read-only application resources must never receive import caches.
    const pythonArgs = !app.isPackaged && process.env.VASE_DEV_PYTHON
        ? ['-I', '-B', '-X', 'utf8', '-u', '-c',
           `import sys,runpy;sys.path.insert(0,${JSON.stringify(path.resolve(__dirname, '..'))});runpy.run_module('v_ase.cli',run_name='__main__')`,
           'gui', '--no-browser', '--cli']
        : ['-I', '-B', '-X', 'utf8', '-u', '-m', 'v_ase.cli', 'gui', '--no-browser', '--cli'];
    backend = spawn(executable, pythonArgs, {
        cwd: app.getPath('userData'), env: environment, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'],
    });
    backend.stderr.pipe(log);
    return new Promise((resolve, reject) => {
        const timer = setTimeout(() => reject(new Error('The Python backend did not start within 60 seconds.')), 60000);
        const lines = readline.createInterface({ input: backend.stdout });
        lines.on('line', line => {
            try {
                const message = JSON.parse(line);
                if (message.protocol !== 'v_ase.ai.v1') return;
                const target = new URL(message.human_url);
                if (target.protocol !== 'http:' || target.hostname !== '127.0.0.1' || !target.port) {
                    throw new Error('The backend did not provide a loopback workspace.');
                }
                clearTimeout(timer); resolve(message);
            } catch (error) { if (error instanceof SyntaxError) return; clearTimeout(timer); reject(error); }
        });
        backend.once('error', error => { clearTimeout(timer); reject(error); });
        backend.once('exit', code => {
            clearTimeout(timer);
            if (!exiting) {
                const error = new Error(`The Python backend stopped (${code}). See backend.log in the application data directory.`);
                reject(error);
                if (win && !win.isDestroyed()) dialog.showErrorBox('v_ase backend stopped', error.message);
            }
        });
    });
}

async function closeWindowSafely(target) {
    if (!target || target.isDestroyed() || closingWindows.has(target)) return false;
    closingWindows.add(target);
    try {
        const allowed = await target.webContents.executeJavaScript('window.__vaseDesktopHost?.confirmQuit() ?? true');
        if (!allowed) return false;
        const workspaceId = new URL(target.webContents.getURL()).searchParams.get('workspace_id');
        if (workspaceId) {
            const result = await fetch(`${backendOrigin}/api/workspace/${workspaceId}/close`, { method: 'POST' });
            if (!result.ok && result.status !== 404) throw new Error('The workspace could not close. Try again after pending work finishes.');
        }
        await vault.revoke(target.webContents.id);
        windows.delete(target);
        if (!windows.size) exiting = true;
        // Destroying the last window emits window-all-closed synchronously.
        // That event owns this quit request; a second app.quit() here can
        // bypass will-quit cancellation and interrupt pending shutdown work.
        target.destroy();
        return true;
    } catch (error) {
        dialog.showErrorBox('Unable to finish closing', `The window remains open. ${error.message}`);
        return false;
    } finally { closingWindows.delete(target); }
}

function requestApplicationQuit() {
    if (quitRequested) return;
    quitRequested = true;
    exiting = true; stopBackend(); app.quit();
}

async function quitSafely() {
    if (quitting) return;
    quitting = true;
    try {
        // Approve all documents first. Cancel in any window keeps every window.
        for (const target of windows) {
            target.show(); target.focus();
            if (!await target.webContents.executeJavaScript('window.__vaseDesktopHost?.confirmQuit() ?? true')) return;
        }
        exiting = true;
        for (const target of [...windows]) {
            await vault.revoke(target.webContents.id); windows.delete(target); target.destroy();
        }
        requestApplicationQuit();
    } catch (error) { dialog.showErrorBox('Unable to finish quitting', error.message); }
    finally { quitting = false; }
}

function stopBackend() {
    if (!backend || backend.exitCode !== null) return;
    if (process.platform === 'win32') spawn('taskkill', ['/pid', String(backend.pid), '/T', '/F'], { windowsHide: true });
    else backend.kill('SIGTERM');
}

async function openQueued() { return openQueue.flush(); }

function inputCommand(input) {
    if (input.type !== 'keyDown' || input.isComposing) return null;
    if (process.platform === 'darwin' ? (!input.meta || input.control) : (!input.control || input.meta)) return null;
    return Object.entries(commands).find(([, command]) => command.code === input.code
        && Boolean(command.alt) === Boolean(input.alt) && command.shift === Boolean(input.shift))?.[0];
}

// A small static window covers the bundled Python start-up, which takes a few
// seconds on a cold disk. It loads no remote or backend content.
function createSplash() {
    if (smoke) return null;
    const splash = new BrowserWindow({ width: 420, height: 330, frame: false, resizable: false, maximizable: false,
        fullscreenable: false, show: false, center: true, title: 'v_ase',
        backgroundColor: nativeTheme.shouldUseDarkColors ? '#151923' : '#f7f8fb',
        webPreferences: { sandbox: true, contextIsolation: true, nodeIntegration: false } });
    splash.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
    splash.webContents.on('will-navigate', event => event.preventDefault());
    splash.once('ready-to-show', () => { if (!splash.isDestroyed()) splash.show(); });
    splash.loadFile(path.join(__dirname, 'splash', 'splash.html'), { hash: `v=${encodeURIComponent(localBuildLabel || app.getVersion())}` }).catch(() => {});
    return splash;
}

async function start() {
    await fsp.mkdir(app.getPath('userData'), { recursive: true });
    createMenu(); registerIPC();
    const splash = createSplash();
    try { await startWorkspace(); }
    finally { if (splash && !splash.isDestroyed()) splash.destroy(); }
}

async function startWorkspace() {
    handshake = await launchBackend();
    backendOrigin = new URL(handshake.human_url).origin;
    const isolated = session.fromPartition('persist:v_ase-desktop');
    isolated.webRequest.onBeforeRequest((details, callback) => {
        const url = new URL(details.url);
        const local = url.origin === backendOrigin
            || (url.protocol === 'ws:' && url.host === new URL(backendOrigin).host);
        callback({ cancel: !local && !['data:', 'blob:', 'about:'].includes(url.protocol) });
    });
    isolated.setPermissionRequestHandler((_contents, permission, callback, details) => {
        callback(['clipboard-sanitized-write', 'fullscreen'].includes(permission) && localFrame(details.requestingUrl));
    });
    isolated.setPermissionCheckHandler((_contents, permission, requestingOrigin) =>
        ['clipboard-sanitized-write', 'fullscreen'].includes(permission) && requestingOrigin === backendOrigin);
    win = await createEditorWindow(handshake.human_url, { initial: true });
}

async function createEditorWindow(url, { snapshot = null, sourceOwner = null, position = null, contentSize = [1440, 960], initial = false, tutorial = false, quiet = false, beside = null } = {}) {
    const isolated = session.fromPartition('persist:v_ase-desktop');
    // Smoke windows must be visible too: hidden destination windows throttle
    // animation frames and cannot exercise the real restore/readiness lifecycle.
    const win = new BrowserWindow({ width: contentSize[0], height: contentSize[1], useContentSize: true,
        minWidth: tutorial ? 1100 : 390, minHeight: tutorial ? 700 : 480, title: tutorial ? 'v_ase — Tutorial' : 'v_ase',
        // The first window stays behind the splash until its workspace is ready.
        show: smoke || !(initial || quiet),
        backgroundColor: '#f8f9fa', webPreferences: { preload: path.join(__dirname, 'preload.cjs'),
            contextIsolation: true, nodeIntegration: false, sandbox: true, webSecurity: true, session: isolated,
            // An AI goes on working while the window is minimized or covered. The page
            // draws only what changed, so an idle window costs nothing.
            backgroundThrottling: false } });
    windows.add(win);
    if (smoke) {
        const keyboard = require('./smoke-input.cjs')(win.webContents, { consumesShortcut: inputCommand });
        smokeKeyboards.push({ id: win.id, keyboard });
    }
    if (position && Number.isFinite(position.x) && Number.isFinite(position.y)) win.setPosition(Math.round(position.x), Math.round(position.y));
    attachWindowSnapping(win, windows, screen);
    quietly.watch(win);
    win.on('close', event => { if (!exiting) { event.preventDefault(); closeWindowSafely(win); } });
    win.on('closed', () => { readyWindows.delete(win); windows.delete(win); });
    win.webContents.on('did-start-navigation', event => {
        if (event.isMainFrame && !event.isSameDocument) readyWindows.delete(win);
    });
    win.webContents.on('will-navigate', event => { if (!localFrame(event.url)) event.preventDefault(); });
    win.webContents.on('will-frame-navigate', event => {
        if (!localFrame(event.url) && event.url !== 'about:blank') event.preventDefault();
    });
    win.webContents.setWindowOpenHandler(({ url }) => {
        try {
            const target = new URL(url);
            if (target.protocol === 'https:' && ['v-ase.readthedocs.io', 'github.com', 'pypi.org'].includes(target.hostname)) shell.openExternal(url);
        } catch {}
        return { action: 'deny' };
    });
    win.webContents.on('before-input-event', (event, input) => {
        if (event.defaultPrevented) return;
        // Let the shared editor choose structural editing versus text editing.
        // Avoid recursively invoking our Edit menu when its click sends a key.
        const editing = ['KeyZ', 'KeyX', 'KeyC', 'KeyV', 'KeyA'].includes(input.code)
            && (input.meta || input.control) && !input.alt;
        win.webContents.setIgnoreMenuShortcuts(editing);
        const id = inputCommand(input);
        if (id) { event.preventDefault(); if (!input.isAutoRepeat) sendCommand(id, win); }
    });
    if (smoke) win.webContents.on('console-message', event => {
        if (event.level === 'error' || event.level >= 2) console.error('Renderer:', event.message);
    });
    let readyResolve, readyReject;
    const ready = new Promise((resolve, reject) => { readyResolve = resolve; readyReject = reject; });
    ready.catch(() => {}); // loadURL and ready share the same cleanup below.
    let readyPhase = 'loading the workspace';
    // Give cold SwiftShader windows on Intel CI additional initialization
    // headroom. Keep the normal desktop deadline unchanged.
    const readyBudget = smoke && process.env.V_ASE_SOFTWARE_GL === '1' ? 120000 : 60000;
    const readyTimeout = setTimeout(() => readyReject(new Error(`The destination window did not become ready while ${readyPhase}.`)), readyBudget);
    win.webContents.on('did-finish-load', async () => {
        if (!localFrame(win.webContents.getURL())) return;
        try {
            readyPhase = 'initializing its document';
            await win.webContents.executeJavaScript(await fsp.readFile(path.join(__dirname, 'host-adapter.js'), 'utf8'));
            commands = await win.webContents.executeJavaScript('window.__vaseDesktopHost.commands');
            createMenu(commands);
            if (snapshot) {
                readyPhase = 'restoring the transferred document';
                if (snapshot.provenance?.desktopToken) {
                    const grant = vault.fork(sourceOwner, snapshot.provenance.desktopToken, win.webContents.id);
                    snapshot.provenance.desktopToken = grant.token;
                }
                await win.webContents.executeJavaScript(`window.__vaseDesktopHost.restore(${JSON.stringify(snapshot)})`);
                snapshot = null;
            }
            readyWindows.add(win);
            clearTimeout(readyTimeout); readyResolve(win);
            await openQueued();
            if (smoke && initial) {
                const { runSmoke } = require('./smoke.cjs');
                const awake = powerSaveBlocker.start('prevent-display-sleep');
                try {
                    await runSmoke({ app, win, handshake, vault, sendCommand, openQueue });
                    for (const { keyboard } of smokeKeyboards) keyboard.assertDrained();
                }
                finally {
                    powerSaveBlocker.stop(awake);
                    await fsp.writeFile(path.join(process.env.V_ASE_SMOKE_DIR || path.join(__dirname,'smoke-output'),'native-input-isolation.json'),
                        JSON.stringify(smokeKeyboards.map(({id,keyboard})=>({id,...keyboard.snapshot()})),null,2));
                }
                exiting = true; if (!win.isDestroyed()) win.destroy(); stopBackend(); app.exit(0);
            }
        } catch (error) {
            console.error(error); clearTimeout(readyTimeout);
            if (smoke && initial) {
                const output = process.env.V_ASE_SMOKE_DIR || path.join(__dirname, 'smoke-output');
                await fsp.mkdir(output, { recursive: true });
                const { withDeadline } = require('./smoke-support.cjs');
                const failureWindows = [];
                for (const candidate of BrowserWindow.getAllWindows()) {
                    const state = await withDeadline(candidate.webContents.executeJavaScript(`(()=>{
                        const w=window.__V_ASE_WORKSPACE__,f=w?.tabs.get(w.activeSessionId)?.pane?.contentWindow,a=f?.__ASE_APP__,d=f?.document;
                        return {url:location.href,active:w?.activeSessionId,count:a?.state.atoms?.positions?.length,
                            documentBarInert:document.getElementById('document-bar')?.inert,
                            importQueueRunning:window.__vaseFileOpenQueue?.running,
                            recoveryAcknowledged:a?.workspaceRecoveryAcknowledged,
                            activeModalOpen:w?.tabs.get(w.activeSessionId)?.modalOpen,
                            focus:d?.activeElement?.id,modalHidden:d?.getElementById('modal-container')?.className,
                            modalActions:d?.querySelector('#modal-container .modal-actions')?.innerHTML,
                            modalContent:d?.getElementById('modal-content')?.innerHTML,
                            error:a?.projectFile.error,pending:a?.pendingScientificRequests.size,inFlight:a?.pendingApplyInFlight,
                            visual:a?.projectVisualSignature(),savedVisual:a?.projectFile.savedVisualSignature,
                            scientific:a?.projectScientificSignature(),savedScientific:a?.projectFile.savedScientificSignature,
                            events:window.__smokeDiagnostics?.events?.slice(-30)};})()`), 'failure window state', 3000)
                        .catch(error=>({error:error.message}));
                    failureWindows.push(state);
                }
                await fsp.writeFile(path.join(output,'failure-state.json'),JSON.stringify(failureWindows,null,2));
                await withDeadline(win.webContents.capturePage(undefined, { stayAwake: true }), 'failure capture', 5000)
                    .then(image => fsp.writeFile(path.join(output, 'failure.png'), image.toPNG())).catch(() => {});
                const visible = await withDeadline(win.webContents.executeJavaScript(`document.body.innerText + '\\n' + [...document.querySelectorAll('iframe')].map(f=>f.contentDocument?.body?.innerText || '').join('\\n')`), 'failure document state', 3000).catch(() => '');
                console.error('Workspace at failure:', visible.slice(-12000));
                exiting = true; stopBackend(); app.exit(1);
            }
            else { readyReject(error); }
        }
    });
    try {
        await win.loadURL(url);
        await ready;
        if (!smoke) quietly.present(win, quiet, beside);
        return win;
    } catch (error) {
        clearTimeout(readyTimeout); windows.delete(win);
        await vault.revoke(win.webContents.id); win.destroy(); throw error;
    }
}

app.on('open-file', (event, filename) => { event.preventDefault(); openQueue.add([filename]); });
const launchFiles = argumentFiles(process.argv, { packaged: app.isPackaged });
if (!app.requestSingleInstanceLock({ vaseDocumentPaths: launchFiles })) app.quit();
else {
    app.on('second-instance', (_event, argv, directory, additionalData) => {
        openQueue.add(forwardedFiles(additionalData, argv, { packaged: app.isPackaged, directory }));
        const target = focusedWindow();
        if (target?.isMinimized()) target.restore();
        target?.show();
        target?.focus();
    });
    openQueue.add(launchFiles);
    app.on('before-quit', event => { if (!exiting && windows.size) { event.preventDefault(); quitSafely(); } });
    app.on('window-all-closed', () => {
        // Explicit Quit owns its request after all windows have been released.
        if (quitting) return;
        requestApplicationQuit();
    });
    app.on('will-quit', stopBackend);
    app.whenReady().then(start).catch(error => {
        console.error(error); exiting = true; stopBackend();
        if (!smoke) dialog.showErrorBox('Could not start v_ase', error.message);
        app.exit(1);
    });
}
