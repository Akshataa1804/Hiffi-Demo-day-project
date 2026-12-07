# Hiffi workspace

Everything the Hiffi pipeline makes lives here. The agent reads `settings.toml` before any work.

```
hiphop-clips/
├── settings.toml        settings and team preferences (edit this to change how the agent works)
├── history.jsonl        every post ever made, so nothing is made twice (never edit by hand)
├── README.md            this map
├── brand/               logo and brand assets
├── reference/           reference edits to copy the style of
├── share/               things for the team: the skill zip
├── library/             reusable media for any post: images/, videos/, sfx/, music/
└── days/
    └── YYYY-MM-DD/
        ├── 1-research/  report.md, videos.csv, picks.md, transcripts/
        ├── 2-final/     finished videos (NN-name.mp4) and posts.md: upload from here only
        ├── 3-projects/  one folder per narrated post: editable project, voice, images, credits.md
        │   └── NN-slug/inputs/   your references for that post: sources.md (links, notes, credits), images/, videos/, sfx/, music/
        └── 4-work/      scratch: downloads, test takes, old versions. Safe to delete.
```

- Post numbers are shared across folders: `2-final/09-diddy-release-date.mp4` was built from `3-projects/09-diddy-release-date/`.
- Podcast clips have no project folder; they are cut straight from YouTube.
- To change a preference, edit `settings.toml`. Add new feedback as a dated line in `[preferences] notes`.
- Media for one video goes in that post's `inputs/`; media you'll reuse goes in `library/`. The agent checks both before building.
