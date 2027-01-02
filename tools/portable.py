r"""Builds Claudio Party for friends, into the folder dist:

    ClaudioParty-VERSION.exe    the launcher. A double-click opens it, on any Windows PC, without installing anything
    GAME-CONTENT.zip            one for each game. The launcher downloads it when somebody plays that game
    common-CONTENT.zip          the code that the games share
    games.json                  where everything is. The launcher reads it from the newest release
    games\GAME-VERSION.exe      each game alone, without the launcher, for somebody who only wants that one. They are not published

    python tools/portable.py    builds what does not match the code any more, and leaves the rest as it is

The .exe is package\ClaudioParty.exe, the program in tools\launcher, with a zip of the launcher and Python behind it. VERSION is the
release in which the launcher changed the last time. If it has not changed since, the same file goes into the next release too.

CONTENT is made from what is in the game: if nothing has changed, the name stays. Then it is not uploaded again, games.json says
in which older release it is, and friends don't download it again. So old releases have to stay on GitHub.
It needs nothing but Python to build.
"""
import ast
import configparser
import hashlib
import io
import json
import os
import pathlib
import re
import struct
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
ENGINE = ROOT / "games" / "claudiowars" / "godot" / "Godot_v4.8-stable_win64.exe"      # only needed for the .exe of ClaudioWars alone; not in GitHub
TITLE, NAME, LIST = "Claudio Party", "ClaudioParty", "games.json"
GAMES = {                                                      # what each game needs to be played
    "claudiosurf": ("beatit",),
    "claudiohero": ("claudio", "Claudio Hero.pyw"),
    "claudiowars": ("juego", "LEEME.txt"),                     # the engine comes from the people who make it, see launcher/games.py
    "claudiorillo": ("claudiorillo", "LEEME.md"),
    "cluno": ("cluno", "play.py", "README.md"),
}
WITH = {"SDL3.dll": "sdl3", "opus.dll": "voice", "data": "listen"}          # what belongs to a file in common/. Anything else goes everywhere
LEFT_OUT = {"__pycache__", ".godot", "tests", "tools", "export_presets.cfg"}
LEFTOVERS = {"beatit/SDL3.dll", "beatit/data/basic_pitch.onnx", "claudio/data/basic_pitch.onnx", "cluno/auto.py"}          # see "Remove leftovers.bat"
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)            # no black windows


class Problem(Exception):
    """Something that the person in front of the screen has to know."""


def version():
    """The number of the next release: the top heading of CHANGELOG.md."""
    found = re.search(r"^## ([\d.]+)", (ROOT / "CHANGELOG.md").read_text("utf-8"), re.M)
    if not found:
        raise Problem("CHANGELOG.md has no heading with a version, like ## 0.4")
    return found.group(1)


def github(address):
    """The address of a repository as https://github.com/owner/name.git, or None if it is not one."""
    found = re.match(r"^(?:https?://(?:www\.)?github\.com/|git@github\.com:|github\.com/)([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", address.strip())
    return "https://github.com/{}/{}.git".format(*found.groups()) if found else None


def repository():
    """https://github.com/owner/name, or nothing as long as the folder has no address."""
    config = configparser.ConfigParser(strict=False, interpolation=None)
    try:
        config.read(str(ROOT / ".git" / "config"), "utf-8")
        address = github(config.get('remote "origin"', "url"))
    except (configparser.Error, OSError, UnicodeDecodeError):
        return ""
    return address[:-len(".git")] if address else ""


def text(data):
    """For Notepad."""
    return data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")


def parts_of_common(files):
    """What these files need from common/: {name: content}. It follows their imports, so a change in the voices does not
    concern a game without voices."""
    wanted, todo = {"__init__"}, [(False, data) for name, data in files.items() if name.endswith((".py", ".pyw"))]
    known = {f.stem for f in (ROOT / "common").glob("*.py")}
    while todo:
        inside, data = todo.pop()
        for n in ast.walk(ast.parse(data)):
            names = []
            if isinstance(n, ast.Import):
                names = [a.name.split(".")[1] for a in n.names if a.name.startswith("common.")]
            elif isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "common" and not n.level or inside and isinstance(n, ast.ImportFrom) and n.level == 1:
                way = (n.module or "").split(".")[0 if n.level else 1:]
                names = way[:1] if way and way[0] else [a.name for a in n.names]
            for name in known.intersection(names) - wanted:
                wanted.add(name)
                todo.append((True, (ROOT / "common" / (name + ".py")).read_bytes()))
    found = {}
    for file in sorted((ROOT / "common").rglob("*")):
        name = file.relative_to(ROOT / "common").as_posix()
        if file.is_file() and not {"__pycache__", "runtime"} & set(file.parts) and (file.stem in wanted if file.suffix == ".py" else WITH.get(name.split("/")[0], "__init__") in wanted):
            found["common/" + name] = file.read_bytes()
    return found


