r"""Builds Claudio Party for friends, into the folder dist:

    ClaudioParty-VERSION.exe    the launcher. A double-click opens it, on any Windows PC, without installing anything
    GAME-CONTENT.zip            one for each game. The launcher downloads it when somebody plays that game
    games\GAME-VERSION.exe      each game alone, without the launcher, for somebody who only wants that one. They are not published

    python tools/portable.py    builds what does not match the code any more, and leaves the rest as it is

The .exe is package\ClaudioParty.exe, the program in tools\launcher, with a zip of the launcher, common/ and Python behind it.
"Publish release" in the release tool puts all these files into a release on GitHub, and the .exe looks for the games in exactly
that release. A game that lies next to the .exe is taken from there, so the folder dist also works without the internet.

CONTENT is made from what is in the game: if nothing has changed, the name stays, and friends don't download it again.
It needs nothing but Python to build.
"""
import configparser
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
ENGINE = ROOT / "games" / "claudiowars" / "godot" / "Godot_v4.8-stable_win64.exe"      # only needed for the .exe of ClaudioWars alone; not in GitHub
TITLE, NAME = "Claudio Party", "ClaudioParty"
GAMES = {                                                      # what each game needs to be played
    "claudiosurf": ("beatit",),
    "claudiohero": ("claudio", "Claudio Hero.pyw"),
    "claudiowars": ("juego", "LEEME.txt"),                     # the engine comes from the people who make it, see launcher/games.py
    "claudiorillo": ("claudiorillo", "LEEME.md"),
    "cluno": ("cluno", "play.py", "README.md"),
}
LEFT_OUT = {"__pycache__", ".godot", "tests", "tools", "export_presets.cfg"}
LEFTOVERS = {"beatit/SDL3.dll", "beatit/data/basic_pitch.onnx", "claudio/data/basic_pitch.onnx", "cluno/auto.py"}          # see "Remove leftovers.bat"
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)            # no black windows


class Problem(Exception):
    """Something that the person in front of the screen has to know."""


def version():
    return re.search(r'VERSION = "([^"]+)"', (ROOT / "launcher" / "__init__.py").read_text("utf-8")).group(1)


def github(address):
    """The address of a repository as https://github.com/owner/name.git, or None if it is not one."""
    found = re.match(r"^(?:https?://(?:www\.)?github\.com/|git@github\.com:|github\.com/)([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", address.strip())
    return "https://github.com/{}/{}.git".format(*found.groups()) if found else None


def downloads():
    """Where the files of this version will be. None as long as the repository has no address."""
    config = configparser.ConfigParser(strict=False, interpolation=None)
    try:
        config.read(str(ROOT / ".git" / "config"), "utf-8")
        address = github(config.get('remote "origin"', "url"))
    except (configparser.Error, OSError, UnicodeDecodeError):
        return None
    return address and "{}/releases/download/v{}/".format(address[:-len(".git")], version())


def text(data):
    """For Notepad."""
    return data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")


def contents(game):
    """What a game needs: {name: content}."""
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


def sources():
    """What goes into the .exe: [(file or folder here, its name there)]."""
    found = [(ROOT / name, name) for name in ("common", "launcher")] + [(ROOT / "package" / "README.txt", "README.txt"), (ROOT / "package" / "ClaudioParty.ico", "ClaudioParty.ico")]
    found += [(ROOT / "games" / game / part, "games/{}/{}".format(game, part)) for game in GAMES for part in ("game.json", "party.jpg")]
    for file in sorted((ROOT / "games" / "claudiosurf" / "package" / "licences").glob("*.txt")):
        found.append((file, "licences/" + ("ClaudioSurf.txt" if file.name == "ABOUT.txt" else file.name)))
    return found + [(file, "licences/" + file.name) for file in sorted((ROOT / "package" / "licences").glob("*.txt"))]


def single():
    return DIST / "{}-{}.exe".format(NAME, version())


def current():
    """The files of the last build, if nothing has changed since, not even the address on GitHub. Else none."""
    try:
        with zipfile.ZipFile(str(single())) as exe:
            packs = json.loads(exe.read("launcher/packs.json").decode("utf-8"))
        made = [single()] + [DIST / p["file"] for p in packs["games"].values()]
        newest = max(f.stat().st_mtime for source, _ in sources() + [(ROOT / "package" / "ClaudioParty.exe", "")]
                     for f in ([source] if source.is_file() else source.rglob("*")) if f.is_file() and "__pycache__" not in f.parts)
        same = packs["address"] == (downloads() or "") and set(packs["games"]) == set(GAMES) and all(pack(g)[0] == p["file"] for g, p in packs["games"].items())
        return made if same and all(f.is_file() for f in made) and single().stat().st_mtime >= newest else []
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        return []


def gather(folder, packs):
    """Puts what belongs into the .exe into this folder."""
    for source, _ in sources():
        if not source.exists():
            raise Problem("This is missing: {}".format(source))
    python = sorted((ROOT / "common" / "runtime").glob("python-windows-*.zip"))
    if len(python) != 3:
        raise Problem("Files are missing in the folder {}".format(ROOT / "common" / "runtime"))
    for file in python:
        with zipfile.ZipFile(str(file)) as box:
            box.extractall(str(folder / "python"))
    for source, name in sources():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(str(source), str(target), ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "runtime"), copy_function=shutil.copyfile)
        else:
            target.write_bytes(text(source.read_bytes()) if source.suffix == ".txt" else source.read_bytes())
    (folder / "launcher" / "packs.json").write_text(json.dumps(packs, indent=1), "utf-8")


