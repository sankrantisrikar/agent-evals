"""Record the guided demo from a real run of the page: docs/media/demo.mp4, demo.gif and two screenshots."""

import subprocess
import tempfile
import threading
from pathlib import Path

import imageio_ffmpeg
from demo import DOCS, make_server
from playwright.sync_api import sync_playwright

MEDIA = DOCS / "media"
SIZE = {"width": 1366, "height": 850}
READ_SECONDS = 10
READY = "main[aria-busy=false]"


def encode(video):
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run(
        [ffmpeg, "-y", "-loglevel", "error", "-i", video, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "24",
         "-movflags", "+faststart", MEDIA / "demo.mp4"], check=True)
    palette = "[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle"
    subprocess.run(
        [ffmpeg, "-y", "-loglevel", "error", "-i", video, "-vf",
         f"fps=2,scale=900:-1:flags=lanczos,split[a][b];{palette}", MEDIA / "demo.gif"], check=True)


def main():
    MEDIA.mkdir(parents=True, exist_ok=True)
    server = make_server()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/demo/"
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport=SIZE, record_video_dir=folder, record_video_size=SIZE)
        page = context.new_page()
        page.goto(url)
        page.wait_for_selector(READY)
        page.wait_for_timeout(3000)
        page.screenshot(path=MEDIA / "gate.png")
        page.get_by_role("button", name="Start the guided demo").click()
        page.locator("#guide").wait_for()
        total = int(page.inner_text("#step-count").split(" of ")[1])
        for step in range(1, total + 1):
            page.get_by_text(f"Step {step} of {total}").wait_for()
            page.wait_for_timeout(READ_SECONDS * 1000)
            page.locator("#next").hover()
            page.wait_for_timeout(300)
            page.locator("#next").click()
        page.wait_for_timeout(1000)
        context.close()
        encode(next(Path(folder).glob("*.webm")))

        phone = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        phone.goto(url)
        phone.wait_for_selector(READY)
        phone.screenshot(path=MEDIA / "phone.png")
        browser.close()
    server.shutdown()
    print(f"Wrote {MEDIA}")


if __name__ == "__main__":
    main()
