"""Narration, SFX cues, and the mastered mix for the 90 s launch film.

Reuses the ElevenLabs helpers from generate_elevenlabs_audio.py. The API key is
read from .env only; it is never printed or written.
"""

from __future__ import annotations

import base64
import json
import subprocess
import wave
from pathlib import Path

from generate_elevenlabs_audio import (
    API,
    AUDIO,
    MODEL_ID,
    SFX,
    SFX_SPECS,
    SRC,
    VOICE_ID,
    api_key,
    ffmpeg,
    paragraph_anchors,
    post,
    synth_bed,
    words_from_alignment,
)

SCRIPT = (
    "Your AI answers fast. But it cannot show the link between two documents, or the fact that "
    "changed last month. When records are missing, it guesses.\n"
    "That guess costs money. False alarms. Hours per case. Closed platforms with high fees.\n"
    "Meet Provenant. It runs on HydraDB and SelfGraph. It connects to the AI you already use over "
    "MCP: OpenCode, Claude, Copilot, or ChatGPT. One config line. No extra API key.\n"
    "We tested it live, in one take. Opus alone missed three sanctions matches. Haiku with "
    "Provenant caught all three, refused to guess on missing court records, and locked two tickets.\n"
    "You can run your own. Clone the repo. Start HydraDB with make up. Load the graph with make "
    "ingest. Then add Provenant to your AI with one MCP line, call provenant_check_sources, and "
    "ask your first question.\n"
    "On MultiHop-RAG, with the same Claude Haiku, Provenant found the right articles "
    "seventy-eight point eight percent of the time. Vector RAG found them fifty-eight point six "
    "percent. Accuracy was fifty-seven point six against fifty point six.\n"
    "Every number reruns with make eval. Vector RAG guesses. Provenant proves it."
)


def main() -> None:
    key = api_key()
    script = SCRIPT
    (SRC / "narration90_text.txt").write_text(script, encoding="utf-8")
    align_file = SRC / "narration90_alignment_raw.json"
    if (AUDIO / "narration90.mp3").exists() and align_file.exists():
        payload = json.loads(align_file.read_text(encoding="utf-8"))
        print("narration90: reusing existing audio and alignment")
    else:
        raw = post(
            f"/text-to-speech/{VOICE_ID}/with-timestamps?output_format=mp3_44100_128",
            {"text": script, "model_id": MODEL_ID,
             "voice_settings": {"stability": 0.42, "similarity_boost": 0.80, "style": 0.25}},
            key,
        )
        payload = json.loads(raw)
        (AUDIO / "narration90.mp3").write_bytes(base64.b64decode(payload["audio_base64"]))
        align_file.write_text(raw.decode("utf-8"), encoding="utf-8")
    words = words_from_alignment(payload.get("normalized_alignment") or payload["alignment"])
    (SRC / "narration90_timestamps.json").write_text(json.dumps(words, indent=1), encoding="utf-8")
    anchors = paragraph_anchors(words, script)
    total = round(words[-1]["end_s"] + 2.5, 3)
    (SRC / "narration90_anchors.json").write_text(
        json.dumps({"anchors": anchors, "total_s": total}, indent=1), encoding="utf-8")
    print(f"narration90: {len(words)} words, {total:.2f}s, {len(anchors)} paragraph anchors")

    for name, dur, text in SFX_SPECS:
        out = SFX / name
        if out.exists() and out.stat().st_size > 1000:
            continue
        try:
            out.write_bytes(post("/sound-generation", {"text": text, "duration_seconds": dur}, key))
        except Exception as exc:  # noqa: BLE001
            print(f"sfx {name}: API failed ({exc}); local fallback")
            synth_bed(out.with_suffix(".wav"), dur)

    bed = AUDIO / "bed90.wav"
    if not bed.exists():
        synth_bed(bed, total)

    a = {x["index"]: x["start_s"] for x in anchors}
    cues = [
        {"name": "slam", "at_s": round(a[0] + 0.10, 3)},
        {"name": "cut_snap", "at_s": round(a[0] + 0.55 * (a[1] - a[0]), 3)},
        {"name": "slam", "at_s": round(a[1] + 0.05, 3)},
        {"name": "cut_snap", "at_s": round(a[1] + 0.45 * (a[2] - a[1]), 3)},
        {"name": "ui_click", "at_s": round(a[2] + 0.30, 3)},
        {"name": "node_ping", "at_s": round(a[2] + 0.55 * (a[3] - a[2]), 3)},
        {"name": "lock_thud", "at_s": round(a[3] + 0.62 * (a[4] - a[3]), 3)},
        {"name": "scan_sweep", "at_s": round(a[4] + 0.10, 3)},
        {"name": "node_ping", "at_s": round(a[4] + 0.55 * (a[5] - a[4]), 3)},
        {"name": "verify_chime", "at_s": round(a[5] + 0.55 * (a[6] - a[5]), 3)},
        {"name": "cut_snap", "at_s": round(a[6] + 0.40, 3)},
        {"name": "verify_chime", "at_s": round(max(0.0, total - 2.0), 3)},
    ]
    (SRC / "sfx90_cues.json").write_text(json.dumps(cues, indent=1), encoding="utf-8")

    exe = ffmpeg()
    inputs = ["-i", str(AUDIO / "narration90.mp3"), "-i", str(bed)]
    filters = [
        "[0:a]aresample=48000,pan=stereo|c0=c0|c1=c0[voice]",
        f"[1:a]aresample=48000,volume=0.12,afade=t=in:st=0:d=2,afade=t=out:st={max(0.0, total - 3):.2f}:d=3[bed]",
        "[voice][bed]sidechaincompress=threshold=0.05:ratio=8:attack=20:release=400[mix]",
    ]
    labels = ["[mix]"]
    for i, cue in enumerate(cues):
        inputs += ["-i", str(SFX / f"{cue['name']}.mp3")]
        delay = int(cue["at_s"] * 1000)
        filters.append(f"[{i + 2}:a]aresample=48000,volume=0.55,adelay={delay}|{delay}[s{i}]")
        labels.append(f"[s{i}]")
    filters.append("".join(labels) + f"amix=inputs={len(labels)}:duration=longest:normalize=0[pre]")
    pre = AUDIO / "master90_pre.wav"
    subprocess.run([exe, "-y", "-hide_banner", "-loglevel", "error", *inputs,
                    "-filter_complex", ";".join(filters), "-map", "[pre]", "-t", f"{total:.3f}", str(pre)], check=True)
    probe = subprocess.run([exe, "-hide_banner", "-i", str(pre), "-af",
                            "loudnorm=I=-14:TP=-1.3:LRA=11:print_format=json", "-f", "null", "-"],
                           capture_output=True, text=True, check=False)
    stats = json.loads(probe.stderr[probe.stderr.rfind("{"):probe.stderr.rfind("}") + 1])
    master = AUDIO / "master_audio90.wav"
    norm = ("loudnorm=I=-14:TP=-1.3:LRA=11"
            f":measured_I={stats['input_i']}:measured_TP={stats['input_tp']}"
            f":measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:linear=true")
    subprocess.run([exe, "-y", "-hide_banner", "-loglevel", "error", "-i", str(pre), "-af", norm,
                    "-ar", "48000", "-ac", "2", str(master)], check=True)
    with wave.open(str(master), "rb") as wav:
        print(f"master90: {master} ({wav.getnframes() / wav.getframerate():.2f}s)")


if __name__ == "__main__":
    main()
