"""Generate ElevenLabs narration (word timestamps), SFX, bed, and the mastered mix.

The API key is read from .env only. It is never printed or written anywhere.
Run: .venv/Scripts/python.exe video/scripts/generate_elevenlabs_audio.py
"""

from __future__ import annotations

import base64
import json
import math
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VIDEO = ROOT / "video"
SRC = VIDEO / "src"
AUDIO = VIDEO / "assets" / "audio"
SFX = VIDEO / "assets" / "sfx"
VOICE_ID = "JBFqnCBsd6RMkjVDRZzb"  # George: warm, confident male narrator
MODEL_ID = "eleven_turbo_v2_5"
API = "https://api.elevenlabs.io/v1"


def api_key() -> str:
    for raw in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("ELEVENLABS_API_KEY="):
            key = line.split("=", 1)[1].strip().strip('"').strip("'")
            if key:
                return key
    raise SystemExit("ELEVENLABS_API_KEY is missing from .env")


def post(path: str, payload: dict, key: str) -> bytes:
    req = urllib.request.Request(
        API + path,
        data=json.dumps(payload).encode(),
        headers={"xi-api-key": key, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=180) as res:
        return res.read()


def post_json(path: str, payload: dict, key: str) -> dict:
    return json.loads(post(path, payload, key))


def ffmpeg() -> str:
    import shutil

    if found := shutil.which("ffmpeg"):
        return found
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        for candidate in sorted(Path(r"C:\Users\lalwa\AppData\Local\Programs\Python").glob(
            r"Python3*\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-*.exe"
        )):
            return str(candidate)
    raise SystemExit("ffmpeg not found")


SCRIPT = (
    "Standard AI guesses on company risk. Flat vector search misses cross-document links, "
    "misses facts that changed last month, and answers from memory when records do not exist.\n"
    "That blind spot burns real money. Over seventy percent false alarms. Two to eight hours per case. "
    "Legacy platforms charging forty-five to one hundred twenty-five thousand dollars a year.\n"
    "Meet Provenant. Built on HydraDB and SelfGraph, it plugs straight into OpenCode, Claude, ChatGPT, "
    "or Copilot via MCP. One connection. Zero extra API keys.\n"
    "We proved it live in one take. On five real checks, Claude Opus alone missed all three sanctions "
    "matches and named zero checkable sources. Cheap Claude Haiku running Provenant caught all three "
    "OpenSanctions lists, refused to guess on missing court records, and locked two approval tickets.\n"
    "Inside OpenCode, Provenant walks twenty-one thousand connected news entities and seventy-four "
    "thousand OpenSanctions records in HydraDB. When a fact changes, older edges retire with full date "
    "history. SelfGraph stops unlinked questions at zero tokens, checks every citation, and locks "
    "high-risk hits in the Decision Inbox with a verified SHA-256 audit log.\n"
    "On MultiHop-RAG using the exact same Claude Haiku model, Provenant hit seventy-eight point eight "
    "percent Hit at Four, twenty points above Vector RAG, beat both baselines on accuracy at "
    "{acc_provenant} versus {acc_vector}, and cut graph seeks from four hundred milliseconds to four.\n"
    "Clone the repo and run make eval. Every number reruns cleanly. Vector RAG guesses. Provenant proves it."
)


def spoken_script() -> str:
    data = json.loads((SRC / "verified_data.json").read_text())
    return SCRIPT.format(
        acc_provenant=f"{data['acc_provenant']:.1f} percent".replace(".", " point "),
        acc_vector=f"{data['acc_vector']:.1f} percent".replace(".", " point "),
    )


def words_from_alignment(align: dict) -> list[dict]:
    chars = align["characters"]
    starts = align["character_start_times_seconds"]
    ends = align["character_end_times_seconds"]
    words: list[dict] = []
    cur = ""
    cur_start = None
    for ch, s, e in zip(chars, starts, ends, strict=True):
        if ch.isspace():
            if cur:
                words.append({"word": cur, "start_s": round(cur_start, 3), "end_s": round(prev_e, 3)})
                cur, cur_start = "", None
        else:
            if cur_start is None:
                cur_start = s
            cur += ch
            prev_e = e
    if cur:
        words.append({"word": cur, "start_s": round(cur_start, 3), "end_s": round(prev_e, 3)})
    return words


def _norm(word: str) -> str:
    return re.sub(r"[^a-z0-9]", "", word.lower())


def paragraph_anchors(words: list[dict], script: str) -> list[dict]:
    """Anchor every paragraph to its opening word by best 4-word sequence match.

    TTS normalization rewrites tokens ("MultiHop-RAG", "seventy-eight"), so each
    candidate window scores per-word prefix agreement instead of exact equality.
    """
    paras = [p.strip() for p in script.split("\n") if p.strip()]
    norm = [_norm(w["word"]) for w in words]
    anchors: list[dict] = []
    cursor = 0
    for i, para in enumerate(paras):
        want = [_norm(w) for w in re.findall(r"[A-Za-z0-9-]+", para)[:4]]
        best = (0, -cursor)
        for k in range(cursor, min(len(words) - len(want), cursor + 600)):
            score = sum(
                1 if a and b and (a.startswith(b[:5]) or b.startswith(a[:5])) else 0
                for a, b in zip(want, norm[k : k + len(want)])
            )
            if score > best[0]:
                best = (score, -k)
        if best[0] < max(1, len(want) // 2):
            raise SystemExit(f"paragraph {i}: weak match ({best[0]}/{len(want)}) for {want}")
        k = -best[1]
        anchors.append({"index": i, "start_s": words[k]["start_s"], "opening": words[k]["word"]})
        cursor = k + 1
    return anchors


def synth_bed(path: Path, seconds: float) -> None:
    """Dark minimal harmonic pulse, 120 BPM. Original synthesis, zero copyright."""
    rate = 44100
    n = int(seconds * rate)
    beat = 60.0 / 120.0
    try:
        import numpy as np

        t = np.arange(n) / rate
        out = np.zeros(n, dtype=np.float64)
        # A minor drone: A1 55, E2 82.41, C3 130.81 with slow beating.
        for f, amp in ((55.0, 0.30), (82.41, 0.16), (130.81, 0.09), (164.81, 0.05)):
            out += amp * np.sin(2 * math.pi * f * t + 0.7 * np.sin(2 * math.pi * 0.05 * t))
        # Pulse every beat, decaying.
        pulse = np.zeros(n)
        for k in range(int(seconds / beat)):
            s = int(k * beat * rate)
            length = min(int(0.22 * rate), n - s)
            env = np.exp(-np.arange(length) / (0.06 * rate))
            pulse[s : s + length] += env * np.sin(2 * math.pi * 220.0 * np.arange(length) / rate) * 0.08
        out = out * 0.5 + pulse
        out *= 0.18 / max(1e-9, np.max(np.abs(out)))
        pcm = (out * 32767).astype("<i2")
    except ImportError:
        pcm = bytearray()
        for i in range(n):
            tt = i / rate
            v = 0.18 * math.sin(2 * math.pi * 55.0 * tt) + 0.09 * math.sin(2 * math.pi * 82.41 * tt)
            pcm += int(v * 32767).to_bytes(2, "little", signed=True)
        pcm = bytes(pcm)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(pcm) if not isinstance(pcm, (bytes, bytearray)) else pcm)


SFX_SPECS = [
    ("slam.mp3", 0.6, "Tight deep sub-bass cinematic impact hit, minimal dark tech keynote style, clean dry tail"),
    ("scan_sweep.mp3", 1.6, "Crisp futuristic digital laser scanner sweep, clean subtle high-tech swoosh, no distortion"),
    ("cut_snap.mp3", 0.5, "Sharp metallic glass scissor snap click, tactile luxury UI transition"),
    ("ui_click.mp3", 0.4, "Minimal crisp precision tactile mechanical switch click, Apple keynote UI sound"),
    ("node_ping.mp3", 0.6, "Soft crystalline glass harmonic ping, subtle high-tech data node activation"),
    ("lock_thud.mp3", 0.7, "Authoritative heavy vault mechanical lock engaging, low clean thud"),
    ("verify_chime.mp3", 1.0, "Warm subtle two-note crystalline major fifth confirmation chime, minimal luxury software"),
]


def main() -> None:
    key = api_key()
    for d in (AUDIO, SFX, SRC):
        d.mkdir(parents=True, exist_ok=True)
    script = spoken_script()
    (SRC / "narration_text.txt").write_text(script, encoding="utf-8")

    # 1. Narration with exact timestamps (reused when already generated for this text).
    alignment_file = SRC / "narration_alignment_raw.json"
    text_file = SRC / "narration_text.txt"
    cached = (
        (AUDIO / "narration.mp3").exists()
        and alignment_file.exists()
        and text_file.exists()
        and text_file.read_text(encoding="utf-8") == script
    )
    if cached:
        payload = json.loads(alignment_file.read_text(encoding="utf-8"))
        print("narration: reusing existing audio and alignment")
    else:
        raw = post(
            f"/text-to-speech/{VOICE_ID}/with-timestamps?output_format=mp3_44100_128",
            {
                "text": script,
                "model_id": MODEL_ID,
                "voice_settings": {"stability": 0.42, "similarity_boost": 0.80, "style": 0.25},
            },
            key,
        )
        payload = json.loads(raw)
        (AUDIO / "narration.mp3").write_bytes(base64.b64decode(payload["audio_base64"]))
        alignment_file.write_text(raw.decode("utf-8"), encoding="utf-8")
    words = words_from_alignment(payload.get("normalized_alignment") or payload["alignment"])
    (SRC / "narration_timestamps.json").write_text(json.dumps(words, indent=1), encoding="utf-8")
    anchors = paragraph_anchors(words, script)
    total = round(words[-1]["end_s"] + 2.5, 3)
    (SRC / "narration_anchors.json").write_text(
        json.dumps({"anchors": anchors, "total_s": total}, indent=1), encoding="utf-8"
    )
    print(f"narration: {len(words)} words, {total:.2f}s, {len(anchors)} paragraph anchors")

    # 2. SFX (fallback: short synthesized taps).
    for name, dur, text in SFX_SPECS:
        out = SFX / name
        if out.exists() and out.stat().st_size > 1000:
            print(f"sfx {name}: exists")
            continue
        try:
            data = post("/sound-generation", {"text": text, "duration_seconds": dur}, key)
            out.write_bytes(data)
            print(f"sfx {name}: generated")
        except (urllib.error.HTTPError, urllib.error.URLError) as exc:
            print(f"sfx {name}: API failed ({exc}); local fallback")
            synth_bed(out.with_suffix(".wav"), dur)
            out.write_bytes(out.with_suffix(".wav").read_bytes())

    # 3. Bed.
    bed = AUDIO / "bed.wav"
    if not bed.exists():
        synth_bed(bed, total)
    print(f"bed: {bed}")

    # 4. Cue map shared by the audio mix and the composition.
    a = {x["index"]: x["start_s"] for x in anchors}
    cues = [
        {"name": "slam", "at_s": round(a[0] + 0.10, 3)},
        {"name": "cut_snap", "at_s": round(a[0] + 3.10, 3)},
        {"name": "slam", "at_s": round(a[1] + 0.05, 3)},
        {"name": "cut_snap", "at_s": round(a[1] + 1.90, 3)},
        {"name": "cut_snap", "at_s": round(a[1] + 3.20, 3)},
        {"name": "scan_sweep", "at_s": round(a[1] + 5.60, 3)},
        {"name": "ui_click", "at_s": round(a[2] + 0.30, 3)},
        {"name": "node_ping", "at_s": round(a[2] + 1.60, 3)},
        {"name": "lock_thud", "at_s": round(a[3] + 8.20, 3)},
        {"name": "node_ping", "at_s": round(a[4] + 1.20, 3)},
        {"name": "verify_chime", "at_s": round(a[4] + 10.60, 3)},
        {"name": "cut_snap", "at_s": round(a[5] + 12.00, 3)},
        {"name": "ui_click", "at_s": round(a[6] + 0.40, 3)},
        {"name": "verify_chime", "at_s": round(max(0.0, total - 2.2), 3)},
    ]
    (SRC / "sfx_cues.json").write_text(json.dumps(cues, indent=1), encoding="utf-8")

    # 5. Mix: narration + ducked bed + cues, then loudnorm two-pass.
    exe = ffmpeg()
    inputs = ["-i", str(AUDIO / "narration.mp3"), "-i", str(bed)]
    filters = [
        "[0:a]aresample=48000,pan=stereo|c0=c0|c1=c0[voice]",
        "[1:a]aresample=48000,volume=0.14,afade=t=in:st=0:d=2,afade=t=out:st="
        f"{max(0.0, total - 3):.2f}:d=3[bed]",
        "[voice][bed]sidechaincompress=threshold=0.05:ratio=8:attack=20:release=400[mix]",
    ]
    labels = ["[mix]"]
    for i, cue in enumerate(cues):
        inputs += ["-i", str(SFX / f"{cue['name']}.mp3")]
        delay = int(cue["at_s"] * 1000)
        filters.append(f"[{i + 2}:a]aresample=48000,volume=0.55,adelay={delay}|{delay}[s{i}]")
        labels.append(f"[s{i}]")
    filters.append("".join(labels) + f"amix=inputs={len(labels)}:duration=longest:normalize=0[pre]")
    pre = AUDIO / "master_pre.wav"
    subprocess.run(
        [exe, "-y", "-hide_banner", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filters),
         "-map", "[pre]", "-t", f"{total:.3f}", str(pre)],
        check=True,
    )

    # Pass 1: measure.
    probe = subprocess.run(
        [exe, "-hide_banner", "-i", str(pre), "-af", "loudnorm=I=-14:TP=-1.3:LRA=11:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, check=False,
    )
    stats = json.loads(probe.stderr[probe.stderr.rfind("{") : probe.stderr.rfind("}") + 1])
    master = AUDIO / "master_audio.wav"
    norm = (
        "loudnorm=I=-14:TP=-1.3:LRA=11"
        f":measured_I={stats['input_i']}:measured_TP={stats['input_tp']}"
        f":measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}"
        ":linear=true"
    )
    subprocess.run(
        [exe, "-y", "-hide_banner", "-loglevel", "error", "-i", str(pre), "-af", norm,
         "-ar", "48000", "-ac", "2", str(master)],
        check=True,
    )
    print(f"master: {master} ({total:.2f}s)")


if __name__ == "__main__":
    sys.exit(main())

