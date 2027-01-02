"""What the buttons of "Release tool.pyw" do with Git and GitHub. No window here, only the standard library."""
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import time
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import portable
from portable import HIDDEN, ROOT, TITLE, Problem, github

GIT = "https://git-scm.com/download/win"
SOUNDS = (".mp3", ".wav", ".flac", ".ogg", ".m4a")
OWN = "games/claudiosurf/beatit/data/"           # the sounds in here belong to the game
LARGEST = 95e6                                   # GitHub refuses files over 100 MB


def find(program, *places):
    found = shutil.which(program)
    if found:
        return found
    for variable, rest in places:
        base = os.environ.get(variable)
        if base and (pathlib.Path(base) / rest).exists():
            return str(pathlib.Path(base) / rest)
    return None


def notes(version):
    """What CHANGELOG.md says about this version."""
    try:
        text = (ROOT / "CHANGELOG.md").read_text("utf-8")
    except OSError:
        return ""
    found = re.search(r"^## {}\b.*?\n(.*?)(?=^## |\Z)".format(re.escape(version)), text, re.S | re.M)
    return found.group(1).strip() if found else ""


class Reader:
    """A file that says how much of it has been sent."""

    def __init__(self, file, size, say):
        self.file, self.size, self.say, self.sent, self.told = file, size, say, 0, 0

    def read(self, count=-1):
        data = self.file.read(count)
        self.sent += len(data)
        share = 100 * self.sent // max(1, self.size)
        if share >= self.told + 25:
            self.told = share - share % 25
            self.say("  {}%".format(self.told))
        return data


