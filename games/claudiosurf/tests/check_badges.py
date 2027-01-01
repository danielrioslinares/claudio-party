"""Every badge right at its limit: earned, and just not earned. Then the icons on the results: does the mouse find each?"""
import pathlib
import sys

import numpy as np

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())
sys.path.insert(0, str(ROOT))
from beatit import badges, game, sdl, vector
from beatit.sdl import Event, Key


def names(**done):
    """The badges of a player with two colours who did this, and nothing else worth a badge."""
    tally = game.Tally(("drums", "bass"), "bass")
    tally.score, tally.caught, tally.passed, tally.lanes, tally.empty, tally.lost, tally.uses, tally.character = 1000, 60, 100, 3, 1, 1, 1, 1
    for key, value in done.items():
        getattr(tally, key).update(value) if isinstance(value, dict) else setattr(tally, key, value)
    badges.award(tally)
    assert tally.score == round(1000 * (1 + sum(b.share for b in tally.badges)))          # on Easy, which adds nothing
    return [b.name for b in tally.badges]


assert names() == []
for name, right, wrong in (
        ("Clean finish", [dict(empty=3)], [dict(empty=2), dict(empty=3, caught=0)]),
        ("Treasure hunter", [dict(got={"bass": 9}, seen={"bass": 10}), dict(got={"bass": 5}, seen={"bass": 5})],
         [dict(got={"bass": 8}, seen={"bass": 10}), dict(got={"bass": 4}, seen={"bass": 4}), dict(got={"drums": 90}, seen={"drums": 90})]),
        ("Monochrome", [dict(units={"drums": 50})], [dict(units={"drums": 49}), dict(units={"drums": 60, "bass": 60}, bundle=("drums", "bass", "vocals")), dict(units={"drums": 60}, colours=1)]),
        ("Never full", [dict(lost=0), dict(lost=0, caught=50)], [dict(lost=0, caught=49), dict(lost=0, caught=0, passed=0)]),
        ("Giant", [dict(giant=16)], [dict(giant=15), dict(largest=40)]),
        ("Chain reaction", [dict(chain=2)], [dict(chain=1)]),
        ("why r u gay?", [dict(flags=1)], [dict(flags=0), dict(units={"drums": 4, "bass": 4})]),
        ("Good neighbours", [dict(joined=10)], [dict(joined=9)]),
        ("No hands", [dict(uses=0)], [dict(uses=0, caught=49)]),
        ("Song slayer", [dict(victory=True)], [dict(victory=False)]),
        ("Encore", [dict(encore=8)], [dict(encore=7)])):
    for done in right:
        assert names(**done) == [name], (name, done, names(**done))
    for done in wrong:
        assert names(**done) == [], (name, done, names(**done))
assert len(badges.BADGES) == 11
for level, score in ((1, 1000), (2, 1100), (3, 1250), (4, 1500)):
    tally = game.Tally(("bass",), "bass")
    tally.score, tally.level, tally.character = 1000, level, 1
    badges.award(tally)
    assert tally.score == score and tally.badges == [], "the difficulty gives its share"
tally = game.Tally(("bass",), "bass")
tally.score, tally.caught, tally.passed, tally.lost, tally.lanes = 1000, 10, 10, 1, 3
badges.award(tally)
assert tally.score == 1350 and [b.name for b in tally.badges] == ["No hands"], "Claudio has no ability: 25% for that, and always No hands"
print("eleven badges: each is earned exactly at its limit, and its points are right")

