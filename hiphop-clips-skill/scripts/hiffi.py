#!/usr/bin/env python3
import argparse
import os
import re
import shutil
import sys
import tomllib
from datetime import date
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
DEFAULTS = SKILL / "settings.default.toml"
POINTER = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "hiffi" / "workspace"
DAY_FOLDERS = ("research", "final", "projects", "work")
INPUT_KINDS = ("images", "videos", "sfx", "music")


def is_workspace(path):
    return (path / "settings.toml").exists() and (path / "history.jsonl").exists()


def find_home():
    if os.environ.get("HIFFI_HOME"):
        return Path(os.environ["HIFFI_HOME"]).expanduser().resolve(), False
    here = Path.cwd().resolve()
    for folder in (here, *here.parents):
        if is_workspace(folder):
            return folder, False
    if POINTER.exists():
        remembered = Path(POINTER.read_text().strip())
        if is_workspace(remembered):
            return remembered, False
    return here, True


def remember(home):
    POINTER.parent.mkdir(parents=True, exist_ok=True)
    POINTER.write_text(f"{home}\n")


def merge(base, override):
    merged = dict(base)
    for key, value in override.items():
        merged[key] = merge(base[key], value) if isinstance(value, dict) and isinstance(base.get(key), dict) else value
    return merged


def settings():
    defaults = tomllib.loads(DEFAULTS.read_text())
    live = HOME / "settings.toml"
    return merge(defaults, tomllib.loads(live.read_text())) if live.exists() else defaults


def workspace(key):
    return HOME / settings()["workspace"][key]


def day(when=None, create=True):
    config = settings()["workspace"]
    root = HOME / config["days"] / (when or date.today().isoformat())
    folders = {name: root / config[name] for name in DAY_FOLDERS}
    if create:
        for folder in folders.values():
            folder.mkdir(parents=True, exist_ok=True)
        (folders["research"] / "transcripts").mkdir(exist_ok=True)
    return {"root": root, **folders}


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48].strip("-")


def post_paths(number, title, when=None, ext="mp4"):
    folders = day(when)
    name = f"{int(number):02d}-{slugify(title)}"
    return {"name": name, "final": folders["final"] / f"{name}.{ext}", "project": folders["projects"] / name}


def init():
    HOME.mkdir(parents=True, exist_ok=True)
    remember(HOME)
    live = HOME / "settings.toml"
    if not live.exists():
        shutil.copy(DEFAULTS, live)
        print(f"created {live}")
    readme = HOME / "README.md"
    if not readme.exists():
        shutil.copy(SKILL / "assets/workspace-README.md", readme)
    for key in ("days", "brand", "reference", "share", "library"):
        workspace(key).mkdir(parents=True, exist_ok=True)
    for kind in INPUT_KINDS:
        (workspace("library") / kind).mkdir(exist_ok=True)
    for frame in (SKILL / "assets/reference").glob("*.png"):
        target = workspace("reference") / frame.name
        if not target.exists():
            shutil.copy(frame, target)
    logo = HOME / settings()["brand"]["logo"]
    if not logo.exists():
        shutil.copy(SKILL / "assets/hiffi-logo.png", logo)
    (HOME / settings()["workspace"]["history"]).touch()
    print(f"workspace ready at {HOME}")


def main():
    parser = argparse.ArgumentParser(description="Hiffi workspace: settings and folder layout.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="create the workspace and settings.toml if missing")
    sub.add_parser("where", help="print the workspace folder")
    p = sub.add_parser("day", help="create and print a day's folders")
    p.add_argument("date", nargs="?")
    p = sub.add_parser("post", help="create a post's project folder (with inputs/) and print its paths")
    p.add_argument("number")
    p.add_argument("title")
    p.add_argument("--date")
    p.add_argument("--ext", default="mp4")
    p = sub.add_parser("get", help="print one setting, e.g. voice.engine")
    p.add_argument("key")
    args = parser.parse_args()
    if args.command == "init":
        init()
    elif args.command == "where":
        print(HOME)
    elif args.command == "day":
        for name, path in day(args.date).items():
            print(f"{name:9} {path}")
    elif args.command == "post":
        paths = post_paths(args.number, args.title, args.date, args.ext)
        for kind in INPUT_KINDS:
            (paths["project"] / "inputs" / kind).mkdir(parents=True, exist_ok=True)
        sources = paths["project"] / "inputs" / "sources.md"
        if not sources.exists():
            shutil.copy(SKILL / "assets/inputs-sources.md", sources)
        for name, path in paths.items():
            print(f"{name:9} {path}")
    else:
        value = settings()
        for part in args.key.split("."):
            value = value[part]
        print(value)


HOME, FIRST_RUN = find_home()
if FIRST_RUN:
    print(f"No Hiffi workspace yet: creating one in {HOME} and remembering it.", file=sys.stderr)
    init()

if __name__ == "__main__":
    sys.exit(main())