class Releases:
    """The releases of one repository, through GitHub's own interface."""
    API, UPLOADS = "https://api.github.com", "https://uploads.github.com"

    def __init__(self, address, key, say):
        """address: https://github.com/owner/name.git. key: the sign-in. It is never shown."""
        self.place, self.key, self.say = "/repos/" + "/".join(address[:-len(".git")].split("/")[-2:]), key, say

    def ask(self, method, url, data=None, size=None, missing=False):
        """data: what to send, a dictionary or a file. missing: None is a fine answer if there is no such thing."""
        head = {"Authorization": "Bearer " + self.key, "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "Claudio Party release tool"}
        if size is not None:
            head.update({"Content-Type": "application/octet-stream", "Content-Length": str(size)})
        elif data is not None:
            data = json.dumps(data).encode("utf-8")
            head["Content-Type"] = "application/json"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data, head, method=method), timeout=120) as answer:
                text = answer.read()
            return json.loads(text.decode("utf-8")) if text else {}
        except urllib.error.HTTPError as error:
            if error.code == 404 and missing:
                return None
            if error.code in (401, 403, 404):
                raise Problem("GitHub does not let this sign-in change releases (error {}).".format(error.code))
            raise Problem("GitHub answered with error {}: {}".format(error.code, error.read().decode("utf-8", "replace")[:300]))
        except OSError as error:
            raise Problem("The connection to GitHub broke off: {}".format(getattr(error, "reason", error)))

    def upload(self, release, path):
        """Puts a file into a release. One with the same name is replaced, but only when the new one is there."""
        old = next((a for a in release.get("assets", []) if a["name"] == path.name), None)
        size, name = path.stat().st_size, path.name if old is None else "new-" + path.name
        for a in release.get("assets", []):
            if old and a["name"] == name:                    # left over from an upload that broke off
                self.ask("DELETE", "{}{}/releases/assets/{}".format(self.API, self.place, a["id"]))
        self.say("\nUploading {} ({:.0f} MB)".format(path.name, size / 1e6))
        with path.open("rb") as file:
            new = self.ask("POST", "{}{}/releases/{}/assets?{}".format(self.UPLOADS, self.place, release["id"], urllib.parse.urlencode({"name": name})), Reader(file, size, self.say), size)
        if new.get("size") != size:
            raise Problem("GitHub did not get the whole file. Try again.")
        if old:
            self.ask("DELETE", "{}{}/releases/assets/{}".format(self.API, self.place, old["id"]))
            self.ask("PATCH", "{}{}/releases/assets/{}".format(self.API, self.place, new["id"]), {"name": path.name})

    def publish(self, tag, title, text, files):
        """Makes the release, or adds to the one that is there. Nobody sees a new one before its files are in it. Returns its page."""
        there = self.ask("GET", "{}{}/releases/tags/{}".format(self.API, self.place, tag), missing=True)
        if not there:                                        # nobody sees it yet: an upload that was interrupted
            there = next((r for r in self.ask("GET", "{}{}/releases?per_page=100".format(self.API, self.place)) if r["draft"] and r["tag_name"] == tag), None)
        release = there or self.ask("POST", "{}{}/releases".format(self.API, self.place), {"tag_name": tag, "name": title, "body": text, "draft": True})
        try:
            for file in files:
                self.upload(release, pathlib.Path(file))
            done = self.ask("PATCH", "{}{}/releases/{}".format(self.API, self.place, release["id"]), {"name": title, "body": text, "draft": False})
        except Problem:
            if not there:
                try:
                    self.ask("DELETE", "{}{}/releases/{}".format(self.API, self.place, release["id"]))
                except Problem:
                    pass
            raise
        return done["html_url"]

    def all(self):
        """Every release, the newest first, as (what GitHub says, its size in bytes). Drafts too: uploads that broke off."""
        found = self.ask("GET", "{}{}/releases?per_page=100".format(self.API, self.place))
        return [(r, sum(a["size"] for a in r["assets"])) for r in found]

    def newest(self, found):
        """(the release that friends see first, its list of what is where). The list is empty for versions before 0.4."""
        release = next((r for r, _ in found if not r["draft"] and not r["prerelease"]), None)
        if not release or not any(a["name"] == portable.LIST for a in release["assets"]):
            return release, {}
        data = portable.ask("{}/releases/download/{}/{}".format(portable.repository(), release["tag_name"], portable.LIST))
        if not data:
            raise Problem("The list of games in {} can't be read, so it is not clear what is still needed. Nothing was deleted.".format(release["tag_name"]))
        return release, json.loads(data.decode("utf-8"))

    @staticmethod
    def packs(there):
        """The entries of a list, all in one: the launcher, the shared code and the games."""
        return [there[k] for k in ("launcher", "common") if k in there] + list(there.get("games", {}).values())

    def remove(self, ids):
        """Deletes releases for good. What the newest one still needs from them moves there before. Their tags stay. Returns the bytes that are free."""
        found = self.all()
        newest, there = self.newest(found)
        gone = [(r, size) for r, size in found if r["id"] in ids]
        if newest and newest["id"] in ids:
            raise Problem("{} is the newest release. Friends download from it, so it stays.".format(newest["tag_name"]))
        tags, kept = {r["tag_name"] for r, _ in gone if not r["draft"]}, {}
        for r, _ in found:
            if r["id"] not in ids and not r["draft"]:
                for a in r["assets"]:
                    kept.setdefault((a["name"], a.get("digest")), r["tag_name"])
        moved = [p for p in self.packs(there) if p["release"] in tags]
        for pack in moved:
            place = kept.get((pack["file"], "sha256:" + pack["sha256"]))
            if not place:
                file = portable.DIST / pack["file"]
                if not file.exists() or hashlib.sha256(file.read_bytes()).hexdigest() != pack["sha256"]:
                    self.say("\nGetting {} from {}.".format(pack["file"], pack["release"]))
                    data = portable.ask("{}/releases/download/{}/{}".format(portable.repository(), pack["release"], pack["file"])) or b""
                    if hashlib.sha256(data).hexdigest() != pack["sha256"]:
                        raise Problem("{} did not arrive complete from GitHub. Nothing was deleted. Try again.".format(pack["file"]))
                    portable.DIST.mkdir(exist_ok=True)
                    portable.save(file, data)
                self.upload(newest, file)
                place = newest["tag_name"]
            pack["release"] = place
        if moved:
            portable.DIST.mkdir(exist_ok=True)
            portable.save(portable.DIST / portable.LIST, json.dumps(there, indent=1).encode("utf-8"))
            self.upload(newest, portable.DIST / portable.LIST)
            now = {a["name"]: a.get("digest") for a in next(r for r, _ in self.all() if r["id"] == newest["id"])["assets"]}
            right = "sha256:" + hashlib.sha256((portable.DIST / portable.LIST).read_bytes()).hexdigest()
            if now.get(portable.LIST) != right or any(now.get(p["file"]) != "sha256:" + p["sha256"] for p in moved if p["release"] == newest["tag_name"]):
                raise Problem("The games did not arrive in {} as they should. Nothing was deleted. Try again.".format(newest["tag_name"]))
        for r, size in gone:
            self.ask("DELETE", "{}{}/releases/{}".format(self.API, self.place, r["id"]))
            self.say("\nDeleted {} ({:.0f} MB).".format(r["tag_name"] if not r["draft"] else "the unfinished " + r["tag_name"], size / 1e6))
        return sum(size for _, size in gone)

    def private(self):
        """Whether only some people can see the repository. Then nobody else can download a game."""
        return bool(self.ask("GET", self.API + self.place).get("private"))


