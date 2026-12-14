"""Record the original castle motion with the current documentation renderer."""
import argparse
import base64
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
from threading import Thread

from PIL import Image
from playwright.sync_api import sync_playwright

from capture_readme_screenshots import ROOT, save_gif


def record(browser, directory, assets):
    scene = json.loads((directory / 'scenes/logo.json').read_text())
    motion = scene['flagAnimation']
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=str(directory)))
    Thread(target=server.serve_forever, daemon=True).start()
    page = browser.new_page(viewport={'width': 900, 'height': 900}, reduced_motion='reduce')
    page.on('pageerror', lambda e: print(str(e)))
    try:
        page.goto(f'http://127.0.0.1:{server.server_port}/viewer.html?scene=logo')
        page.wait_for_function("!!window.v_aseStandalone?.renderer")
        page.evaluate("""async () => {
            const scene=await (await fetch('./scenes/logo.json')).json();
            const xyz=Float32Array.from(scene.frames[0].positions.flat());
            const {atomIndices,frames}=scene.flagAnimation;
            const {renderer}=window.v_aseStandalone;
            const options=scene.exportProfile.options;
            window.captureFrame=index=>{
                const coords=frames[index];
                atomIndices.forEach((id,i)=>{
                    xyz[id*3]=coords[i*3];
                    xyz[id*3+1]=coords[i*3+1];
                    xyz[id*3+2]=coords[i*3+2];
                });
                renderer.updatePositionsFlat(xyz);
                renderer.renderNow();
                return renderer.exportPNG(1024,1024,options);
            }
        }""")
        frames = []
        for index in range(len(motion['frames'])):
            data = page.evaluate('i=>captureFrame(i)', index)
            png = base64.b64decode(data.split(',')[1])
            if index == 0:
                (assets / 'v_ase-castle.png').write_bytes(png)
            frames.append(Image.open(BytesIO(png)).convert('RGB').quantize(colors=256, dither=Image.Dither.NONE))
            if index % 10 == 0:
                print('frame', index, flush=True)
        if frames[0].tobytes() == frames[len(frames)//3].tobytes():
            raise ValueError('Flag animation did not advance')
        times = [10 * (round((n+1)*100/motion['fps']) - round(n*100/motion['fps'])) for n in range(len(frames))]
        save_gif(frames, assets / 'github/v_ase-castle.gif', duration=times)
    finally:
        server.shutdown()
        server.server_close()
        page.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build_dir', type=Path)
    parser.add_argument('--assets', type=Path, default=ROOT / 'docs/assets')
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        record(browser, args.build_dir / '_static/interactive', args.assets)
        browser.close()
