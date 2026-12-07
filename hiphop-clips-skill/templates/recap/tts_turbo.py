"""Local narration with Chatterbox Turbo (stock voice), best take per chunk by whisper word accuracy.

usage: tts_turbo.py <post-dir> [--takes 5] [--no-words]
Reads <post-dir>/source/script.json ({"text": "..."}); writes source/voice.wav, source/voice-16k.wav and
source/voice-words.json (whisper-cli -ojf -ml 1 -sow word timings for build.py).
"""
import argparse
import asyncio
import difflib
import json
import random
import re
import subprocess
import tempfile
from pathlib import Path

VOICE_PROFILES = {
    "gossip": ("en-US-AvaMultilingualNeural", "+8%", "+3Hz"),
    "warm": ("en-US-AndrewMultilingualNeural", "+7%", "+2Hz"),
}

WHISPER_MODEL = Path.home() / ".cache/whisper/ggml-small.en.bin"
SETTINGS = [{"temperature": 0.7, "top_p": 0.95}, {"temperature": 0.85, "top_p": 0.95}]


def chunks(text, size=2):
    sentences = re.split(r"(?<=[.?!])\s+", text.strip())
    return [" ".join(sentences[i:i + size]) for i in range(0, len(sentences), size)]


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def spell(n):
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("" if n % 10 == 0 else " " + ONES[n % 10])
    if n < 1000:
        return ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + spell(n % 100))
    if 2000 <= n < 2100:
        return "twenty " + spell(n % 100) if n % 100 >= 10 else "two thousand" + ("" if n % 100 == 0 else " " + spell(n % 100))
    if n < 1_000_000:
        return spell(n // 1000) + " thousand" + ("" if n % 1000 == 0 else " " + spell(n % 1000))
    return spell(n // 1_000_000) + " million" + ("" if n % 1_000_000 == 0 else " " + spell(n % 1_000_000))


def normalize(text):
    text = re.sub(r"\$(\d[\d,]*)( million)?", lambda m: m.group(1) + (m.group(2) or "") + " dollar", text)
    text = re.sub(r"\d[\d,]*", lambda m: spell(int(m.group().replace(",", ""))), text)
    return re.sub(r"[^a-z' ]", " ", text.lower().replace("-", " ")).split()


def accuracy(wav, sr, text):
    import torchaudio
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "take.wav"
        torchaudio.save(str(path), torchaudio.functional.resample(wav, sr, 16000), 16000)
        heard = subprocess.run(["whisper-cli", "-m", str(WHISPER_MODEL), "-f", str(path), "-nt", "-np"],
                               capture_output=True, text=True).stdout
    return difflib.SequenceMatcher(None, normalize(text), normalize(heard)).ratio()


def narrate(model, text, takes):
    import torch
    parts = []
    for chunk in chunks(text):
        best = None
        for take in range(takes):
            settings = SETTINGS[take % len(SETTINGS)]
            wav = model.generate(chunk, **settings)
            score = accuracy(wav, model.sr, chunk)
            if best is None or score > best[0]:
                best = (score, wav)
            if score > 0.95:
                break
        print(f"  {best[0]:.2f}  {chunk[:60]}", flush=True)
        parts += [best[1], torch.zeros(1, int(model.sr * random.uniform(0.25, 0.45)))]
    return torch.cat(parts[:-1], dim=1)


def word_timings(source):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(source / "voice.wav"), "-ar", "16000", "-ac", "1",
                    str(source / "voice-16k.wav")], check=True)
    subprocess.run(["whisper-cli", "-m", str(WHISPER_MODEL), "-f", str(source / "voice-16k.wav"), "-ojf", "-ml", "1",
                    "-sow", "-np", "-of", str(source / "voice-words")], check=True, capture_output=True)


def synth_edge(text: str, out_wav: Path, profile: str = "gossip"):
    """Synthesize warm conversational narration via Edge Neural TTS -> 48kHz mono WAV."""
    import edge_tts

    voice, rate, pitch = VOICE_PROFILES.get(profile, VOICE_PROFILES["gossip"])
    with tempfile.TemporaryDirectory() as tmp:
        mp3_path = Path(tmp) / "raw.mp3"
        asyncio.run(edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(mp3_path)))
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3_path), "-ar", "48000", "-ac", "1", str(out_wav)],
            check=True,
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("post", type=Path)
    parser.add_argument("--takes", type=int, default=5)
    parser.add_argument("--voice", choices=["gossip", "warm", "chatterbox"], default="gossip")
    parser.add_argument("--no-words", action="store_true", help="skip the 16 kHz copy and whisper word timings")
    args = parser.parse_args()
    source = args.post.expanduser().resolve() / "source"
    text = json.loads((source / "script.json").read_text())["text"]
    voice_wav = source / "voice.wav"

    used_edge = False
    if args.voice in VOICE_PROFILES:
        try:
            synth_edge(text, voice_wav, args.voice)
            used_edge = True
        except Exception as exc:
            print(f"  edge voice ({args.voice}) fallback to chatterbox: {exc}", flush=True)

    if not used_edge:
        import torch
        import torchaudio
        from chatterbox.tts_turbo import ChatterboxTurboTTS

        random.seed(7)
        device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
        model = ChatterboxTurboTTS.from_pretrained(device=device)
        torchaudio.save(str(voice_wav), narrate(model, text, args.takes), model.sr)

    if not args.no_words:
        word_timings(source)
    print("wrote", voice_wav)


if __name__ == "__main__":
    main()