def digest(files, more=b""):
    content = hashlib.sha256(more)
    for name, data in sorted(files.items()):
        content.update("{}\0{}\0".format(name, len(data)).encode("utf-8") + data)
    return content.hexdigest()[:10]


def python():
    """Stands for the packed Python: a game for another one needs another launcher."""
    content = hashlib.sha256()
    for file in sorted((ROOT / "common" / "runtime").glob("python-windows-*.zip")):
        content.update(file.read_bytes())
    return content.hexdigest()[:10]


def contents(game):
    """What a game needs: {name: content}. "common": the code that the games share."""
    if game == "common":
        return {f.relative_to(ROOT).as_posix(): f.read_bytes() for f in sorted((ROOT / "common").rglob("*")) if f.is_file() and not {"__pycache__", "runtime"} & set(f.parts)}
    folder, files = ROOT / "games" / game, {}
    for part in GAMES[game]:
        for file in [folder / part] if (folder / part).is_file() else sorted((folder / part).rglob("*")):
            name = file.relative_to(folder).as_posix()
            if file.is_file() and not LEFT_OUT & set(name.split("/")) and name not in LEFTOVERS and file.suffix != ".pyc":
                files[name] = file.read_bytes()
        if not (folder / part).exists():
            raise Problem("This is missing: {}".format(folder / part))
    if game == "claudiosurf":
        files["README.txt"] = text((folder / "package" / "README.txt").read_bytes())
    return files


def pack(game):
    """One game as (name of the file, content of the .zip). The same game always gives the same name."""
    files, content, out = contents(game), hashlib.sha256(), io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as box:
        for name, data in sorted(files.items()):
            content.update("{}\0{}\0".format(name, len(data)).encode("utf-8") + data)
            box.writestr(zipfile.ZipInfo(name), data, zipfile.ZIP_DEFLATED, 9)        # with the date of 1980, so it is the same every time
    return "{}-{}.zip".format(game, content.hexdigest()[:10]), out.getvalue()


def licences():
    found = [("ClaudioSurf.txt" if f.name == "ABOUT.txt" else f.name, f) for f in sorted((ROOT / "games" / "claudiosurf" / "package" / "licences").glob("*.txt"))]
    return {"licences/" + name: text(file.read_bytes()) for name, file in found + [(f.name, f) for f in sorted((ROOT / "package" / "licences").glob("*.txt"))]}


# ------------------------------------------------------------ what is on GitHub
API = "https://api.github.com"


def ask(url, key=None):
    """The answer of a web address, or None if there is no such thing."""
    head = {"User-Agent": "Claudio Party release tool", "Cache-Control": "no-cache"}
    if key and url.startswith(API + "/"):
        head["Authorization"] = "Bearer " + key
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=head), timeout=60) as answer:
            return answer.read()
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise Problem("GitHub answered with error {}. Try again in a while.".format(error.code))
    except OSError as error:
        raise Problem("There is no connection to GitHub: {}".format(getattr(error, "reason", error)))


def published(base, key=None):
    """What friends can download already: ({name of a file: where it is}, the list of the newest release)."""
    found, newest = {}, {}
    if base:
        releases = json.loads((ask("{}/repos/{}/releases?per_page=100".format(API, base.split("github.com/")[-1]), key) or b"[]").decode("utf-8"))
        for release in (r for r in releases if not r["draft"] and not r["prerelease"]):
            for a in release["assets"]:
                if (a.get("digest") or "").startswith("sha256:") and a["state"] == "uploaded":
                    found.setdefault(a["name"], {"file": a["name"], "size": a["size"], "sha256": a["digest"][7:], "release": release["tag_name"]})
                if a["name"] == LIST and not newest:
                    newest = json.loads((ask("{}/releases/download/{}/{}".format(base, release["tag_name"], LIST)) or b"{}").decode("utf-8"))
    return found, newest


# ------------------------------------------------------------ the launcher and the packs
def save(file, data):
    half = file.with_suffix(".part")
    half.write_bytes(data)
    os.replace(str(half), str(file))


