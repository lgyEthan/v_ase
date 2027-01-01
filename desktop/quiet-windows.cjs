'use strict';
// The person asked an AI for something and went on with other work. Whatever the
// AI opens in v_ase meanwhile never takes the keyboard, the mouse or the front of
// the screen.
function createQuietWindows({ BrowserWindow, platform = process.platform, linger = 1500, patience = 3000 }) {
    const working = new Map();      // webContents ID of a page that carries out a command
    const fullScreenLater = new Set();
    const personIsHere = () => Boolean(BrowserWindow.getFocusedWindow());

    function setWorking(id, busy) {
        clearTimeout(working.get(id));
        // What a command started can open its window a moment after the answer.
        working.set(id, busy ? null : setTimeout(() => working.delete(id), linger));
    }

    function present(window, quiet, beside = null) {
        if (!quiet) {
            window.show();
            window.focus();
            return;
        }
        if (window.isMinimized()) return;
        // The person is in v_ase and may watch. The window that has the keyboard keeps it.
        if (personIsHere()) {
            window.showInactive();
            return;
        }
        if (window.isVisible()) return;
        // The person is in another app: open right above the window of v_ase, below theirs.
        if (beside && !beside.isDestroyed() && beside.isVisible() && !beside.isMinimized()) {
            window.showInactive();
            try {
                window.moveAbove(beside.getMediaSourceId());
                return;
            } catch {
                // This desktop cannot order windows.
            }
        }
        // Windows gives a window that was never shown no button in the taskbar.
        if (platform === 'win32' && !window.isVisible()) window.showInactive();
        window.minimize();
    }

    // A native dialog would sit in front of the person and hold up the AI.
    function allowDialog(id) {
        if (working.has(id) && !personIsHere()) {
            throw new Error('This opens a window that only the person can answer, and they are using another app. Give a file by its path, or ask them.');
        }
    }

    async function setFullScreen(window, on) {
        fullScreenLater.delete(window);
        if (on === window.isFullScreen()) return on;
        // It would cover what the person does in another app. It waits until they come back.
        if (on && !personIsHere()) {
            fullScreenLater.add(window);
            return 'later';
        }
        if (on) window.focus();
        const done = new Promise(resolve => window.once(on ? 'enter-full-screen' : 'leave-full-screen', resolve));
        window.setFullScreen(on);
        await Promise.race([done, new Promise(resolve => setTimeout(resolve, patience))]);
        return window.isFullScreen();
    }

    function watch(window) {
        const id = window.webContents.id;
        window.on('focus', () => { if (fullScreenLater.delete(window)) window.setFullScreen(true); });
        window.on('closed', () => {
            clearTimeout(working.get(id));
            working.delete(id);
            fullScreenLater.delete(window);
        });
    }

    return { setWorking, isWorking: id => working.has(id), present, allowDialog, setFullScreen, watch };
}

module.exports = { createQuietWindows };