def build(say=print, address=None):
    """Returns the files it made. address: where the games will be, if not in the release of this version on GitHub."""
    number, address = version(), address or downloads() or ""
    DIST.mkdir(exist_ok=True)
    packs, made = {"address": address, "games": {}}, []
    for game in GAMES:
        say("Packing {}".format(game))
        name, data = pack(game)
        file = DIST / name
        if not file.exists() or file.read_bytes() != data:
            half = file.with_suffix(".part")
            half.write_bytes(data)
            os.replace(str(half), str(file))
        packs["games"][game] = {"file": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        made.append(file)
    for game in GAMES:                                         # of earlier builds
        for old in DIST.glob(game + "-" + "[0-9a-f]" * 10 + ".zip"):
            if old not in made:
                old.unlink()
    with tempfile.TemporaryDirectory(prefix=NAME + " ") as work:                 # not in dist, or OneDrive would upload thousands of files
        folder, archive = pathlib.Path(work) / NAME, pathlib.Path(work) / "all.zip"
        folder.mkdir()
        say("Packing {}. This takes a minute.".format(single().name))
        gather(folder, packs)
        with zipfile.ZipFile(str(archive), "w", zipfile.ZIP_DEFLATED, compresslevel=9) as box:
            for file in sorted(folder.rglob("*")):
                if file.is_file():
                    box.write(str(file), file.relative_to(folder).as_posix())
        inside, half = archive.read_bytes(), single().with_suffix(".part")
        name = "party-{}-{}".format(number, hashlib.sha256(inside).hexdigest()[:10]).encode("ascii")        # another content gets another folder
        half.write_bytes((ROOT / "package" / "ClaudioParty.exe").read_bytes() + inside + struct.pack("<Q8s32s", len(inside), b"CLPARTY1", name))
        os.replace(str(half), str(single()))
    made.insert(0, single())
    for file in made:
        say("{}  {:.1f} MB".format(file, file.stat().st_size / 1e6))
    if not address:
        say("\nThis folder has no GitHub address yet, so this .exe can't download the games. It works with the .zip files next to it. "
            "Set the address and publish: then it is built again.")
    return made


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
    for name in ("__init__.py", "__main__.py", "games.py", "single.py"):
        files["launcher/" + name] = (ROOT / "launcher" / name).read_bytes()
    files["launcher/single.txt"] = b"This is one game alone. See common/start.py.\r\n"
    for file in sorted((ROOT / "common").rglob("*")):
        if file.is_file() and not {"__pycache__", "runtime"} & set(file.parts):
            files[file.relative_to(ROOT).as_posix()] = file.read_bytes()
    for source, name in sources():
        if name.startswith("licences/"):
            files[name] = text(source.read_bytes())
    if "godot" in about["start"]:
        if not ENGINE.exists():
            raise Problem("The engine is missing: {}. Start {} once from the launcher of this folder, then copy it from %LOCALAPPDATA%\\ClaudioParty\\godot-4.8.".format(ENGINE, about["name"]))
        files["games/{}/godot/{}".format(game, ENGINE.name)] = ENGINE.read_bytes()
    starter = ROOT / "package" / "games" / (game + ".exe")
    starter = (starter if starter.exists() else ROOT / "package" / "ClaudioParty.exe").read_bytes()
    content = hashlib.sha256(starter)
    for name, data in sorted(files.items()):
        content.update("{}\0{}\0".format(name, len(data)).encode("utf-8") + data)
    for file in sorted((ROOT / "common" / "runtime").glob("python-windows-*.zip")):
        content.update(file.read_bytes())
    number = game_version(game)
    return DIST / "games" / "{}-{}.exe".format(about["name"].replace(" ", ""), number), "{}-{}-{}".format(game[:12], number, content.hexdigest()[:10]), files, starter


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
    made, problems = [], []
    if current():
        say("{} matches the code.".format(single().name))
    else:
        made += build(say)
    for game in GAMES:
        try:
            file, name, files, starter = alone(game)
            if mark(file) == name:
                say("{} matches the code.".format(file.name))
                continue
            say("{} {}".format(file.name, "was made from other code with the same version number. Building it again." if file.exists() else "is not there yet. Building it."))
            file.parent.mkdir(parents=True, exist_ok=True)
            inside, half = io.BytesIO(), file.with_suffix(".part")
            with zipfile.ZipFile(inside, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as box:
                for source in sorted((ROOT / "common" / "runtime").glob("python-windows-*.zip")):
                    with zipfile.ZipFile(str(source)) as python:
                        for n in python.namelist():
                            if not n.endswith("/"):
                                box.writestr("python/" + n, python.read(n))
                for n, data in sorted(files.items()):
                    box.writestr(n, data)
            inside = inside.getvalue()
            half.write_bytes(starter + inside + struct.pack("<Q8s32s", len(inside), b"CLPARTY1", name.encode("ascii")))
            os.replace(str(half), str(file))
            made.append(file)
            say("  {:.0f} MB".format(file.stat().st_size / 1e6))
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