sdl.start("ClaudioSurf check")
canvas = vector.Canvas("ClaudioSurf check", 1280, 720, driver=b"software")
app = game.App(canvas=canvas)
app.save, app.settings["delay"] = lambda: None, 0
entry = max(app.shelf.entries.values(), key=lambda e: len(e.playable))
for count in (1, 3, 9):
    app.crew.seats.clear()
    app.go(game.Join(app, entry))
    for k in range(count):
        app.frame([Event("button", 100 + k, button=1)], 1 / 60)
    app.go(game.Play(app, entry))
    tallies = app.screen.tallies
    for k, tally in enumerate(tallies):
        tally.badges = badges.BADGES[k:k + 3]
    app.go(game.Results(app, entry, app.screen.seats, tallies, False, "Band"))
    app.frame([], 1 / 60)
    assert len(app.screen.icons) == 14 * count
    said, text = [], canvas.text
    canvas.text = lambda words, *rest, **more: (said.append(str(words)), text(words, *rest, **more))[1]
    for x, y, w, h, badge, earned, k in list(app.screen.icons):
        assert 0 <= x and x + w <= canvas.w and 0 <= y and y + h <= canvas.h, "an icon outside the window"
        like = isinstance(badge, badges.Favourite)
        own = badge in game.CHARACTERS or badge in badges.LEVELS or like
        assert earned == (own or badge in tallies[k].badges)
        said.clear()
        mx, my = app.screen.at[0]
        app.frame([Event("move", 100, dx=(x + w / 2 - mx) / canvas.density, dy=(y + h / 2 - my) / canvas.density)], 1 / 60)
        app.c.show()
        assert badge.what in said and any(s.startswith(f"P{k + 1} {'got' if like else 'played' if own else 'earned' if earned else 'did not'}") for s in said), badge.name
    said.clear()
    app.frame([Event("move", 100, dx=-9999, dy=-9999)], 1 / 60)
    assert not any(b.what in said for b in badges.BADGES)
    canvas.text = text
for badge in badges.BADGES:
    assert np.abs(badge.strokes).max() <= 1, badge.name

# The favourite colour: the one with the most points. White, grey and golden blocks are no colour, and it adds nothing
palette = entry.palette
common, rare = palette.order[0], palette.order[-1]
for gained, best in (({common: 500, rare: 501}, rare), ({common: 502, rare: 501, "white": 9999}, common), ({"white": 50}, None), ({}, None)):
    tally = game.Tally((common, rare), rare)
    tally.gained.update(gained)
    like = badges.Favourite(tally, palette, vector.NAMES)
    assert like.track == best and like.share == 0 and like.rgb == (palette.colours[best] if best else None)
    app.crew.seats[0].character = 5
    app.go(game.Results(app, entry, app.crew.seats[:1], [tally], False, "Band"))
    drawn, lines = [], canvas.lines
    canvas.lines = lambda strokes, width, colour, *rest, **more: (drawn.append((len(strokes), tuple(np.ravel(colour))[:3])), lines(strokes, width, colour, *rest, **more))[1]
    app.frame([], 1 / 60)
    canvas.lines = lines
    ship = len(game.CHARACTERS[5].strokes)
    assert drawn.count((ship, like.rgb or game.WHITE)) == 2, "the character's badge and the cursor wear it"
app.go(game.Play(app, entry))
play = app.screen
play.now = 1.0
while play.band is None:
    app.frame([], 0.02)
box = next(b for b in play.parts[0].boxes if b.track in palette.order and not (b.hold or b.mate or b.partner))
play.catch(0, play.parts[0].boxes.index(box), box, box.time)
caught = play.tallies[0].gained[box.track]
assert caught > 0
play.settle([("clear", rare, 4, 0, {0: [4, 640]}, [(rare, 4, 0, 0, 0)])], box.time)
assert play.tallies[0].gained[rare] == 640 + caught * (box.track == rare) and sum(play.tallies[0].gained.values()) == play.tallies[0].score
play.leave()
print("the favourite colour is the one with the most points, and the character wears it")

# The list: every song fills the whole width, however long it is
app.go(game.Songs(app))
real, wide = app.list.glance, []
app.list.glance = lambda c, e, x, y, w, h: (wide.append((x, w)), real(c, e, x, y, w, h))
app.frame([], 1 / 60)
assert len(wide) > 1 and len(set(wide)) == 1, wide
long = max(app.shelf.entries.values(), key=lambda e: e.seconds)
before = long.seconds, long.ticks
long.ticks = {name: np.concatenate([marks + [k * long.seconds, 0] for k in range(20)]) if len(marks) else marks for name, marks in long.ticks.items()}
long.seconds *= 20
app.frame([], 1 / 60)
app.c.show()
if len(sys.argv) > 1:
    from PIL import Image
    app.frame([], 1 / 60)
    Image.fromarray(sdl.screenshot(app.c.renderer)[:, :, :3]).save(sys.argv[1])
long.seconds, long.ticks = before
print("all songs fill the same width in the list, also one of an hour")
print("the results show every badge as an icon, and the mouse finds its meaning")
