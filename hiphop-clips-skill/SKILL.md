---
name: hiphop-clips
description: Research and edit daily short-form clips for the US hip-hop clip page — find trending artists and hot topics, rank new podcast/interview uploads (Drink Champs, Breakfast Club, VladTV, No Jumper, Club Shay Shay…), pick 30–40 s moments from transcripts, and render branded 9:16 captioned clips with post copy. Use whenever the user asks for clips, today's picks, hip-hop topics, podcast moments, "find me clips", "make the posts", or to cut/edit a specific YouTube moment for the page.
---

# Hip-hop clip page: research → pick → edit

The page posts about **10 posts a day**: 30–40 s moments from rapper interviews and hip-hop podcasts, plus narrated recaps, countdowns and deep dives. Each one is branded and credits its source. Research, picking and editing all happen here.

Skill dir: `~/.agents/skills/hiphop-clips` (symlinked into `~/.claude/skills/`) (below, `$S`). Python: `$S/.venv311/bin/python` (3.11; MediaPipe and Chatterbox don't support newer versions). Define once per shell:

```
S=~/.agents/skills/hiphop-clips
PY() { "$S/.venv311/bin/python" "$@"; }   # a function: zsh will not word-split a string variable
```

## Start here: settings and preferences

**Before any work, find the workspace with `PY $S/scripts/hiffi.py where`, then read its `settings.toml` in full and follow it.** It holds the page details, daily mix, approval mode, brand colours and fonts, clip lengths, voice engine, image rules, loudness, fact rules, history thresholds, research sources, and `[preferences] notes`: dated feedback from the team. A note there overrides anything in this file.

- When the user gives feedback that should apply to future work ("don't use X", "always do Y"), append a dated line to `[preferences] notes`, or change the matching setting, and tell them you did.
- `PY $S/scripts/hiffi.py get voice.engine` prints one value. Scripts read the file directly, so a changed value takes effect on the next run.
- **Where the workspace is:** `HIFFI_HOME` if set; otherwise the workspace you are standing in (any folder above the current one with `settings.toml` and `history.jsonl`); otherwise the one remembered in `~/.config/hiffi/workspace`. If there is none, the first run creates it in the current folder and remembers it, so run the first command (or `setup.sh`) from the folder that should hold everything. `settings.default.toml` in the skill is only the template for new workspaces.
- Never hardcode the workspace path. History stores file paths relative to it, so the whole folder can be moved or copied to another machine.

## Folder layout (always use it)

```
<workspace>/                          (hiffi.py where)
├── settings.toml   history.jsonl   README.md
├── brand/  reference/  share/
├── library/      images/ videos/ sfx/ music/: media the user supplies for reuse in any post
└── days/YYYY-MM-DD/
    ├── 1-research/   report.md, videos.csv, picks.md, transcripts/
    ├── 2-final/      NN-slug.mp4 (+ NN-slug-thumb.jpg) and posts.md: the only folder the team uploads from
    ├── 3-projects/   NN-slug/  one per narrated post: the HyperFrames project + source/ (script, voice, words) + credits.md
    └── 4-work/       scratch: downloads, test takes, old versions; safe to delete
```

- `PY $S/scripts/hiffi.py day [YYYY-MM-DD]` creates and prints a day's folders. `PY $S/scripts/hiffi.py post <NN> "<slug>"` prints the final file and project folder for a post.
- **Numbering:** one post number per day across all formats (`01`–`08` clips, `09`… recaps and the rest). The same `NN-slug` names the final file, the project folder and the history entry.
- **Media the user supplies** (images, b-roll or video inserts, sound effects, music) goes in the post's `3-projects/NN-slug/inputs/{images,videos,sfx,music}/`, which `hiffi.py post` creates. Reusable media goes in `library/` instead. Before building any post, look in both and use what is there; ask if it isn't clear where an item belongs in the edit. Copy what you use into the project's `assets/` (never move or edit the originals), and list each item in `credits.md` with its source and license if the user gave one.
- Never write outputs anywhere else: no new folders at the day root, no files at the workspace root. Superseded versions and test takes go to `4-work/`, never next to finals.

## 0. Setup (first time, or if a tool is missing)

```
$S/setup.sh   # brew ffmpeg, yt-dlp, whisper-cpp, uv; py3.11 venv; whisper + face models; creates the workspace and settings.toml
```

**Brand:** see `[page]` and `[brand]` in settings. The logo (`brand/hiffi-logo.png`) is a stand-in cut from the 150 px Instagram avatar; ask the user for the original file. When reviewing past content, skip the newest `page.review_ignore_newest_posts` posts.

## 1. Research: what's hot, and which new videos cover it

```
PY $S/scripts/find_videos.py [--date YYYY-MM-DD]
```

This writes `1-research/report.md` and `videos.csv` for the day. They hold the trending artists (counted from news headlines), the hot-topic headlines (an artist plus a drama or news word), and recent uploads from the configured channels, ranked by views per hour, trending-artist mentions and drama words.

Then **add to it with WebSearch** for today's stories ("hip hop news today", "<top artist> responds", "rapper beef this week"). Feeds miss stories that blew up on social media. If a big story has no video in the report, search YouTube for interviews about it and add the URLs yourself.

Sources live in `[research]` in settings.toml: channel IDs, news feeds, the artist list and drama words. To add a channel, run `curl -sL -A Mozilla/5.0 https://www.youtube.com/@<handle> | grep -o '"externalId":"[^"]*"' | head -1`, then confirm `https://www.youtube.com/feeds/videos.xml?channel_id=<id>` shows the right channel name. Handles often resolve to the wrong channel.

## 2. Pick the moments (your judgment, not keywords)

For each strong candidate video, read the transcript around the topic:

```
PY $S/scripts/transcript.py <url> [--from 2400 --to 3000]
```

It tries YouTube captions and falls back to local whisper when YouTube rate-limits (HTTP 429), which happens after many requests. Whisper takes about 1 s per second of audio, so pass `--from/--to` on long episodes. Each transcript is also saved to `1-research/transcripts/`. Use the title, chapter guesses and the hot-topic list to aim the window.

A good clip:
- **Hooks in the first 2–3 s.** It starts on the claim, the question or the name, not on "so, uh, anyway".
- **Is self-contained.** A viewer with no context understands who is talking and about whom. If "he" isn't clear, start earlier or put the name in the hook text.
- **Ends on the payoff** (punchline, reveal, strong opinion), not mid-thought. It runs 30–40 s, and a perfect 25 s or 45 s is fine.
- **Has no sponsor reads, ads, or "like and subscribe".** Watch the transcript for lawyer, insurance and app ads.
- **Avoids long stretches of copyrighted music.** Music is what Content ID catches most.
- **Gives a mix across the day:** different artists and channels; mostly hot topics, plus some evergreen stories.

Write `1-research/picks.md` as one table: #, source channel, URL, start–end (seconds), hook text (max about 8 words, all caps reads best), why it works, post caption, and 5–8 hashtags. Every row must have passed `history.py check` (note any WARN and why it is still new). If `approval.mode` is `ask`, **show the picks to the user and wait for approval** before rendering. If it is `auto`, render without waiting and list every pick in the report.

## Content history: never make the same post twice

Every post ever made is recorded in the workspace's `history.jsonl`, one line per post. It is shared across days, so it is the only place that knows what was already made. Never edit it by hand, and never delete it.

```
H() { PY "$S/scripts/history.py" "$@"; }
H check --format clip --video <url> --start 299 --end 336 --title "..." --artists "Cardi B,Mona"
H check --format recap --story yella-beezy-mo3-trial --title "..." --artists "Yella Beezy"
H add   --format <clip|recap|countdown|deep-dive> --story <key> --title "..." --artists "..." \
         [--video <url> --start <s> --end <s>] --file <2-final/NN-slug.mp4> [--sources <url,url>]
H list --days 30
```

- **Story key:** one stable slug per real-world story or idea, reused across days: `yella-beezy-mo3-trial`, `lil-durk-case`, `drake-top-10-purchases`. Run `H list` first and reuse an existing key when the story is the same, rather than inventing a new one.
- **Blocked (`DUPLICATE`, exit 1):** the same source video with an overlapping time range, or the same story in the same format. Drop the pick. The only exception is a genuinely new development (a verdict, a release, a new statement): record it with `--update "what is new"`, and the new post must lead with that development, not repeat the old one.
- **Warnings (`WARN`):** the same video at a different moment, the same story in a different format, a similar title, or the same artist and format within `history.recent_days`. Allowed, but say in picks.md why it isn't a repeat.
- **When:** run `check` on every candidate before it goes into picks.md, and `add` right after each post is rendered and verified. A skipped or failed post is not added.
- Research (`find_videos.py`) marks videos already clipped as **ALREADY CLIPPED** with the used range.

## 3. Edit: render the clips

```
PY $S/scripts/make_clip.py <url> --start <s> --end <s> \
  --hook "Hook text" --post <NN> --slug <short-name> [--date YYYY-MM-DD]
```

**Cuts land on sentence boundaries.** `--start/--end` are a guide: the script downloads a few seconds either side, transcribes with whisper and moves the start to the beginning of a sentence (up to `clips.boundary_before` earlier, avoiding openers like "And…") and the end to the end of a sentence (preferring up to `clips.boundary_after` later over cutting early), within `clips.min_seconds`–`max_seconds`. It prints the final cut with its first and last words; read them, and if it says no sentence end was found, pick a different moment. `--exact` turns this off. `--plan-only` prints the cut and crop plan without rendering.

It writes `2-final/NN-slug.mp4`, uses `brand.logo` from settings, downloads only that section and outputs 1080×1920 at 30 fps, normalized to `audio.loudness_lufs`. It takes about 25 s per clip.

- **Frame (`[clip_frame]` in settings):** positions match the team's templates exactly: `reference/clip-frame-single.png` and `reference/clip-frame-split.png` in the workspace. Look at them before changing the layout, and keep `[clip_frame]` in sync with them (pixel values were measured from these files). The look is the original dark one: black 1080×1920 background, a white uppercase Arial Black title above the video (two lines at most), and the Hiffi logo bottom-right. **No on-screen source line**: the team removed it, so the source credit goes in the post caption (posts.md) only.
- **Single layout:** one 1080×940 video box. Used for close-ups or when one speaker is clearly talking. Captions sit in the white space under the video.
- **Split layout:** two stacked boxes (1080×645 on top, 1080×661 below) with a thin white gap; left person on top, right person below. Used for wide two-person shots where the speaker can't be told apart. The title moves up and the captions sit across the gap.
- **Switching:** `reframe.py` finds faces (YuNet), measures mouth movement (MediaPipe `jawOpen`) and detects camera cuts; layout changes snap to the source's cuts, and the title and captions move with the layout. `--plan-only` prints the plan without rendering.
- **Vertical sources (`--layout fill`, chosen automatically):** a 1080×940 window of the source, following the face, in the single layout.
- **Captions:** word-timed from local whisper, up to 3 words, uppercase Impact in white with a black outline, the spoken word in yellow (`caption_active`).
- **If the source is already vertical with burned-in captions** (many VladTV and Shorts uploads), pass `--no-captions` or the captions stack on top of each other. Check one frame first if unsure.
- **Always verify** before calling a clip done. Grab 2–3 frames (`ffmpeg -ss 3 -i clip.mp4 -frames:v 1 -vf scale=540:-1 f.jpg`) and look at them: the hook isn't covering a face, the captions are readable, the logo doesn't sit on the source watermark, and the clip starts and ends cleanly.
- Fonts, sizes, colours and every box position come from `[clip_frame]`; change the frame there, not in code. This ffmpeg build has no `drawtext` or `subtitles` filter, so all text is drawn with Pillow and overlaid.

## 3b. Narrated recaps and countdowns

For news with no good clip (court dates, prison updates, chart records), and for countdowns, make a narrated video with HyperFrames. Load `/hyperframes` (and `/hyperframes-cli`, `/hyperframes-registry`) first. Every narrated post is one folder, `3-projects/NN-slug/` (below, `<post>`): the folder is the HyperFrames project, `source/` holds its inputs, and `credits.md` lists sources, images and sounds. Worked examples are in `$S/templates/recap/examples/` (diddy, durk, fifty, beezy, drake); the projects themselves are in `days/2026-11-04/3-projects/09…13`.

1. **Create the folder:** `PY $S/scripts/hiffi.py post <NN> "<slug>"`. If the user supplied references, read `<post>/inputs/sources.md` and everything in `inputs/` first: open every link there as the fact base for the script (the `[facts]` rules still apply), follow the notes, build scenes around the supplied images and videos, and take their credits from the `Media credits` lines. Then write `<post>/source/script.json` (`{"text": "..."}`) and `<post>/source/spec.json` (tag, credit, `fix`, `replace`, scenes), copying the closest example.
2. **Voice:** `PY $S/templates/recap/tts_turbo.py <post> --takes 5`. It writes `source/voice.wav`, `voice-16k.wav` and `voice-words.json` (whisper `-ojf -ml 1 -sow`). Use only the engine in `voice.engine` (Chatterbox Turbo, stock voice; it keeps the take whisper hears best per two-sentence chunk, about 2–3 min per script). It sometimes swaps a word ("he" became "she"). Check the whisper text, then regenerate only the bad chunk and splice it in at the silences. Whisper can skip a whole sentence on a full pass; re-check that stretch alone before assuming the audio dropped it.
   - `tts_eleven.py` exists only for when the user explicitly asks for ElevenLabs (`voice.elevenlabs` is false).
3. **Build:** `PY $S/templates/recap/build.py <post>` writes scene cards, word-timed captions, the brand row and the spec's `credit` into `<post>`. Scene `at` phrases must match the whisper words after `fix`. Put misheard names in the spec's `fix` (`"Beazey": "Beezy"`) and caption merges in `replace` (`["trap boy", "Trapboy"]`). Use `<br>` in a card to stop a single word wrapping onto its own line.
4. **Render:** in `<post>`, `npx --yes hyperframes@0.9.11 render -o ../../4-work/NN-slug-raw.mp4`, then `loudnorm` to `audio.loudness_lufs` into `2-final/NN-slug.mp4`.

The rules:
- **Facts:** follow `[facts]` in settings: dated articles you opened, "reportedly" for single-source claims, a time-sensitivity check before posting.
- **Length:** about `recaps.words` words, a hook question first and a comment question last. Countdowns use `recaps.countdown_seconds`.
- **No cloned voices, and no artist photos unless properly sourced.**
- **Item images on cards** (see the drake example):
    - Only the sources in `images.sources`, never anything in `images.never`. Search with `PY $S/templates/recap/image_search.py "<query>"` and download with `PY $S/templates/recap/image_fetch.py <post>/assets/img "key|query|index"`; downloads are 1280 px with each license saved to `meta.json`. Commons rate-limits (HTTP 429), so space requests a few seconds apart.
    - Look at every image before using it: no watermarks, no faces as the focus, no league or team logos.
    - Label any stand-in with `images.label_stand_ins` (at least 28 px), list every image in `<post>/credits.md`, and credit every image in posts.md under the post (see Deliver).
    - The image frame is a rounded box with a Ken Burns zoom (`class="kb"`) and a dark gradient.

## 3c. Deep dives (16:9, YouTube)

These match the reference edit in `deep_dives.style_reference`, a paper-collage editorial style:
- **Look:** off-white/black/red streaky paper; torn red panels; black-and-white halftone cut-out photos with a white sticker outline.
- **Icons:** pictogram people, courthouse, scales, calendars, documents, polaroids with red string, rubber stamps (ALLEGED, GUILTY), tape labels.
- **Text:** a small red kicker over a huge Archivo Black headline with a red offset shadow.
- **Pace:** a cut or new element every `deep_dives.seconds_per_shot` seconds.

The tools are in `$S/templates/deep-dive/tools/`, and every one takes the post folder. The story-specific parts live in `<post>/source/`: `scenes.py` (one function per scene, keyed to an anchor phrase), `names.json` (whisper split/replace fixes), `sfx-plan.json`, `thumb.json`. Copy them from `$S/templates/deep-dive/examples/yella-beezy-mo3/` and adapt. The finished example is `days/2026-11-04/3-projects/14-yella-beezy-mo3-deep-dive/`.

The steps (`T=$S/templates/deep-dive/tools`):
1. **Script.** About 400–500 words from dated, fetched articles, neutral ("accused", "prosecutors allege", never guilt). Spell out numbers for the voice. Save as `<post>/source/script.json`, a list of paragraphs.
2. **Narration.** `PY $T/tts_deep.py <post>` (Chatterbox Turbo, best of 5 takes per chunk) writes `source/voice.wav`. Run `whisper-cli -ojf -ml 1 -sow` on `source/voice-16k.wav` to get `source/voice-words.json`. Add misheard and split names to `source/names.json`, or anchors won't match.
3. **Photos.** Only `images.sources`. People with no free photo get a pictogram silhouette plus a name label. Cut-outs: `npx hyperframes remove-background`, then `PY $T/halftone.py <cutout.png> <out.png>`. List every asset in `<post>/credits.md`, with CC BY credits in the YouTube description.
4. **Art and music.** `PY $T/textures.py <post>` (paper), `PY $T/texas.py <post>` (maps, if needed), `PY $T/bed.py <post> [seconds]` (original music bed).
5. **Build and check.** `PY $T/build_deep.py <post>`, `PY $T/sfx.py <post>`, then `build_deep.py` again. Then `npx --yes hyperframes@0.9.11 check` in `<post>` (a plain `npx hyperframes` can resolve to an unpublished version) and snapshot every scene with `snapshot --at …`.
   - Headlines anchored to words late in a short scene get cut off, so anchor them early (`at=0.15`).
   - Stamps on black scenes need the `onblack` style, which `Scene` applies automatically.
6. **Render and mix.** Render with `-q standard` to `4-work/`, then two-pass `loudnorm` to `audio.loudness_lufs` and libx264 CRF 22 into `2-final/NN-slug.mp4` (about 135 MB for 3 min). Keep the bed about 20 dB under the voice.
7. **Thumbnail.** `PY $T/thumb.py <post> 2-final/NN-slug-thumb.jpg`. If it shows a person next to a quote, attribute the quote on the image ("— says the key witness").

**Sound effects: sparse, varied, motivated.** The user rejected a whoosh on every cut; limits are in `[deep_dives]`.
- **Sparse.** At most `sfx_max` in the video. Most cuts get no sound; the music bed carries them.
- **Motivated.** Only section turns (a new date, "then came the twist"), the stamps that matter, money reveals, jail bars and the end card.
- **Matched to the action:** paper for documents, shutter for polaroids, pencil for strike-throughs, page flip for calendars, one typewriter tick for one key headline, bills for cash, metal for bars, a deep low hit only for the 2–3 biggest reveals.
- **Varied.** Never the same sample twice in a row, at most `sfx_same_sample_max` uses of one sample, with small pitch and gain variation.
- **Quiet and clear of speech.** Peaks at least `sfx_below_voice_db` under the narration, and the loud part never sits on a name, number or quote.

`sfx.py` does this from `source/sfx-plan.json`: it renders each cue to `assets/sfx/cue-NN.wav`, nudges it off protected words, and writes `source/sfx-cues.md` for the user to review. The sample library (CC0 Freesound plus one Pixabay) is `$S/assets/sfx/` with `LICENSES.md`; add samples with `PY $T/fetch_sfx.py` (it queries the Openverse API directly, because `media-use resolve --type sfx` fell back to whooshes when Openverse timed out). Credit every sample in `credits.md`.

## 4. Deliver

Every finished video goes in `2-final/` as `NN-slug.mp4`, with `2-final/posts.md`: a table of all posts, then one block per post containing the filename, the caption with the hook line first, the hashtags and the source credit line. For recaps, countdowns and deep dives, add an `Images:` line after it that credits every image used, from `meta.json`: `title, author, source, license`, one per image, separated by `; ` (for example `Drake at the 2016 Junos, Jason Hargrove, Wikimedia Commons, CC BY 2.0`). Include images the user supplied, using the source they gave or `supplied by the team`. Record each finished post with `history.py add`. Report what was rendered, what was skipped and why (including history duplicates), and anything not verified.

## Copyright guardrails

The page has about 100k followers and the user has raised copyright risk. Lower the risk, and never claim it's gone:
- Always credit the source channel in the post caption (the team removed the on-screen source line on 2026-11-05).
- Keep it short (≤ 40 s) and never re-upload whole segments or episodes.
- Make it more transformative with an original hook headline, captions, and commentary or reaction where possible.
- Skip clips that are mostly music, music videos or concert footage.
- If the user asks whether something is "safe", say it's a risk tradeoff, not legal clearance.
