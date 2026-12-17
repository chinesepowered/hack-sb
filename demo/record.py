"""Headless recording of a live Capy Onsen run, timed to the voiceover, then muxed with ffmpeg."""

import asyncio
import shutil
import subprocess
import time
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
URL = "http://127.0.0.1:8000/"
WORRY = "I have a bio exam Friday, I'm moving apartments Saturday, and it's my mom's birthday Sunday. I'm so overwhelmed."
APPROVE = "yes, that feels okay!"

# Voiceover beats (seconds into the narration).
WORRY_TYPING_AT = 25
APPROVE_AT = 54
END_AT = 92


async def wait_for_phase(api: httpx.AsyncClient, phase: str, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if (await api.get("/api/state")).json()["phase"] == phase:
            return
        await asyncio.sleep(0.5)
    raise SystemExit(f"timed out waiting for phase {phase!r}")


async def until(t0: float, at: float) -> None:
    await asyncio.sleep(max(0.0, at - (time.monotonic() - t0)))


async def main() -> None:
    OUT.mkdir(exist_ok=True)
    raw = OUT / "raw"
    shutil.rmtree(raw, ignore_errors=True)
    async with httpx.AsyncClient(base_url=URL, timeout=30) as api:
        await api.post("/api/reset")
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            ctx = await browser.new_context(
                viewport={"width": 1920, "height": 1080},
                record_video_dir=str(raw),
                record_video_size={"width": 1920, "height": 1080},
            )
            page = await ctx.new_page()
            t0 = time.monotonic()
            await page.goto(URL)
            await page.add_style_tag(content="body{zoom:.86}")

            await until(t0, WORRY_TYPING_AT)
            await page.click("#t")
            await page.type("#t", WORRY, delay=35)
            await page.keyboard.press("Enter")

            await wait_for_phase(api, "awaiting_approval", timeout=90)
            await until(t0, APPROVE_AT)
            await page.type("#t", APPROVE, delay=45)
            await page.keyboard.press("Enter")

            await wait_for_phase(api, "done", timeout=90)
            await until(t0, END_AT)
            video = page.video
            await ctx.close()
            await browser.close()
            raw_path = Path(await video.path())

    out = OUT / "capy-onsen-demo.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw_path), "-i", str(OUT / "voiceover.mp3"),
         "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "fast", "-crf", "20",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", str(out)],
        check=True,
    )
    print("wrote", out)


if __name__ == "__main__":
    asyncio.run(main())
