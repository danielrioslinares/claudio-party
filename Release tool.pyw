"""Claudio Party: build the .exe and publish everything on GitHub, with one button per step."""
import os
import pathlib
import queue
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

ROOT = pathlib.Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
import portable
import release


class Ask(tk.Toplevel):
    """A small window with some fields. `answer` is a dictionary, or None if it was cancelled."""

    def __init__(self, parent, title, text, fields, button, wide=70):
        """fields: (key, label, first value, lines). With 0 lines it only shows the text."""
        super().__init__(parent)
        self.title(title)
        self.answer, self.fields = None, {}
        self.transient(parent)
        box = ttk.Frame(self, padding=14)
        box.pack(fill="both", expand=True)
        ttk.Label(box, text=text, justify="left", wraplength=560).pack(anchor="w", pady=(0, 8))
        for key, label, value, lines in fields:
            ttk.Label(box, text=label).pack(anchor="w", pady=(6, 2))
            if lines == 1:
                field = ttk.Entry(box, width=wide)
                field.insert(0, value)
                field.bind("<Return>", lambda e: self.accept())
                field.pack(fill="x")
            else:
                field = tk.Text(box, width=wide, height=lines or 10, font=("Consolas", 9), wrap="none" if not lines else "word")
                field.insert("1.0", value)
                if not lines:
                    field.configure(state="disabled", background="#f3f3f3")
                field.pack(fill="both", expand=True)
            if lines:
                self.fields[key] = field
        row = ttk.Frame(box)
        row.pack(fill="x", pady=(12, 0))
        ttk.Button(row, text="Cancel", command=self.destroy).pack(side="right")
        self.button = ttk.Button(row, text=button, command=self.accept)
        self.button.pack(side="right", padx=8)
        self.bind("<Escape>", lambda e: self.destroy())
        next(iter(self.fields.values()), self.button).focus_set()

    def accept(self):
        self.answer = {k: (f.get("1.0", "end") if isinstance(f, tk.Text) else f.get()).strip() for k, f in self.fields.items()}
        self.destroy()

    def wait(self):
        self.grab_set()
        self.wait_window()
        return self.answer


class Choose(Ask):
    """Releases with a tick each. `answer` is the list of the chosen ones, or None."""

    def __init__(self, parent, found, newest, there):
        self.ticks, needed = [], {}
        for p in release.Releases.packs(there):
            needed.setdefault(p["release"], []).append(p.get("game", {}).get("name") or ("the launcher" if p is there.get("launcher") else "the shared code"))
        super().__init__(parent, "Delete releases", "All releases together: {:.0f} MB. GitHub has no limit for that, only for a single file (2 GB).\n\n"
                         "Deleting is for good. What the newest release still needs from an older one moves to the newest one first. The code of each version stays "
                         "on GitHub.".format(sum(size for _, size in found) / 1e6), (), "Delete")
        rows = ttk.Frame(self.button.master.master)
        rows.pack(fill="x", before=self.button.master)
        for r, size in found:
            on, tag = tk.BooleanVar(self, False), r["tag_name"]
            about = "{}   {:.0f} MB   {}".format(tag, size / 1e6, (r.get("published_at") or r.get("created_at") or "")[:10])
            if newest and r["id"] == newest["id"]:
                about += "   the newest one, stays"
            elif r["draft"]:
                about += "   an upload that was not finished"
            else:
                about += "   {} will move".format(", ".join(needed[tag])) if tag in needed else ""
                if not any(a["name"] == portable.LIST for a in r["assets"]):
                    about += "   friends with launcher {} can't get more games then".format(tag.lstrip("v"))
            tick = ttk.Checkbutton(rows, text=about, variable=on, command=self.count)
            tick.pack(anchor="w", pady=2)
            if newest and r["id"] == newest["id"]:
                tick.state(["disabled"])
            self.ticks.append((on, r, size))
        self.count()

    def count(self):
        size = sum(size for on, _, size in self.ticks if on.get())
        self.button.configure(text="Delete {:.0f} MB".format(size / 1e6) if size else "Delete")
        self.button.state(["!disabled" if any(on.get() for on, _, _ in self.ticks) else "disabled"])

    def accept(self):
        self.answer = [r for on, r, _ in self.ticks if on.get()] or None
        if self.answer:
            self.destroy()


