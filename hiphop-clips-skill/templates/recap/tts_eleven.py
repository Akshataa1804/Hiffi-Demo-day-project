"""ElevenLabs narration with word timings. Opt-in only: settings.toml has voice.elevenlabs = false by default.
Needs ELEVENLABS_API_KEY in the environment.

usage: tts_eleven.py <post-dir> [--voice ID] [--model eleven_v4]
Reads <post-dir>/source/script.json; writes source/voice.mp3, voice.wav and voice-words.json
(whisper-cli JSON shape, so build.py reads it unchanged).
"""
import argparse
import base64
import json
import os
import subprocess
import urllib.request
from pathlib import Path

LIAM = "TX3LPaxmHKxFdv7VOQHJ"


def synthesize(text, voice, model):
    body = {"text": text, "model_id": model, "language_code": "en",
            "voice_settings": {"stability": 0.45, "similarity_boost": 0.75, "style": 0.3, "use_speaker_boost": True}}
    request = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}/with-timestamps?output_format=mp3_44100_128",
        data=json.dumps(body).encode(), method="POST",
        headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"], "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.load(response)


def words_from_alignment(alignment):
    words, current, start, end = [], "", None, None
    for char, s, e in zip(alignment["characters"], alignment["character_start_times_seconds"],
                          alignment["character_end_times_seconds"]):
        if char.isspace():
            if current:
                words.append((current, start, end))
            current, start = "", None
            continue
        if start is None:
            start = s
        current, end = current + char, e
    if current:
        words.append((current, start, end))
    return {"transcription": [{"text": " " + w, "offsets": {"from": int(s * 1000), "to": int(e * 1000)}}
                              for w, s, e in words if any(c.isalnum() for c in w)]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("post", type=Path)
    parser.add_argument("--voice", default=LIAM)
    parser.add_argument("--model", default="eleven_v4")
    args = parser.parse_args()
    source = args.post.expanduser().resolve() / "source"
    text = json.loads((source / "script.json").read_text())["text"]
    result = synthesize(text, args.voice, args.model)
    (source / "voice.mp3").write_bytes(base64.b64decode(result["audio_base64"]))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(source / "voice.mp3"), "-ar", "44100", "-ac", "1",
                    str(source / "voice.wav")], check=True)
    (source / "voice-words.json").write_text(json.dumps(words_from_alignment(result["alignment"])))
    print(source.parent.name, len(text), "chars")


if __name__ == "__main__":
    main()
