"""Deep-dive narration with Chatterbox Turbo (stock voice), best of 5 takes per chunk by whisper accuracy.

usage: tts_deep.py <post-dir>
Reads source/script.json (a list of paragraphs); writes source/chunks/chunk_P_C.wav + chunks.json and
source/voice.wav. Then run whisper-cli -ojf -ml 1 -sow on source/voice-16k.wav for source/voice-words.json.
"""
import json, random, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "recap"))
import torch, torchaudio
from chatterbox.tts_turbo import ChatterboxTurboTTS
from tts_turbo import accuracy, SETTINGS

def sentences(p):
    s = re.split(r"(?<=[.?!])\s+", p.strip())
    out, cur = [], ""
    for x in s:
        if cur and len(cur) + len(x) > 170:
            out.append(cur); cur = x
        else:
            cur = (cur + " " + x).strip()
    return out + [cur]

if len(sys.argv) < 2:
    raise SystemExit(__doc__)
SRC = Path(sys.argv[1]).expanduser().resolve() / "source"
CHUNKS = SRC / "chunks"
CHUNKS.mkdir(exist_ok=True)
random.seed(11)
device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
model = ChatterboxTurboTTS.from_pretrained(device=device)
paras = json.loads((SRC / "script.json").read_text())
parts, log = [], []
for pi, p in enumerate(paras):
    for ci, chunk in enumerate(sentences(p)):
        best = None
        for take in range(5):
            wav = model.generate(chunk, **SETTINGS[take % 2])
            sc = accuracy(wav, model.sr, chunk)
            if best is None or sc > best[0]:
                best = (sc, wav)
            if sc > 0.96:
                break
        torchaudio.save(str(CHUNKS / f"chunk_{pi}_{ci}.wav"), best[1], model.sr)
        log.append({"p": pi, "c": ci, "score": round(best[0], 3), "text": chunk})
        print(pi, ci, round(best[0], 2), chunk[:50], flush=True)
        parts += [best[1], torch.zeros(1, int(model.sr * random.uniform(0.3, 0.45)))]
    parts[-1] = torch.zeros(1, int(model.sr * 0.8))
torchaudio.save(str(SRC / "voice.wav"), torch.cat(parts[:-1], dim=1), model.sr)
(CHUNKS / "chunks.json").write_text(json.dumps(log, indent=1))
print("done")