class Window(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Claudio Party: .exe, Git and GitHub")
        try:
            self.iconbitmap(str(ROOT / "package" / "ClaudioParty.ico"))
        except tk.TclError:
            pass
        self.geometry("1130x560")
        self.minsize(1130, 360)
        self.lines, self.busy, self.state = queue.Queue(), False, None
        self.repository = release.Repository(self.say)
        top = ttk.Frame(self, padding=(12, 10, 12, 4))
        top.pack(fill="x")
        ttk.Label(top, text="Project folder: {}".format(ROOT)).pack(anchor="w")
        self.status = ttk.Label(top, text="")
        self.status.pack(anchor="w")
        foot = ttk.Frame(self, padding=(12, 8, 12, 12))
        foot.pack(side="bottom", fill="x")
        self.buttons = {}
        for key, text, action in (("refresh", "Refresh", self.refresh), ("build", "Build all .exe", self.build), ("create", "Create repository", self.create),
                                  ("address", "Set GitHub address...", self.set_address), ("push", "Commit and push...", self.commit),
                                  ("merge", "Merge GitHub main...", self.merge), ("publish", "Publish release...", self.publish), ("delete", "Delete releases...", self.delete)):
            self.buttons[key] = ttk.Button(foot, text=text, command=action)
            self.buttons[key].pack(side="left", padx=(0, 6))
        ttk.Button(foot, text="Close", command=self.close).pack(side="right")
        middle = ttk.Frame(self, padding=(12, 2))
        middle.pack(fill="both", expand=True)
        bar = ttk.Scrollbar(middle)
        bar.pack(side="right", fill="y")
        self.text = tk.Text(middle, font=("Consolas", 10), wrap="word", state="disabled", yscrollcommand=bar.set)
        self.text.pack(side="left", fill="both", expand=True)
        bar.configure(command=self.text.yview)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(50, self.listen)
        self.refresh()

    # ------------------------------------------------------------------ text and work
    def say(self, text):
        """May be called from any thread."""
        self.lines.put(lambda: self.show(text))

    def show(self, text):
        self.text.configure(state="normal")
        self.text.insert("end", str(text) + "\n")
        self.text.configure(state="disabled")
        self.text.see("end")

    def listen(self):
        while not self.lines.empty():
            self.lines.get()()
        self.after(50, self.listen)

    def work(self, job, then=None, clash=None):
        """Does something that takes a while, while the window goes on. then: gets the result. clash: gets the files that clash in a merge."""
        if self.busy:
            return
        self.busy = True
        self.update_buttons()

        def run():
            result, problem = None, None
            try:
                result = job()
            except (release.Problem, OSError, subprocess.SubprocessError) as error:
                problem = error
            try:
                state = self.repository.state()
            except (release.Problem, OSError, ValueError) as error:
                state, problem = self.state, problem or error
            self.lines.put(lambda: done(result, problem, state))

        def done(result, problem, state):
            self.busy, self.state = False, state
            self.update_buttons()
            if problem:
                self.show("\n" + str(problem))
                if clash and getattr(problem, "files", None):
                    clash(problem.files)
                    return
                messagebox.showwarning(portable.TITLE, str(problem), parent=self)
            elif then:
                then(result)

        threading.Thread(target=run, daemon=True).start()

    def update_buttons(self):
        s, version = self.state, portable.version()
        if s is None:
            self.status.configure(text="Looking...")
        elif not s["git"]:
            self.status.configure(text="Git is not installed. Version {}.".format(version))
        elif not s["repository"]:
            self.status.configure(text="No repository yet. Version {}.".format(version))
        else:
            count = len(s["changes"])
            parts = ["Version " + version, s["address"][:-4] if s["address"].endswith(".git") else s["address"] or "no GitHub address yet",
                     "{} changed file{}".format(count, "" if count == 1 else "s") if count else "everything committed"]
            if s["ahead"] or s["commits"] and s["address"] and not s["pushed"]:
                parts.append("{} commit{} to push".format(s["ahead"] or s["commits"], "" if (s["ahead"] or s["commits"]) == 1 else "s"))
            if s["behind"]:
                parts.append("{} on GitHub to merge".format(s["behind"]))
            self.status.configure(text=".  ".join(parts) + ".")
        ready = s is not None and not self.busy
        here = ready and s["repository"]
        for key, on in (("refresh", not self.busy), ("build", not self.busy), ("create", ready and s["git"] and not s["repository"]), ("address", here),
                        ("push", here and s["address"]), ("merge", here and s["address"] and s["commits"]), ("publish", here and s["address"] and s["commits"]), ("delete", here and s["address"])):
            self.buttons[key].state(["!disabled" if on else "disabled"])

    # ------------------------------------------------------------------ buttons
    def refresh(self):
        def look():
            self.repository = release.Repository(self.say)
            if not self.repository.git:
                self.say("Git was not found. Install it from {} and click Refresh.\nBuild all .exe works without it.".format(release.GIT))
                return
            state = self.repository.state()
            if not state["repository"]:
                self.say("This folder is not a repository yet. Click Create repository.")
                return
            if state["address"]:
                self.repository.run("fetch", "origin", check=False)
            self.repository.run("status", "--short", "--branch")
        self.work(look)

    def build(self):
        self.show("")
        self.show("Comparing every .exe with the code of its game. Only those that don't match are built.")
        self.work(lambda: portable.build_all(self.say), lambda made: self.open(portable.DIST) if made else None)

    def create(self):
        name, email = self.repository.who()
        if not name or not email:
            answer = Ask(self, "Create repository", "Git writes a name and an e-mail address into every commit, and everybody can read them on GitHub. "
                         "If you want to keep your address private, use the one that GitHub gives you under Settings, Emails (it ends in users.noreply.github.com).",
                         (("name", "Name", name, 1), ("email", "E-mail", email, 1)), "Create").wait()
            if not answer or not answer["name"] or not answer["email"]:
                return
            name, email = answer["name"], answer["email"]
        self.work(lambda: self.repository.create(name, email), lambda _: self.show("\nDone. Next: make an empty repository on https://github.com/new and click Set GitHub address."))

    def set_address(self):
        answer = Ask(self, "Set GitHub address", "Make an empty repository on https://github.com/new first (no README, no licence), then paste its address here.",
                     (("address", "Address", self.state["address"] or "https://github.com/", 1),), "Set").wait()
        if answer:
            self.work(lambda: self.repository.set_address(answer["address"]))

    def commit(self):
        changes, version = self.state["changes"], portable.version()
        if not changes:
            self.work(self.repository.push)
            return
        answer = Ask(self, "Commit and push", "These {} files go to {}:".format(len(changes), self.state["address"]),
                     (("files", "Changes (A or ?? new, M changed, D deleted)", "\n".join(changes), 0), ("message", "What has changed", portable.TITLE + " " + version, 1)), "Commit and push").wait()
        if not answer:
            return
        if not answer["message"]:
            messagebox.showinfo(portable.TITLE, "Write a few words about what has changed.", parent=self)
            return

        def go():
            self.repository.commit(answer["message"])
            self.repository.push()
        self.work(go, lambda _: self.show("\nDone: " + self.state["address"]))

    def merge(self):
        if messagebox.askokcancel("Merge GitHub main", "This brings the changes on GitHub into this folder. If they clash with yours, you can choose to keep yours.", parent=self):
            self.work(self.repository.merge, clash=self.keep_mine)

    def keep_mine(self, files):
        """The merge stopped because these files clash."""
        if messagebox.askyesno("Merge GitHub main", "These files are different here and on GitHub:\n\n{}\n\nKeep the ones in this folder? Everything else on GitHub is still brought in, "
                               "and the other version stays in the history on GitHub.".format("\n".join(files[:15] + ["..."] * (len(files) > 15))), parent=self):
            self.work(lambda: self.repository.merge(files), lambda _: self.show("\nDone. Next: click Commit and push."), self.keep_mine)

    def publish(self):
        self.work(self.repository.ready_to_publish, self.publish_now)

    def publish_now(self, tag):
        answer = Ask(self, "Publish release", "This marks the version {} on GitHub, builds and uploads what has changed since the last release, and makes a release that everybody who can see the repository can download. Keep this window open until it says Done.".format(tag),
            (("notes", "What is new", release.notes(portable.version()), 12),), "Publish").wait()
        if not answer:
            return

        def go():
            address = portable.repository()
            files, _ = portable.build(self.say, self.repository.key(address + ".git"), strict=True)
            self.say("\nFor this release: " + ", ".join(f.name for f in files))
            self.names = files
            return self.repository.publish(answer["notes"], files)

        def then(result):
            page, problem = result
            if problem:
                self.show("\n{}\nThe version is marked, but nothing is uploaded. Nobody can play this version yet. Click Publish release again. If that doesn't help, drag these files from the folder that opens onto the page in the browser, and click Publish release there:\n{}".format(problem, "\n".join(f.name for f in self.names)))
                self.open(portable.DIST)
            else:
                self.show("\nDone: {} is on GitHub, with the launcher and the games.\n{}".format(tag, page))
                if self.repository.hidden:
                    messagebox.showwarning(portable.TITLE, "The repository is private, so the launcher of your friends can't download the games. On GitHub, open Settings and "
                                           "change the visibility to public, or send them all files from the folder dist.", parent=self)
            webbrowser.open(page)
        self.work(go, then)

    def delete(self):
        def look():
            releases = self.repository.releases()
            found = releases.all()
            return (releases, found) + releases.newest(found)

        def then(result):
            releases, found, newest, there = result
            if not found:
                messagebox.showinfo(portable.TITLE, "There are no releases on GitHub yet.", parent=self)
                return
            chosen = Choose(self, found, newest, there).wait()
            if not chosen or not messagebox.askyesno("Delete releases", "Delete {} from GitHub for good?".format(", ".join(r["tag_name"] for r in chosen)), icon="warning", default="no", parent=self):
                return

            def go():
                free = releases.remove([r["id"] for r in chosen])
                if there:
                    self.repository.check(portable.repository(), there["release"])
                return free
            self.work(go, lambda free: self.show("\nDone: {:.0f} MB less on GitHub.".format(free / 1e6)))
        self.work(look, then)

    def open(self, folder):
        if hasattr(os, "startfile"):
            os.startfile(str(folder))

    def close(self):
        if not self.busy or messagebox.askokcancel(portable.TITLE, "Something is still running. Close anyway?", parent=self):
            self.destroy()


if __name__ == "__main__":
    try:                                         # sharp letters on large screens
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    Window().mainloop()
