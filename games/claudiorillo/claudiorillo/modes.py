"""What the modes are: the order in the room, how many people they need, their settings and their turns. The host and the windows use the same."""

MODES = ("guess", "broken", "photocopy", "monster", "fake", "whose", "mole", "cartoon", "tale", "hands", "medley")
LEAST = dict(guess=2, broken=3, photocopy=3, monster=2, fake=3, whose=3, mole=3, cartoon=2, tale=2, hands=2, medley=3)
CHAINS = ("broken", "photocopy", "monster", "cartoon", "tale", "hands")     # something goes from person to person
FUN = ("cartoon", "tale", "hands")                                         # stars, but no points, no winner and no ELO
WORDS = ("guess", "mole", "medley")                                        # these use the sets of words
TWISTS = ("none", "blind", "line", "three", "mirror", "surprise")
TWISTED = ("guess", "broken", "photocopy", "monster", "fake", "whose", "cartoon", "tale", "hands", "medley")

CHOICES = dict(mode=MODES, rounds=(1, 2, 3, 4, 5), draw=(60, 80, 100, 120, 180), links=(3, 5, 7), frames=(6, 8, 12), still=(False, True),
               alone=(False, True), start=("question", "scribble", "free"), gap=(False, True), twist=TWISTS)
CFG = dict(mode="guess", rounds=3, draw=80, links=3, frames=8, still=False, alone=False, start="question", gap=False, twist="none")

VOICE, VOTE, RESULT = 4, 15, 6                   # seconds: a sentence aloud, about; to vote; to look at the result
REPLAY = 2                                       # a drawing takes this to appear, however many strokes it has
STROKE, MOLES = 10, 3                            # The mole: seconds for a stroke, words in a round
SKETCH, NAMING = 90, 10                          # Whose is it? and Fake title: to draw, and to put a name on each drawing
INVENT, BELIEVE, TRUTH = 30, 20, 9               # Fake title


def laps(n):
    """The mole: strokes for each of n people in a word. Three people get one more, or the drawing would have only six."""
    return 3 if n < 4 else 2


def step(kind, task, secs, look=0):
    return dict(kind=kind, task=task, secs=secs, look=look)


def plan(mode, cfg, n):
    """The turns of a chain with n people: what everybody does in each, and for how long. look: seconds to see what one has to copy."""
    if mode == "broken":
        links = min(cfg["links"], n if n % 2 else n - 1)
        draw = max(120, cfg["draw"])
        return [step("text", "write", 60)] + [step("draw", "draw", draw) if k % 2 else step("text", "describe", 45) for k in range(1, links)]
    if mode == "photocopy":
        return [step("draw", "gift", 80)] + [step("draw", "copy", s, 8) for s in (60, 45, 35, 30, 30)[:max(1, min(n, 7) - 2)]] + [step("text", "describe", 45)]
    if mode == "monster":
        return [step("draw", "part", 75) for _ in range(3)] + [step("text", "name", 30)]
    if mode == "cartoon":
        frames = [step("draw", "frame", 60)] + [step("draw", "next", 45) for _ in range(cfg["frames"] - 1)]
        return ([step("draw", "scene", 60)] if cfg["still"] else []) + frames
    if mode == "tale":
        return [step("text", "begin", 45)] + [step("text", "go", 40) for _ in range((2 * n if n < 4 else min(n, 6)) - 1)] + [step("draw", "cover", 90)]
    return [step("draw", "add", 60 if k == 0 else 45) for k in range(max(4, min(n, 6)))]         # hands


def seconds(mode, cfg, n):
    """The longest that a round takes with n people."""
    if mode == "guess":
        return n * (15 + cfg["draw"] + 7)
    if mode == "fake":
        return SKETCH + n * (INVENT + BELIEVE + TRUTH)
    if mode == "whose":
        return (SKETCH if cfg["start"] != "free" else 300) + naming(n) + 5 * n
    if mode == "mole":
        return MOLES * (n * laps(n) * STROKE + 20 + 15 + 8)
    if mode == "medley":
        others = [m for m in MODES if m not in FUN and m != "medley" and LEAST[m] <= n]
        return sum(seconds(m, cfg, n) for m in others) / max(1, len(others))
    steps = plan(mode, cfg, n)
    make = sum(s["secs"] + s["look"] for s in steps)
    texts, draws = (sum(s["kind"] == k for s in steps) for k in ("text", "draw"))
    each = dict(broken=texts * VOICE + draws * 5 + 5 + VOTE + 4, photocopy=2 * VOICE + draws * 3 + VOTE + RESULT, monster=7, cartoon=movie(cfg["frames"]),
                tale=texts * VOICE + 9, hands=draws * 2 + 6)[mode]
    return make + n * each + (40 if mode == "monster" else 0)


def naming(n):
    return max(20, NAMING * (n - 1))


def movie(frames):
    """How long a cartoon plays before the next one: three times, more or less."""
    return min(16, max(8, frames * .35 * 3 + 2))