class Clash(Problem):
    """The same files were changed here and on GitHub. files: their names."""

    def __init__(self, files):
        self.files = files
        super().__init__("The same lines were changed here and on GitHub, so nothing was merged and your files are as before."
                         "{}".format("\n\nThese files clash:\n" + "\n".join(files) if files else ""))


class Repository:
    def __init__(self, say, folder=ROOT):
        """say: shows a line of text."""
        self.say, self.folder = say, pathlib.Path(folder)
        self.git = find("git", ("ProgramFiles", "Git/cmd/git.exe"), ("LOCALAPPDATA", "Programs/Git/cmd/git.exe"), ("ProgramFiles(x86)", "Git/cmd/git.exe"))
        self.gh = find("gh", ("ProgramFiles", "GitHub CLI/gh.exe"), ("LOCALAPPDATA", "Programs/GitHub CLI/gh.exe"))

    # ------------------------------------------------------------------ running programs
    def run(self, *arguments, program=None, quiet=False, check=True):
        """Runs Git, shows what it says, and returns it."""
        if not quiet:
            self.say("\n$ {} {}".format("gh" if program else "git", " ".join('"{}"'.format(a) if " " in a or not a else a for a in arguments)))
        done = subprocess.run([program or self.git] + list(arguments), cwd=str(self.folder), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, creationflags=HIDDEN, env=dict(os.environ, GIT_TERMINAL_PROMPT="0", LC_ALL="C"))      # never waits for a black window
        text = done.stdout.decode("utf-8", "replace").strip()
        if text and not quiet:
            self.say(text)
        if check and done.returncode:
            raise Problem(self.explain(text) or "Git stopped with an error. Its last lines are above.")
        return text if done.returncode == 0 else None

    @staticmethod
    def explain(text):
        for sign, meaning in (("fetch first", "GitHub has changes that are not in this folder. Click Merge GitHub main, then push again."),
                              ("non-fast-forward", "GitHub has changes that are not in this folder. Click Merge GitHub main, then push again."),
                              ("Repository not found", "GitHub does not know this repository, or this account may not use it. Check the address."),
                              ("Authentication failed", "GitHub did not accept the sign-in."), ("could not read Username", "Git could not ask for your GitHub sign-in. Install Git for Windows with its Credential Manager."),
                              ("Could not resolve host", "There is no connection to GitHub."),
                              ("index.lock", "Another program is using this repository. Close it, or wait a moment, and try again.")):
            if sign in text:
                return meaning
        return ""

    # ------------------------------------------------------------------ state
    def state(self):
        """What the window has to know."""
        about = {"git": bool(self.git), "repository": False, "address": "", "changes": [], "ahead": 0, "behind": 0, "commits": 0, "pushed": False}
        if not self.git:
            return about
        top = self.run("rev-parse", "--show-toplevel", quiet=True, check=False)
        about["repository"] = bool(top) and pathlib.Path(top).resolve() == self.folder.resolve()        # not one of a folder above this one
        if not about["repository"]:
            return about
        about["address"] = self.run("config", "--get", "remote.origin.url", quiet=True, check=False) or ""
        about["changes"] = self.changes()
        about["commits"] = int(self.run("rev-list", "--count", "HEAD", quiet=True, check=False) or 0)
        both = self.run("rev-list", "--left-right", "--count", "HEAD...origin/main", quiet=True, check=False)
        if both:
            about["ahead"], about["behind"] = map(int, both.split())
            about["pushed"] = True
        return about

    def changes(self):
        text = self.run("-c", "core.quotepath=off", "status", "--porcelain", "--untracked-files=all", quiet=True, check=False) or ""
        return [line for line in text.splitlines() if line.strip()]

    # ------------------------------------------------------------------ the buttons
    def who(self):
        """The name and the e-mail address that commits will carry."""
        return tuple(self.run("config", "user." + what, quiet=True, check=False) or "" for what in ("name", "email"))

    def create(self, name="", email=""):
        self.run("init")
        self.run("symbolic-ref", "HEAD", "refs/heads/main", quiet=True)
        for what, value in (("name", name), ("email", email)):
            if value:
                self.run("config", "user." + what, value)

    def set_address(self, address):
        clean = github(address)
        if not clean:
            raise Problem("That is not the address of a GitHub repository. It looks like https://github.com/name/ClaudioParty")
        self.run("remote", "set-url" if self.run("config", "--get", "remote.origin.url", quiet=True, check=False) else "add", "origin", clean)
        return clean

    def commit(self, message):
        """Saves all changes. Songs and files that are too large for GitHub stay out."""
        if (self.folder / "Remove leftovers.bat").exists():
            raise Problem("Nothing was saved yet. Double-click \"Remove leftovers.bat\" in the project folder first. It deletes old copies of files that have moved, "
                          "which would only make the repository larger, and then itself.")
        self.run("add", "--all")
        staged = (self.run("-c", "core.quotepath=off", "diff", "--cached", "--name-only", "--diff-filter=AM", quiet=True) or "").splitlines()
        songs = [f for f in staged if f.lower().endswith(SOUNDS) and not f.startswith(OWN)]
        large = [f for f in staged if (self.folder / f).is_file() and (self.folder / f).stat().st_size > LARGEST]
        if songs or large:
            self.run("reset", quiet=True, check=False)
            raise Problem("Nothing was saved, because these files do not belong on GitHub{}:\n{}\n\nAdd them to .gitignore or move them away.".format(
                " (songs have owners)" if songs else " (over 100 MB)", "\n".join((songs + large)[:10])))
        if self.run("diff", "--cached", "--quiet", quiet=True, check=False) is None:
            self.run("commit", "-m", message)
        else:
            self.say("Nothing has changed since the last commit.")

    def push(self):
        self.say("\nIf GitHub wants to know who you are, your browser opens.")
        self.run("push", "--set-upstream", "origin", "main")

    def merge(self, mine=()):
        """Brings in what is on GitHub. mine: files of which the version in this folder wins as a whole, if they clash."""
        if self.changes():
            raise Problem("There are changes that are not committed yet. Click Commit and push first. If GitHub refuses the push, the commit is still made, and then you can merge.")
        self.run("fetch", "origin")
        if self.run("rev-parse", "--verify", "origin/main", quiet=True, check=False) is None:
            self.say("There is no main branch on GitHub yet: nothing to merge.")
            return
        related = self.run("merge-base", "HEAD", "origin/main", quiet=True, check=False)
        try:
            self.run("merge", "--no-edit", *([] if related else ["--allow-unrelated-histories"]), "origin/main")
        except Problem:
            clash = (self.run("-c", "core.quotepath=off", "diff", "--name-only", "--diff-filter=U", quiet=True, check=False) or "").splitlines()
            if not clash or not set(clash) <= set(mine):
                self.run("merge", "--abort", check=False)
                raise Clash(clash)
            try:
                for name in clash:
                    if self.run("cat-file", "-e", "HEAD:" + name, quiet=True, check=False) is None:
                        self.run("rm", "--quiet", "--", name)                   # it was deleted here
                    else:
                        self.run("checkout", "HEAD", "--", name)
                self.run("commit", "--no-edit")
            except Problem:
                self.run("merge", "--abort", check=False)
                raise

    def ready_to_publish(self):
        """Raises a Problem that says what is missing."""
        now = self.state()
        if not now["address"]:
            raise Problem("Set the GitHub address first.")
        if now["changes"]:
            raise Problem("There are changes that are not on GitHub yet. Click Commit and push first.")
        self.run("fetch", "origin", "--tags")
        now = self.state()
        if not now["pushed"] or now["ahead"]:
            raise Problem("The last commits are not on GitHub yet. Click Commit and push first.")
        if now["behind"]:
            raise Problem("GitHub has newer changes. Click Merge GitHub main first.")
        tag = "v" + portable.version()
        there = self.run("rev-list", "-n", "1", tag, quiet=True, check=False)
        if there and there != self.run("rev-parse", "HEAD", quiet=True):
            raise Problem("Version {} was marked before, from older files. Add a heading with the next number on top of CHANGELOG.md, like ## 0.5, with what is new below it, and commit.".format(portable.version()))
        return tag

    def key(self, address):
        """The sign-in for GitHub that Git, or GitHub's own program, keeps on this PC. None if there is none. It is not shown."""
        def quiet(command, text=""):
            done = subprocess.run(command, cwd=str(self.folder), input=text.encode("utf-8"), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  creationflags=HIDDEN, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
            return done.stdout.decode("utf-8", "replace").strip() if done.returncode == 0 else ""

        kept = quiet([self.git, "credential", "fill"], "protocol=https\nhost=github.com\npath={}\n\n".format(address[len("https://github.com/"):]))
        found = re.search(r"^password=(.+)$", kept, re.M)
        return found.group(1).strip() if found else self.gh and quiet([self.gh, "auth", "token"]) or None

    def releases(self):
        address = github(self.run("config", "--get", "remote.origin.url", quiet=True))
        return Releases(address, self.key(address), self.say)

    def check(self, base, number=None):
        """Downloads the list like a friend, without a sign-in, and looks whether everything that it names is there."""
        for attempt in range(5):
            there = json.loads((portable.ask(base + "/releases/latest/download/" + portable.LIST) or b"{}").decode("utf-8"))
            if there.get("release") == (number or portable.version()):
                found = portable.published(base)[0]
                packs = [there["launcher"], there["common"]] + list(there["games"].values())
                missing = [p["file"] for p in packs if found.get(p["file"], {}).get("sha256") != p["sha256"]]
                if not missing:
                    self.say("\nChecked without your sign-in: friends can download the launcher and all games.")
                    return
            else:
                missing = [portable.LIST]
            time.sleep(self.WAIT)
        self.say("\nATTENTION: the release is there, but friends can't download this yet: {}. Look at the release on GitHub, or publish again.".format(", ".join(missing)))

    WAIT = 3

    def publish(self, text, files):
        """Marks this version and makes a release with these files. Returns (its page, None), or (a page to do it by hand, why).
        self.hidden tells afterwards whether the repository is private."""
        self.hidden = False
        tag, title = "v" + portable.version(), TITLE + " " + portable.version()
        if self.run("rev-parse", "--verify", "refs/tags/" + tag, quiet=True, check=False) is None:
            self.run("tag", "-a", tag, "-m", title)
        self.run("push", "origin", tag)
        address = github(self.run("config", "--get", "remote.origin.url", quiet=True) or "")
        if not address:
            raise Problem("Set the GitHub address first.")
        key = self.key(address)
        try:
            if not key:
                raise Problem("Git keeps no sign-in for GitHub on this PC.")
            releases = Releases(address, key, self.say)
            page = releases.publish(tag, title, text or title, files)
            self.hidden = releases.private()
            if not self.hidden:
                self.check(address[:-len(".git")])
            return page, None
        except Problem as problem:
            return "{}/releases/new?{}".format(address[:-len(".git")], urllib.parse.urlencode({"tag": tag, "title": title, "body": text[:3000]})), str(problem)
