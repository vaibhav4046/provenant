"""Verify the rendered launch video: streams, sync, loudness, and 1-fps contact sheets."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VIDEO = ROOT / "video"
FFMPEG = Path(
    r"C:\Users\lalwa\AppData\Local\Programs\Python\Python313\Lib\site-packages"
    r"\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v7.1.exe"
)
FFPROBE = VIDEO / "node_modules" / "@ffprobe-installer" / "win32-x64" / "ffprobe.exe"


def probe(path: Path) -> dict:
    out = subprocess.run(
        [str(FFPROBE), "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    )
    return json.loads(out.stdout)


def loudness(path: Path) -> dict:
    out = subprocess.run(
        [str(FFMPEG), "-hide_banner", "-i", str(path), "-af",
         "loudnorm=I=-14:TP=-1.0:LRA=11:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, check=False,
    ).stderr
    return json.loads(out[out.rfind("{") : out.rfind("}") + 1])


def contact_sheet(video: Path, out: Path, fps: int = 1) -> Path:
    tmp = out.parent / "cs_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    for old in tmp.glob("*.png"):
        old.unlink()
    subprocess.run(
        [str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error", "-i", str(video),
         "-vf", f"fps={fps},scale=384:-1", str(tmp / "f_%05d.png")],
        check=True,
    )
    frames = sorted(tmp.glob("f_*.png"))
    cols = 10
    rows = (len(frames) + cols - 1) // cols
    subprocess.run(
        [str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error", "-framerate", "1",
         "-i", str(tmp / "f_%05d.png"),
         "-vf", f"tile={cols}x{rows}:padding=4:color=black", "-frames:v", "1", str(out)],
        check=True,
    )
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--sheet", default=None)
    args = ap.parse_args()
    path = Path(args.video)
    info = probe(path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    vd, ad = float(v.get("duration", 0)), float(a.get("duration", 0)) if a else 0.0
    print(f"path={path} size_mb={path.stat().st_size / 1e6:.1f}")
    print(f"video={v['codec_name']} {v['width']}x{v['height']} fps={v['r_frame_rate']} dur={vd:.2f}s")
    print(f"audio={(a['codec_name'] if a else 'none')} dur={ad:.2f}s sync_diff={abs(vd - ad):.3f}s")
    assert v["width"] == 1920 and v["height"] == 1080, "not 1920x1080"
    assert v["codec_name"] == "h264", "video is not h264"
    if a:
        assert a["codec_name"] == "aac", "audio is not aac"
        assert abs(vd - ad) <= 0.3, f"A/V drift {abs(vd - ad):.3f}s > 0.3s"
    if a:
        l = loudness(path)
        print(f"integrated={l['input_i']} LUFS true_peak={l['input_tp']} dBTP lra={l['input_lra']}")
        assert -15.0 <= float(l["input_i"]) <= -13.0, "loudness outside -14 +/- 1 LU"
        assert float(l["input_tp"]) <= -1.0, "true peak above -1 dBTP"
    if args.sheet:
        sheet = contact_sheet(path, Path(args.sheet))
        print(f"contact_sheet={sheet}")
    print("VERIFY OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
