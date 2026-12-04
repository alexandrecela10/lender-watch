"""Film the saved early-warning loop run as a chat, so people can watch it without installing anything.

It plays tracker/recordings/early-warning-loop.json, a real run of Claude with the two MCP servers, step by step in
a chat page, and films that page in a headless browser. Nothing is called again: every word and number on screen comes
from the recording. A banner says it is a replay, when it was recorded, and what is synthetic.

    uv run --with playwright==1.56.0 --with imageio-ffmpeg python -m tracker.film_loop

Writes outputs/portfolio/lender-watch/early-warning-loop-demo.mp4 and a poster image next to it. Needs the Playwright
Chromium build (`uv run --with playwright playwright install chromium` once).
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from tracker.record_demo import ROOT
from tracker.record_loop import RECORDING

OUT = ROOT / "outputs/portfolio/lender-watch/early-warning-loop-demo.mp4"
SIZE = {"width": 1280, "height": 800}

SERVER_OF = {"tracker": "Portfolio tracker", "lender-watch": "Lender Watch"}


def _md(text: str) -> str:
    import markdown

    # Python-Markdown needs a blank line before a list; chat clients don't.
    text = re.sub(r"(?m)^(?!- )(.+)\n- ", r"\1\n\n- ", text)
    return markdown.markdown(text, extensions=["tables"])


def _tool_label(name: str) -> str:
    _, server, tool = name.split("__", 2)
    return f"{SERVER_OF.get(server, server)} · {tool}"


def _summary(step: dict) -> str:
    """One line under a tool call: what went in, in words. Counts only for long lists."""
    args = step["input"]
    if "companies" in args:
        return f"{len(args['companies'])} companies with investment sizes, list {args.get('list_id', '')}"
    if "alert_id" in args:
        return f"alert {args['alert_id']}: {args.get('verdict', '').replace('_', ' ')}"
    if "portfolio_id" in args:
        return args["portfolio_id"]
    return "no input"


def page(rec: dict) -> str:
    """The chat page. Each step is hidden until the player shows it."""
    items = []
    for s in rec["steps"]:
        if s["type"] == "user":
            text = s["text"].replace(
                " (This is a scripted demo verdict, not a real analyst's.)", ""
            )
            items.append(
                f'<div class="msg you" data-type="user"><div class="who">You</div><p class="typed" data-text="{html.escape(text)}"></p></div>'
            )
        elif s["type"] == "tool_call":
            items.append(
                f'<div class="tool" data-type="tool"><span class="dot"></span><b>{html.escape(_tool_label(s["tool"]))}</b>'
                f"<span>{html.escape(_summary(s))}</span></div>"
            )
        elif s["type"] == "tool_result":
            continue
        else:
            items.append(
                f'<div class="msg claude" data-type="text"><div class="who">Claude</div>{_md(s["text"])}</div>'
            )
    recorded = rec["recorded_at"][:10]
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
body{{margin:0;background:#f5f4ef;font:15px/1.5 -apple-system,Helvetica,Arial,sans-serif;color:#1f1e1b}}
.banner{{position:fixed;top:0;left:0;right:0;background:#1f1e1b;color:#f5f4ef;padding:10px 24px;font-size:13px;z-index:2}}
.banner b{{color:#e8a87c}}
#chat{{max-width:1060px;margin:0 auto;padding:64px 24px 120px}}
.msg,.tool{{opacity:0;transform:translateY(8px);transition:all .35s}}
.shown{{opacity:1;transform:none}}
.msg{{scroll-margin-top:60px;margin:18px 0;padding:14px 18px;border-radius:12px}}
.you{{background:#e9e4d8;margin-left:120px}}
.claude{{background:#fff;border:1px solid #e3dfd3}}
.who{{font-size:12px;font-weight:600;color:#8a8475;margin-bottom:4px}}
.tool{{margin:8px 0 8px 18px;font-size:13px;color:#5b574d;display:flex;gap:10px;align-items:center}}
.tool b{{color:#1f1e1b}} .dot{{width:8px;height:8px;border-radius:50%;background:#c96442}}
table{{border-collapse:collapse;font-size:13px;margin:8px 0}}
th,td{{border:1px solid #e3dfd3;padding:5px 8px;text-align:left;vertical-align:top}}
th{{background:#f5f4ef}} a{{color:#c96442}} p{{margin:6px 0}} ul{{margin:4px 0}}
</style></head><body>
<div class="banner"><b>Replay</b> of a real run recorded {recorded}: Claude ({html.escape(rec["model"])}) connected to two MCP servers,
a portfolio tracker and Lender Watch. Public SEC filings. Investment sizes and the second message are made up for the demo.</div>
<div id="chat">{"".join(items)}</div>
<script>
const wait = ms => new Promise(r => setTimeout(r, ms));
async function play() {{
  for (const el of document.querySelectorAll('#chat > div')) {{
    el.classList.add('shown');
    if (el.dataset.type === 'user') {{
      const p = el.querySelector('.typed'), t = p.dataset.text;
      for (let i = 1; i <= t.length; i++) {{ p.textContent = t.slice(0, i); await wait(28); }}
      await wait(700);
    }} else if (el.dataset.type === 'tool') {{
      await wait(1100);
    }} else {{
      el.scrollIntoView({{behavior: 'smooth', block: 'start'}});
      await wait(400 + el.textContent.length * 12);
    }}
    window.scrollTo({{top: document.body.scrollHeight, behavior: 'smooth'}});
  }}
  await wait(2500);
  document.title = 'done';
}}
play();
</script></body></html>"""


def film(rec: dict, out: Path) -> Path:
    import imageio_ffmpeg
    from playwright.sync_api import sync_playwright

    work = Path(tempfile.mkdtemp(prefix="lw-film-"))
    (work / "chat.html").write_text(page(rec))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(
            viewport=SIZE, record_video_dir=str(work), record_video_size=SIZE
        )
        tab = ctx.new_page()
        tab.goto((work / "chat.html").as_uri())
        tab.wait_for_function("document.title === 'done'", timeout=300_000)
        tab.screenshot(
            path=str(out.with_name(out.stem.replace("-demo", "") + "-poster.jpg")),
            quality=85,
        )
        video = Path(tab.video.path())
        ctx.close()
        browser.close()
    out.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(video),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "26",
            "-movflags",
            "+faststart",
            str(out),
        ],
        check=True,
    )
    shutil.rmtree(work, ignore_errors=True)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    out = film(json.loads(RECORDING.read_text()), a.out)
    print(f"Wrote {out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