def remove(files, say):
    """Older builds, which nobody needs any more."""
    for file in files:
        try:
            file.unlink()
            say("Deleted {}, an older version.".format(file.name))
        except OSError:
            say("{} is an older version, but it is open and can't be deleted now.".format(file.name))


def launcher_files():
    """What makes a launcher another one: {name: content}. Not the games, which it downloads."""
    files = {"launcher/" + f.name: f.read_bytes() for f in sorted((ROOT / "launcher").iterdir()) if f.is_file() and f.name != "single.py"}
    files.update(parts_of_common(files))
    files.update(licences())
    files["README.txt"], files["ClaudioParty.ico"] = text((ROOT / "package" / "README.txt").read_bytes()), (ROOT / "package" / "ClaudioParty.ico").read_bytes()
    files.update({"games/{}/party.jpg".format(g): (ROOT / "games" / g / "party.jpg").read_bytes() for g in GAMES})
    return files


def write_exe(file, starter, files, name):
    """An .exe: the program in front, a zip with Python and these files, and the ID at the end."""
    inside = io.BytesIO()
    runtime = sorted((ROOT / "common" / "runtime").glob("python-windows-*.zip"))
    if len(runtime) != 3:
        raise Problem("Files are missing in the folder {}".format(ROOT / "common" / "runtime"))
    with zipfile.ZipFile(inside, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as box:
        for source in runtime:
            with zipfile.ZipFile(str(source)) as packed:
                for n in packed.namelist():
                    if not n.endswith("/"):
                        box.writestr("python/" + n, packed.read(n))
        for n, data in sorted(files.items()):
            box.writestr(n, data)
    inside = inside.getvalue()
    file.parent.mkdir(parents=True, exist_ok=True)
    save(file, starter + inside + struct.pack("<Q8s32s", len(inside), b"CLPARTY1", name.encode("ascii")))


def build(say=print, key=None, strict=False, base=None):
    """Builds what has changed since the newest release, and the list that tells launchers where everything is. Returns
    (the files that belong into the next release, those that are new here). strict: GitHub has to answer."""
    base, number = repository() if base is None else base, version()
    try:
        there, newest = published(base, key)
    except (Problem, ValueError) as problem:
        if strict:
            raise
        say("{}\nSo this build does not know what has been published already. Publish release looks again.".format(problem))
        there, newest = {}, {}
    DIST.mkdir(exist_ok=True)
    listed, upload, new = {"format": 1, "release": number, "python": python(), "games": {}}, [], []
    for game in ("common",) + tuple(GAMES):
        name, data = pack(game)
        file, entry = DIST / name, there.get(name)
        if not file.exists():
            save(file, data)
            new.append(file)
        if entry:
            say("{} has not changed: it stays in {}.".format(name, entry["release"]))
        else:
            data = file.read_bytes()
            entry = {"file": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "release": "v" + number}
            upload.append(file)
            say("{} is new.".format(name))
        if game == "common":
            listed["common"] = entry
        else:
            listed["games"][game] = dict(entry, game=json.loads((ROOT / "games" / game / "game.json").read_text("utf-8")))
    files, starter = launcher_files(), (ROOT / "package" / "ClaudioParty.exe").read_bytes()
    same, last = digest(files, starter + python().encode() + base.encode()), newest.get("launcher", {})
    if last.get("id") == same:                                  # byte for byte the one that the friends have
        exe, launcher = DIST / last["file"], dict(last)
        if not exe.exists() or hashlib.sha256(exe.read_bytes()).hexdigest() != last["sha256"]:
            say("Getting {} from GitHub.".format(exe.name))
            data = ask("{}/releases/download/{}/{}".format(base, last["release"], last["file"])) or b""
            if hashlib.sha256(data).hexdigest() != last["sha256"]:
                raise Problem("{} did not arrive complete from GitHub. Try again.".format(exe.name))
            save(exe, data)
            new.append(exe)
        say("{} has not changed.".format(exe.name))
        if last["release"] == "v" + number:
            exe = None
    else:
        exe = DIST / "{}-{}.exe".format(NAME, number)
        name = "party-{}-{}".format(number, same)
        if mark(exe) == name:
            say("{} matches the code.".format(exe.name))
        else:
            say("Building {}.".format(exe.name))
            for g in GAMES:
                files["games/{}/game.json".format(g)] = (ROOT / "games" / g / "game.json").read_bytes()
            files["launcher/packs.json"] = json.dumps(dict(listed, base=base, version=number), indent=1).encode("utf-8")
            write_exe(exe, starter, files, name)
            new.append(exe)
        data = exe.read_bytes()
        launcher = {"id": same, "version": number, "file": exe.name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "release": "v" + number}
    listed["launcher"] = launcher
    save(DIST / LIST, json.dumps(listed, indent=1).encode("utf-8"))
    keep = {launcher["file"], listed["common"]["file"]} | {p["file"] for p in listed["games"].values()}
    remove([f for f in sorted(DIST.iterdir()) if f.name not in keep and (re.match(r"({})-[0-9a-f]{{10}}\.zip$".format("|".join(("common",) + tuple(GAMES))), f.name)
                                                                          or re.match(NAME + r"-[\d.]+\.exe$", f.name) and mark(f))], say)
    if not base:
        say("\nThis folder has no GitHub address yet, so the launcher can't download the games. It works with the files next to it in dist.")
    return ([exe] if exe else []) + upload + [DIST / LIST], new             # the list last: it counts as soon as it is there


# ------------------------------------------------------------ each game alone
def game_version(game):
    """The version that stands in the game itself."""
    for file in sorted((ROOT / "games" / game).glob("*/__init__.py")) + sorted((ROOT / "games" / game).glob("*/project.godot")):
        found = re.search(r'^(?:VERSION|__version__|config/version) *= *"([\w.]+)"', file.read_text("utf-8"), re.M)
        if found:
            return found.group(1)
    raise Problem("{} does not say its version. Write VERSION = \"0.1\" into its __init__.py.".format(game))


def alone(game):
    """The .exe of one game as (its file, the ID that it has when it matches the code, {name: content}, the program in front)."""
    about = json.loads((ROOT / "games" / game / "game.json").read_text("utf-8"))
    files = {"games/{}/{}".format(game, name): data for name, data in contents(game).items()}
    for part in ("game.json", "party.jpg"):
        files["games/{}/{}".format(game, part)] = (ROOT / "games" / game / part).read_bytes()
    files["launcher/__init__.py"] = b""
    for name in ("__main__.py", "games.py", "single.py"):
        files["launcher/" + name] = (ROOT / "launcher" / name).read_bytes()
    files["launcher/single.txt"] = b"This is one game alone. See common/start.py.\r\n"
    files.update(parts_of_common(files))
    files.update(licences())
    if "godot" in about["start"]:
        if not ENGINE.exists():
            raise Problem("The engine is missing: {}. Start {} once from the launcher of this folder, then copy it from %LOCALAPPDATA%\\ClaudioParty\\godot-4.8.".format(ENGINE, about["name"]))
        files["games/{}/godot/{}".format(game, ENGINE.name)] = ENGINE.read_bytes()
    starter = ROOT / "package" / "games" / (game + ".exe")
    starter = (starter if starter.exists() else ROOT / "package" / "ClaudioParty.exe").read_bytes()
    number = game_version(game)
    return DIST / "games" / "{}-{}.exe".format(about["name"].replace(" ", ""), number), "{}-{}-{}".format(game[:12], number, digest(files, starter + python().encode())), files, starter


def mark(file):
    """The ID at the end of an .exe, or nothing."""
    try:
        with open(str(file), "rb") as data:
            data.seek(-48, 2)
            tail = data.read()
        return tail[16:].rstrip(b"\0").decode("ascii") if tail[8:16] == b"CLPARTY1" else ""
    except (OSError, UnicodeDecodeError):
        return ""


def build_all(say=print):
    """The launcher, the packs and every game alone, but only what does not match the code. Returns the files that are new."""
    made, problems = build(say)[1], []
    say("")
    for game in GAMES:
        try:
            file, name, files, starter = alone(game)
            old = [f for f in (DIST / "games").glob(re.sub(r"-[^-]+$", "-*.exe", file.name)) if f != file and mark(f).startswith(game[:12] + "-")]
            if mark(file) == name:
                say("{} matches the code.".format(file.name))
                remove(old, say)
                continue
            say("{} {}".format(file.name, "was made from other code with the same version number. Building it again." if file.exists() else "is not there yet. Building it."))
            write_exe(file, starter, files, name)
            made.append(file)
            say("  {:.0f} MB".format(file.stat().st_size / 1e6))
            remove(old, say)
        except (Problem, OSError, ValueError) as problem:      # the others can still be built
            problems.append("{}: {}".format(game, problem))
    if problems:
        raise Problem("Everything else is built, but not these:\n\n" + "\n".join(problems))
    say("\nEverything matches the code now.")
    return made


if __name__ == "__main__":
    try:
        build_all()
    except (Problem, OSError) as problem:
        print("\nThis did not work: {}".format(problem))
        sys.exit(1)
