// An AI works in this page while the person looks at something else. For a page
// nobody sees, browsers stop animation frames and slow timers down to one per
// second, later one per minute. This classic script loads first and keeps both
// going, so a command ends the same way in a minimized or covered window.
(() => {
    if (window.v_aseBackground) return;
    const nextFrame = window.requestAnimationFrame.bind(window);
    const dropFrame = window.cancelAnimationFrame.bind(window);
    const startTimer = window.setTimeout.bind(window);
    const stopTimer = window.clearTimeout.bind(window);
    // Also with a visible page: a locked screen or a minimized window on Windows
    // draws no frames either. Only the first frame waits this long to find out.
    // A heavy scene is slow as well, but its frames do come.
    const PATIENCE = 1000;
    let working = 0;

    // The timers of a worker keep their pace. Without one the native timer serves.
    let clock = null, lastJob = 0;
    const jobs = new Map();
    const finish = id => {
        const job = jobs.get(id);
        if (!job) return;
        jobs.delete(id);
        job.run();
    };
    function ticking() {
        if (clock !== null) return clock;
        try {
            const source = 'onmessage=({data:[id,ms]})=>setTimeout(()=>postMessage(id),ms)';
            clock = new Worker(URL.createObjectURL(new Blob([source], { type: 'text/javascript' })));
            clock.onmessage = event => finish(event.data);
            clock.onerror = () => {
                clock = false;
                for (const [id, { due }] of jobs) startTimer(() => finish(id), Math.max(0, due - performance.now()));
            };
        } catch {
            clock = false;
        }
        return clock;
    }
    function later(run, ms) {
        const wait = Math.max(0, Number(ms) || 0);
        if (!working || !document.hidden || !ticking()) return startTimer(run, wait);
        // Negative numbers never meet the numbers of the native timers.
        const id = --lastJob;
        jobs.set(id, { run, due: performance.now() + wait });
        clock.postMessage([id, wait]);
        return id;
    }
    const forget = id => { if (!jobs.delete(id)) stopTimer(id); };

    window.setTimeout = (run, ms, ...values) => typeof run === 'function'
        ? later(() => run.apply(window, values), ms) : startTimer(run, ms, ...values);
    window.clearTimeout = forget;

    const frames = new Map();
    let lastFrame = 0, watch = null, drawing = true;
    const pace = () => document.hidden || !drawing && working ? 16 : drawing ? PATIENCE : 100;
    const draw = (id, time) => {
        const frame = frames.get(id);
        if (!frame) return;
        frames.delete(id);
        dropFrame(frame.native);
        frame.run.call(window, time);
    };
    function look() {
        if (watch !== null || !frames.size) return;
        const wait = pace(), due = performance.now() + wait;
        watch = later(() => {
            watch = null;
            const time = performance.now(), visible = !document.hidden;
            for (const [id, frame] of [...frames]) {
                // This page was busy itself, so its frame had no chance to come.
                if (visible && drawing && time - due > 100) frame.since = time;
                if (visible && drawing && time - frame.since < PATIENCE) continue;
                if (visible && drawing) {
                    drawing = false;
                    nextFrame(() => { drawing = true; });
                }
                try { draw(id, time); } catch (error) { window.reportError?.(error); }
            }
            look();
        }, wait);
    }
    function lookAgain() {
        if (watch !== null) forget(watch);
        watch = null;
        look();
    }
    window.requestAnimationFrame = run => {
        const id = ++lastFrame;
        frames.set(id, { run, since: performance.now(), native: nextFrame(time => draw(id, time)) });
        look();
        return id;
    };
    window.cancelAnimationFrame = id => {
        const frame = frames.get(id);
        if (!frame) return;
        frames.delete(id);
        dropFrame(frame.native);
    };
    document.addEventListener('visibilitychange', lookAgain);

    // The desktop app keeps the keyboard where it is while an AI opens something.
    const tell = busy => { if (window === window.top) window.vaseDesktop?.aiWork?.(busy); };
    window.v_aseBackground = Object.freeze({
        async run(task) {
            if (!working++) { tell(true); lookAgain(); }
            try { return await task(); }
            finally { if (!--working) tell(false); }
        }
    });
})();
