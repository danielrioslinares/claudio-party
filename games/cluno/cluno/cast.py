"""The 31 computer players: who they are, how they play, and what they look like.

All of them are our own drawings. Their names play with Cluno and with history, old stories, animals or professions. Nobody here
is, or looks like, a character or a living person that belongs to somebody else: the game may be sold one day.

To add one: a line in CAST. The drawing is in design units around the middle of the head (x to the right, y down), about 120 wide,
from y = -94 to 52. The eyes are usually at (-12, -1) and (12, -1), the mouth at y = 13 to 27."""
import math

from .shapes import curve, line, oval, rounded

# ---------------------------------------------------------------- how they play
# Chances: to hide a card in their turn, to play one that does not match although they have a better one, to dare it when they
# have nothing that matches, to play out of turn (each time somebody else thinks), to take too few, to peek, to cheat in the dark;
# to notice a cheat (each one only once, and nobody more than 1 in 3, or nobody dares to cheat), and to accuse somebody just like that. Times: to think, and to touch a J (1 is usual, 2 twice as slow).
USUAL = dict(hide=.05, wrong=.06, dare=.25, jump=.004, few=.2, peek=.05, dark=.3, sharp=.22, nervous=.012, think=1.0, reflex=1.0,
             first="",           # the cards they like to play first: "+", "rev", "wild", "red", "numbers" or "not +"
             hunts="",           # whom they accuse just like that: "leader" or anybody
             grudge="",          # they accuse whoever did this to them: "accuse", "+"
             immune=False,       # accusing them has no consequences for them: they only show their teeth
             temper=False,       # with more cards than anybody else they get angry, and then every + goes out
             tell="",            # the face that gives them away when they have cheated
             moods=.1, likes=("laugh", "rage", "cry", "shock", "cool", "saint", "giggle", "devil", "sleep"))
HONEST = dict(hide=0, wrong=0, dare=0, jump=0, few=0, peek=0, dark=0)


# ---------------------------------------------------------------- how they are drawn
def M(q):
    """The same on the other side."""
    return [(-x, y) for x, y in q]


def both(q, *how):
    return (q, *how), (M(q), *how)


def move(q, x, y, size=1.0):
    return [(a * size + x, b * size + y) for a, b in q]


def star(x, y, r, inner=.45):
    return line(*((x + (r if i % 2 == 0 else r * inner) * math.sin(i * math.pi / 5), y - (r if i % 2 == 0 else r * inner) * math.cos(i * math.pi / 5)) for i in range(11)))


def barrel(x0, y0, x1, y1, w):
    """A piece of a tube with straight ends."""
    d = math.hypot(x1 - x0, y1 - y0)
    u, v = (y0 - y1) / d * w / 2, (x1 - x0) / d * w / 2
    return line((x0 + u, y0 + v), (x1 + u, y1 + v), (x1 - u, y1 - v), (x0 - u, y0 - v), (x0 + u, y0 + v))


def fur(rx, ry, spikes, deep=7, x=0, y=0):
    """A shaggy oval."""
    out = []
    for i in range(spikes * 2 + 1):
        a, r = math.pi * i / spikes - 1.5, deep * (i % 2)
        out.append((x + (rx + r) * math.cos(a), y + (ry + r) * math.sin(a)))
    return line(*out)


def frill(rx, ry, waves, deep, x, y, a0=0.0, a1=6.2832):
    """A wavy oval, like lace."""
    n = waves * 6
    return [(x + (rx + deep * math.cos(waves * 2 * math.pi * i / n)) * math.cos(a0 + (a1 - a0) * i / n),
             y + (ry + deep * math.cos(waves * 2 * math.pi * i / n)) * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


ROUND, LONG, WIDE = oval(0, 0, 35), oval(0, 1, 30, 38), oval(0, 2, 40, 33)
EGG = curve((0, -36), (24, -28), (33, -4), (26, 20), (0, 37), (-26, 20), (-33, -4), (-24, -28), (0, -36), (8, -35))
OPEN = (oval(-12, -1, 8), oval(12, -1, 8))
BIG = (oval(-13, -1, 11), oval(13, -1, 11))
SMILE, GRIN = curve((-11, 15), (0, 21), (12, 14)), curve((-14, 12), (0, 15), (14, 12), (10, 23), (0, 27), (-10, 23), (-14, 12))
ANGRY = (line((-23, -14), (-5, -7)), line((23, -14), (5, -7)))
BEARD = curve((-34, 4), (-24, 10), (-13, 9), (0, 12), (13, 9), (24, 10), (34, 4), (31, 27), (18, 41), (0, 48), (-18, 41), (-31, 27), (-34, 4))
LASHES = (line((-19, -5), (-26, -9)), line((-20, 0), (-27, -1)), line((19, -5), (26, -9)), line((20, 0), (27, -1)))


def skin(colour, head=ROUND, behind=(), under=(), eyes=OPEN, pupils=((-12, -1), (12, -1)), ink=(), solid=(), front=(), calm=(), glasses=()):
    """colour: of the head, a name from draw.py. All the others are lists of what is drawn:
    (points, colour) filled, with an outline;  (points, "flat", colour) without it;  (points, "line") only a line;  (points, "line", colour, width) in another colour;
    (points, "tube", colour, width) a thick line with an outline, for snakes and arms.
    In this order: behind the head, the head, under (beards, snouts), the whites of the eyes, ink (lines of the face) and solid
    (the open mouth), front (hair, hats). When they show a reaction, it takes the place of eyes, ink, solid and calm, and the
    head changes its colour. glasses: in front, but not under sunglasses."""
    top = min(y for part in (behind, front) for q, *_ in part for _, y in q) if behind or front else -38       # of the hat
    return dict(top=top, colour=colour, head=head, behind=behind, under=under, eyes=eyes, pupils=pupils, ink=ink, solid=solid, front=front, calm=calm, glasses=glasses)


def who(key, name, about, look, honest=False, **play):
    return key, dict(name=name, about=about, skin=look, play={**USUAL, **(HONEST if honest else {}), **play})


def snake(x, y, *way, colour="green", turn=1):
    """One hair of Clunedusa."""
    q = curve((x, y), *way)
    hx, hy = q[-1]
    return (q, "tube", colour, 6), (oval(hx, hy, 6.5, 5.5), colour), (oval(hx - 2.2, hy - .5, 1.3), "flat", "ink"), (oval(hx + 2.2, hy - .5, 1.3), "flat", "ink"), \
        (line((hx + turn * 6, hy + 1), (hx + turn * 11, hy + 2)), "line", "redink", 2)


def leaf(a, r=34, size=1.0):
    """One leaf of a laurel wreath, at this angle."""
    x, y = r * math.cos(a), r * math.sin(a) - 6
    t = a + (.9 if x > 0 else -.9)
    along, side = (math.cos(t), math.sin(t)), (-math.sin(t), math.cos(t))
    return curve(*[(x + along[0] * u * size + side[0] * v * size, y + along[1] * u * size + side[1] * v * size) for u, v in ((-10, 0), (0, 5), (10, 0), (0, -5), (-10, 0), (-6, 3))])


CAST = dict((
    who("mars", "Cluno Mars", "Has no idea whose turn it is.", skin(
        "green", curve((0, -40), (28, -34), (39, -10), (25, 17), (0, 38), (-25, 17), (-39, -10), (-28, -34), (0, -40), (9, -39)),
        behind=(*both(curve((-28, -26), (-42, -42), (-46, -58)), "tube", "green", 5), *both(oval(-47, -64, 8), "pink")),
        eyes=(oval(-17, 3, 8.5), oval(17, 3, 8.5), oval(0, -15, 10)), pupils=((-17, 3), (17, 3), (0, -15)),
        ink=(curve((-9, 20), (0, 25), (9, 20)), line((2, 24), (3, 29), (7, 28), (7, 22))),
        under=((oval(-28, -12, 3, 2), "line"), (oval(29, -10, 2.5), "line")),
        front=((curve((-27, -33), (-26, -56), (-18, -68), (0, -62), (18, -68), (26, -56), (27, -33)) + [(-27, -33)], "brown"), (curve((-8, -62), (-3, -54), (0, -47)), "line"),
               (line((-27, -33), (-27, -44), (27, -44), (27, -33), (-27, -33)), "gold"),
               (curve((-49, -36), (-28, -36), (0, -38), (28, -36), (49, -36), (40, -26), (20, -27), (0, -29), (-20, -27), (-40, -26), (-49, -36)), "brown"))), jump=.07),

    who("george", "Sir George Cluno", "Never cheats, and sees it when others do.", skin(
        "peach", rounded(29, 30, .7),
        behind=((curve((4, -40), (-4, -66), (-26, -78), (-44, -66), (-52, -44), (-38, -54), (-28, -52), (-14, -40), (4, -40)), "red"),
                (curve((-41, 6), (-38, -24), (-18, -43), (0, -47), (18, -43), (38, -24), (41, 6), (34, 36), (12, 47), (0, 49), (-12, 47), (-34, 36), (-41, 6)), "grey")),
        ink=(line((-22, -13), (-6, -12)), line((22, -13), (6, -12)), line((-9, 18), (9, 17))),
        front=((curve((-37, -14), (-30, -34), (0, -43), (30, -34), (37, -14), (24, -21), (0, -24), (-24, -21), (-37, -14)), "grey"),
               (line((-22, -27), (-8, -31)), "line"), (line((22, -27), (8, -31)), "line"), (oval(-35, 2, 3.4), "gold"), (oval(35, 2, 3.4), "gold"))),
        honest=True, sharp=.28, nervous=0),

    who("clunopatra", "Clunopatra", "Taking cards is for servants.", skin(
        "brown", EGG,
        behind=((line((-36, -28), (-44, 34), (-22, 38), (22, 38), (44, 34), (36, -28), (0, -44), (-36, -28)), "coal"),
                (curve((-27, 40), (0, 52), (27, 40), (20, 32), (0, 40), (-20, 32), (-27, 40)), "gold")),
        ink=(line((-20, -4), (-30, -8)), line((20, -4), (30, -8)), curve((-21, -13), (-12, -16), (-4, -12)), curve((4, -12), (12, -16), (21, -13))),
        calm=((curve((-7, 18), (0, 16), (7, 18), (0, 23), (-7, 18)), "red"),),
        front=((line((-37, -14), (-34, -34), (0, -46), (34, -34), (37, -14), (26, -18), (0, -19), (-26, -18), (-37, -14)), "coal"),
               (curve((-37, -24), (0, -33), (37, -24), (36, -31), (0, -41), (-36, -31), (-37, -24)), "gold"),
               (curve((-4, -33), (-7, -46), (-9, -56), (0, -63), (9, -56), (7, -46), (4, -33), (-4, -33)), "gold"), (oval(0, -54, 1.6), "line"), (oval(0, -42, 2.5), "red"))),
        few=.85),

    who("julius", "Julius Cluno", "Came, saw, and played every + he had.", skin(
        "peach", LONG,
        under=((curve((-30, -16), (-34, -2), (-29, 2)), "line"),),
        ink=(curve((1, -4), (6, 9), (-2, 10)), line((-8, 20), (9, 18)), line((-21, -13), (-6, -11)), line((21, -13), (6, -11))),
        front=((curve((-31, -8), (-32, -28), (-16, -42), (4, -43), (22, -37), (32, -22), (31, -8), (24, -20), (14, -17), (6, -24), (-4, -17), (-14, -23), (-24, -17), (-31, -8)), "brown"),
               *((leaf(a), "green") for a in (3.05, 3.4, 3.75, 4.1, 6.37, 6.02, 5.67, 5.32)), (oval(0, -39, 4), "red"))),
        first="+"),

    who("clunoparte", "Clunoparte", "Attacks whoever is winning.", skin(
        "peach", WIDE,
        under=((oval(-26, 11, 6, 4), "pink"), (oval(26, 11, 6, 4), "pink")),
        ink=(*ANGRY, curve((-9, 20), (0, 16), (9, 20))),
        front=((curve((-9, -25), (-4, -12), (6, -18), (9, -26), (-9, -25)), "brown"),
               (curve((-54, -14), (-46, -34), (-24, -52), (0, -60), (24, -52), (46, -34), (54, -14), (28, -24), (0, -27), (-28, -24), (-54, -14)), "coal"),
               (curve((-46, -21), (-24, -30), (0, -33), (24, -30), (46, -21)), "line", "goldink", 3),
               (oval(0, -47, 9), "blue"), (oval(0, -47, 5.5), "flat", "card"), (oval(0, -47, 2.6), "flat", "redink"))),
        nervous=.07, hunts="leader"),

    who("davinci", "Cluno da Vinci", "Keeps his masterpieces for the end.", skin(
        "peach", EGG,
        behind=((curve((-30, -24), (-44, 4), (-42, 34), (-24, 46), (24, 46), (42, 34), (44, 4), (30, -24), (0, -36), (-30, -24)), "orange"),),
        under=((curve((-33, 6), (-20, 13), (-10, 9), (0, 12), (10, 9), (20, 13), (33, 6), (27, 30), (14, 40), (4, 49), (-6, 42), (-18, 39), (-28, 26), (-33, 6)), "orange"),
               (line((-14, 30), (-10, 40)), "line"), (line((0, 32), (1, 44)), "line"), (line((14, 29), (11, 38)), "line")),
        ink=(curve((-22, -12), (-13, -18), (-4, -12)), curve((4, -12), (13, -18), (22, -12)), curve((-8, 20), (0, 23), (8, 20))),
        front=((curve((-36, -18), (-44, -36), (-24, -54), (6, -56), (36, -46), (44, -26), (34, -16), (0, -25), (-36, -18)), "red"),
               (curve((-35, -19), (0, -28), (35, -18)), "line"), (line((8, -56), (12, -64)), "line"))),
        first="numbers", think=1.3),

    who("sherlock", "Sherlock Cluno", "Notices one cheat in three.", skin(
        "peach", LONG,
        eyes=(oval(-12, -1, 8), oval(13, 0, 13)), pupils=((-12, -1), (13, 0)),
        ink=(curve((-22, -12), (-13, -19), (-5, -13)), curve((-9, 20), (1, 21), (9, 16))),
        glasses=((line((23, 11), (40, 33)), "tube", "brown", 6), (oval(13, 0, 15), "line", "goldink", 5)),
        front=((curve((-34, -14), (-32, -36), (0, -52), (32, -36), (34, -14), (0, -22), (-34, -14)), "orange"),
               (line((-20, -19), (-15, -45)), "line"), (line((0, -23), (0, -50)), "line"), (line((20, -19), (15, -45)), "line"), (curve((-33, -28), (0, -38), (33, -28)), "line"),
               (curve((-33, -15), (-52, -12), (-46, -24), (-32, -27), (-33, -15)), "orange"), (curve((33, -15), (52, -12), (46, -24), (32, -27), (33, -15)), "orange"),
               (curve((0, -52), (-12, -62), (-15, -50), (0, -52)), "brown"), (curve((0, -52), (12, -62), (15, -50), (0, -52)), "brown"))),
        sharp=.33, think=1.2),

    who("count", "Count Cluno", "Well behaved, until the lights go out.", skin(
        "card", EGG,
        behind=((curve((-20, 30), (-50, 2), (-55, 26), (-44, 46), (44, 46), (55, 26), (50, 2), (20, 30), (-20, 30)), "coal"),
                (curve((-18, 34), (-44, 14), (-42, 32), (-34, 46), (34, 46), (42, 32), (44, 14), (18, 34), (-18, 34)), "red"),
                *both(line((-29, -12), (-46, -24), (-33, 6)), "card")),
        ink=(*ANGRY, line((-13, 15), (13, 15))), solid=(),
        calm=(*both(line((-10, 15), (-7.5, 23), (-5, 15)), "card"),),
        front=((curve((-34, -4), (-36, -28), (-18, -42), (0, -45), (18, -42), (36, -28), (34, -4), (28, -20), (14, -28), (0, -13), (-14, -28), (-28, -20), (-34, -4)), "coal"),)),
        hide=0, wrong=0, dare=0, jump=0, few=0, peek=0, dark=1.0, likes=("devil", "sleep", "saint")),

    who("captain", "Captain Cluno", "Buries cards like treasure.", skin(
        "peach", ROUND,
        under=((curve((-34, 6), (-22, 13), (-10, 9), (0, 11), (10, 9), (22, 13), (34, 6), (30, 28), (16, 37), (0, 48), (-16, 37), (-30, 28), (-34, 6)), "brown"), (oval(-38, 10, 6), "line", "goldink", 3)),
        eyes=(oval(-12, -1, 9),), pupils=((-12, -1),),
        ink=(line((-22, -12), (-5, -9)), curve((-10, 18), (0, 23), (10, 17))),
        front=((line((-34, -18), (34, 12)), "line", "ink", 3), (curve((3, -8), (13, -11), (23, -7), (22, 5), (12, 9), (4, 4), (3, -8)), "coal"),
               (curve((-52, -18), (-40, -42), (-22, -48), (0, -62), (22, -48), (40, -42), (52, -18), (26, -25), (0, -22), (-26, -25), (-52, -18)), "coal"),
               (line((-13, -33), (13, -46)), "line", "card", 4), (line((13, -33), (-13, -46)), "line", "card", 4), (oval(0, -42, 8.5, 7.5), "card"), (oval(-3, -42, 2), "flat", "ink"), (oval(3, -42, 2), "flat", "ink"))),
        hide=.28),

    who("bot", "Clunobot", "Fast, correct and completely honest.", skin(
        "grey", rounded(35, 32, .28),
        behind=((line((0, -30), (0, -52)), "tube", "grey", 5), (oval(0, -58, 7), "red"), *both(move(rounded(7, 11, .4), -39, 0), "gold")),
        eyes=(move(rounded(10, 9, .3), -13, -5), move(rounded(10, 9, .3), 13, -5)), pupils=((-13, -5), (13, -5)),
        under=(*both(oval(-27, -24, 1.6), "line"), *both(oval(-27, 24, 1.6), "line")),
        ink=(line((-9, 13), (-9, 22)), line((-3, 13), (-3, 22)), line((3, 13), (3, 22)), line((9, 13), (9, 22)), line((-16, 13), (16, 13), (16, 22), (-16, 22), (-16, 13)))),
        honest=True, think=.45, reflex=.45, nervous=0, sharp=.28, moods=0),

    who("donclunote", "Don Clunote", "Sees cheaters everywhere. They are windmills.", skin(
        "peach", oval(0, 1, 27, 38),
        behind=(*both(curve((-24, -16), (-32, 0), (-29, 18), (-22, 8), (-24, -16)), "grey"),),
        under=((curve((-10, 27), (0, 30), (10, 27), (6, 40), (0, 52), (-6, 40), (-10, 27)), "grey"),),
        ink=(curve((-22, -15), (-14, -13), (-5, -17)), curve((22, -15), (14, -13), (5, -17)), curve((1, 0), (5, 9), (-2, 10)), curve((-6, 22), (0, 21), (6, 22))),
        front=((curve((0, 13), (-10, 11), (-24, 18), (-34, 10), (-24, 23), (-8, 18), (0, 16), (8, 18), (24, 23), (34, 10), (24, 18), (10, 11), (0, 13)), "grey"),
               (curve((-29, -24), (-27, -42), (-14, -53), (0, -56), (14, -53), (27, -42), (29, -24), (0, -28), (-29, -24)), "gold"), (oval(0, -25, 43, 8), "gold"),
               (curve((-13, -17), (-9, -24), (0, -27), (9, -24), (13, -17), (0, -16), (-13, -17)), "peach"), (curve((-20, -38), (-15, -46), (-6, -50)), "line", "card", 4))),
        nervous=.14, sharp=.1),

    who("mona", "Mona Cluno", "Smiles the same when she cheats.", skin(
        "peach", EGG,
        behind=((curve((0, -42), (-32, -32), (-40, 0), (-44, 40), (-18, 46), (18, 46), (44, 40), (40, 0), (32, -32), (0, -42)), "brown"),),
        eyes=(oval(-12, -1, 8.5, 7), oval(12, -1, 8.5, 7)),
        ink=(curve((-22, -3), (-12, -9), (-3, -3)), curve((3, -3), (12, -9), (22, -3)), curve((1, 0), (4, 9), (-2, 10)), curve((-8, 18), (0, 20), (9, 15))),
        front=(*both(curve((0, -40), (-20, -36), (-33, -16), (-37, 12), (-30, 20), (-29, -4), (-20, -22), (0, -36), (0, -40)), "brown"),
               (curve((-37, -12), (-26, -38), (0, -47), (26, -38), (37, -12)), "line", "goldink", 3))),
        hide=.16, few=.4, peek=.15, moods=.45, likes=("saint",), tell="saint"),

    who("clunedusa", "Clunedusa", "Accuse her once and you will regret it.", skin(
        "wild", EGG,
        behind=(*snake(-22, -18, (-38, -22), (-43, -6), (-48, 2), turn=-1), *snake(22, -18, (38, -22), (43, -6), (48, 2)),
                *snake(-20, -22, (-32, -40), (-44, -36), (-48, -46), turn=-1), *snake(20, -22, (32, -40), (44, -36), (48, -46)),
                *snake(-28, 0, (-42, 14), (-38, 28), (-46, 38), turn=-1), *snake(28, 0, (42, 14), (38, 28), (46, 38))),
        ink=(*LASHES, *ANGRY, line((-9, 17), (9, 17))), calm=((line((-6, 17), (-4, 22), (-2, 17)), "card"), (line((2, 17), (4, 22), (6, 17)), "card")),
        front=(*snake(-10, -26, (-14, -46), (-26, -54), (-24, -68), turn=-1), *snake(10, -26, (14, -46), (26, -54), (24, -68)), *snake(0, -26, (4, -46), (-5, -60), (1, -76)),
               (curve((-30, -12), (-22, -30), (0, -37), (22, -30), (30, -12), (16, -22), (0, -18), (-16, -22), (-30, -12)), "green"))),
        grudge="accuse", likes=("rage", "devil", "cool")),

    who("clunotaur", "Clunotaur", "Sees red, and plays it first.", skin(
        "brown", curve((-30, -30), (0, -38), (30, -30), (34, -6), (26, 16), (22, 30), (0, 36), (-22, 30), (-26, 16), (-34, -6), (-30, -30), (-18, -37)),
        behind=(*both(curve((-26, -26), (-46, -30), (-54, -46), (-48, -64), (-44, -46), (-32, -40), (-16, -36), (-26, -26)), "card"),
                *both(curve((-30, -16), (-50, -18), (-56, -4), (-42, 0), (-30, -4), (-30, -16)), "brown")),
        under=((oval(0, 21, 26, 17), "peach"), *both(oval(-10, 17, 3, 4), "ink")),
        ink=(*ANGRY, curve((-13, 31), (0, 28), (13, 31))),
        front=((oval(0, 29, 9, 9, -.3, 3.44), "line", "goldink", 4), (curve((-16, -28), (-12, -44), (-4, -36), (2, -48), (7, -36), (16, -42), (14, -26), (4, -18), (-6, -18), (-16, -28)), "coal"))),
        first="red", likes=("rage",), moods=.25),

    who("claus", "Cluno Claus", "Would never give anybody a +.", skin(
        "peach", ROUND,
        under=((oval(-24, 8, 7, 5), "pink"), (oval(24, 8, 7, 5), "pink"), (BEARD, "card")),
        ink=(curve((-9, 23), (0, 27), (9, 23)),),
        front=(*both(curve((-22, -11), (-14, -18), (-4, -12), (-13, -12), (-22, -11)), "card"),
               (curve((0, 13), (-9, 9), (-24, 15), (-12, 21), (0, 17), (12, 21), (24, 15), (9, 9), (0, 13)), "card"), (oval(0, 8, 6, 5), "pink"),
               (curve((-31, -22), (-22, -48), (4, -64), (34, -56), (50, -30), (40, -36), (28, -34), (31, -22), (0, -28), (-31, -22)), "red"), (oval(50, -24, 8), "card"),
               (curve((-37, -14), (-38, -26), (0, -34), (38, -26), (37, -14), (0, -22), (-37, -14)), "card"))),
        first="not +", likes=("laugh", "saint"), few=.05, hide=.02),

    who("tutanclunon", "Tutanclunon", "3000 years old. Takes his time.", skin(
        "gold", EGG,
        behind=((curve((-30, -34), (-46, -6), (-54, 36), (-30, 46), (30, 46), (54, 36), (46, -6), (30, -34), (0, -44), (-30, -34)), "gold"),
                *(x for dy in (-16, -2, 12, 26) for x in both(line((-33, dy), (-46 - dy * .18, dy + 5)), "line", "blueink", 6)),
                (line((-6, 34), (-8, 50), (8, 50), (6, 34), (-6, 34)), "blue")),
        ink=(line((-20, -3), (-30, -6)), line((20, -3), (30, -6)), line((-22, -13), (-4, -13)), line((22, -13), (4, -13)), line((-8, 19), (8, 19))),
        front=((curve((-35, -14), (-30, -34), (0, -44), (30, -34), (35, -14), (0, -23), (-35, -14)), "gold"), *((line((x, -21 - abs(x) * .01), (x * .8, -40 + abs(x) * .25)), "line", "blueink", 5) for x in (-24, -12, 12, 24)),
               (curve((-4, -25), (-7, -40), (-8, -50), (0, -56), (8, -50), (7, -40), (4, -25), (-4, -25)), "green"), (oval(0, -48, 1.5), "line"))),
        think=2.4, reflex=1.7, likes=("sleep",)),

    who("mercluno", "Mercluno", "Changes the colour whenever he can.", skin(
        "peach", EGG,
        under=((curve((-33, 4), (-24, 11), (-12, 9), (0, 12), (12, 9), (24, 11), (33, 4), (30, 26), (16, 38), (10, 52), (0, 44), (-8, 52), (-18, 38), (-30, 26), (-33, 4)), "blue"),),
        ink=(curve((-8, 21), (0, 24), (8, 21)),),
        front=(*both(curve((-26, -10), (-16, -19), (-4, -12), (-14, -12), (-26, -10)), "blue"),
               (curve((-26, -24), (-18, -52), (-4, -74), (22, -90), (18, -74), (22, -58), (28, -24), (0, -31), (-26, -24)), "wild"),
               (curve((-48, -18), (-24, -29), (0, -32), (24, -29), (48, -18), (26, -17), (0, -20), (-26, -17), (-48, -18)), "wild"),
               (star(0, -48, 9), "gold"), (star(13, -66, 5), "gold"), (star(-9, -33, 4), "gold"))),
        first="wild", likes=("cool", "giggle")),

    who("clunospeare", "Clunospeare", "Every card is a tragedy.", skin(
        "peach", curve((0, -40), (25, -31), (32, -6), (25, 18), (0, 37), (-25, 18), (-32, -6), (-25, -31), (0, -40), (9, -38)),
        behind=((frill(45, 15, 11, 3.5, 0, 35), "card"), *((line((x * .55, 32 + abs(x) * .05), (x, 46 - abs(x) * .16)), "line") for x in (-36, -22, -8, 8, 22, 36)),
                *both(curve((-24, -30), (-38, -20), (-44, 4), (-38, 18), (-27, 14), (-24, -30)), "brown")),
        ink=(curve((-21, -13), (-12, -17), (-4, -12)), curve((4, -12), (12, -17), (21, -13)), curve((-5, 21), (0, 23), (5, 21))),
        under=((curve((-5, 27), (0, 25), (5, 27), (0, 38), (-5, 27)), "brown"),),
        front=(*both(curve((0, 14), (-8, 11), (-17, 17), (-8, 17), (0, 17), (0, 14)), "brown"), *both(curve((-24, -33), (-36, -20), (-39, 2), (-31, 4), (-29, -14), (-20, -28), (-24, -33)), "brown"),
               (curve((28, -4), (40, -30), (56, -48), (52, -28), (40, -8), (30, 2), (28, -4)), "blue"), (line((26, 4), (50, -40)), "line"))),
        moods=.9, likes=("cry", "shock", "rage")),

    who("clunozart", "Clunozart", "Plays everything allegro.", skin(
        "peach", ROUND,
        behind=((curve((-22, -36), (-44, -18), (-40, 20), (40, 20), (44, -18), (22, -36), (0, -44), (-22, -36)), "card"), *both(curve((-4, 40), (-24, 32), (-26, 50), (-4, 44), (-4, 40)), "pink"), (oval(0, 42, 5), "pink")),
        under=((oval(-23, 11, 6, 4), "pink"), (oval(23, 11, 6, 4), "pink")),
        ink=(curve((-21, -13), (-12, -18), (-4, -13)), curve((4, -13), (12, -18), (21, -13))), solid=(GRIN,),
        front=((curve((-35, -10), (-36, -34), (-16, -50), (12, -52), (34, -38), (35, -10), (26, -21), (0, -27), (-26, -21), (-35, -10)), "card"), (curve((-22, -34), (-4, -44), (18, -38)), "line"),
               *(x for y in (-4, 11) for x in (*both(move(rounded(12, 7, .8), -40, y), "card"), *both(oval(-40, y, 4, 2.4), "line"))))),
        think=.4, reflex=.8, likes=("laugh", "cool")),

    who("astro", "Astrocluno", "So far away that everything arrives late.", skin(
        "brown", rounded(28, 29, .85),
        behind=((oval(0, 0, 47), "card"), (line((-30, 38), (30, 38), (34, 51), (-34, 51), (-30, 38)), "grey"), (oval(0, -1, 39), "coal"), (star(-27, -19, 3), "gold"), (star(27, 16, 3), "gold"), (star(29, -14, 2), "gold"),
                *both(move(rounded(6, 12, .5), -48, 2), "orange"), (line((34, -36), (44, -56)), "line"), (oval(45, -59, 4.5), "red")),
        ink=(curve((-9, 16), (0, 20), (10, 15)), curve((-20, -12), (-12, -15), (-5, -12)), curve((5, -12), (12, -15), (20, -12))),
        front=((curve((-20, -24), (-10, -36), (4, -33), (16, -36), (21, -24), (10, -21), (0, -26), (-10, -20), (-20, -24)), "orange"), (oval(0, -1, 39), "line"),
               (curve((-33, -11), (-27, -24), (-16, -32)), "line", "card", 5), (oval(-34, -3, 1.5), "line", "card", 4))),
        think=1.7, reflex=1.8, likes=("sleep", "shock")),

    who("clowno", "Clowno", "Plays anything at any time, for fun.", skin(
        "card", ROUND,
        behind=tuple(x for dx, dy, r in ((-36, -20, 13), (-44, -2, 13), (-37, 16, 12)) for x in ((oval(dx, dy, r), "green"), (oval(-dx, dy, r), "blue"))),
        under=(*both(line((-12, -16), (-8, -2), (-12, 14), (-16, -2), (-12, -16)), "gold"),),
        calm=((curve((-22, 13), (0, 18), (22, 13), (17, 27), (0, 33), (-17, 27), (-22, 13)), "pink"), (curve((-16, 18), (0, 23), (16, 18)), "line")),
        front=((oval(0, 8, 8), "red"), (curve((-14, -32), (-12, -50), (0, -55), (12, -50), (14, -32), (0, -35), (-14, -32)), "wild"), (curve((-22, -30), (0, -36), (22, -30), (0, -27), (-22, -30)), "wild"),
               (line((8, -52), (14, -66)), "line"), *((oval(14 + 5 * math.cos(a), -70 + 5 * math.sin(a), 4), "pink") for a in (0, 1.57, 3.14, 4.71)), (oval(14, -70, 3), "gold"))),
        wrong=.45, dare=.9, jump=.03, likes=("laugh", "giggle", "shock"), moods=.35),

    who("granny", "Granny Cluno", "Sweet, harmless, and the worst cheat here.", skin(
        "peach", WIDE,
        behind=((line((-26, -74), (18, -44)), "tube", "red", 3), (line((26, -74), (-18, -44)), "tube", "blue", 3), (oval(-27, -75, 4), "gold"), (oval(27, -75, 4), "gold"), (oval(0, -52, 17, 15), "grey"),
                *(((oval(x, 38 + 7 * math.cos(x / 22), 5)), "card") for x in (-24, -13, 0, 13, 24))),
        under=((oval(-27, 12, 7, 5), "pink"), (oval(27, 12, 7, 5), "pink")),
        ink=(curve((-9, 18), (0, 23), (9, 18)), curve((-15, 14), (-17, 18), (-14, 22)), curve((15, 14), (17, 18), (14, 22))),
        glasses=((oval(-13, 1, 12, 10), "line"), (oval(13, 1, 12, 10), "line"), (curve((-3, 0), (0, -2), (3, 0)), "line"), (curve((-25, 1), (-38, -6)), "line"), (curve((25, 1), (38, -6)), "line")),
        front=((curve((-40, 0), (-40, -24), (-20, -38), (0, -42), (20, -38), (40, -24), (40, 0), (34, -12), (18, -22), (0, -17), (-18, -22), (-34, -12), (-40, 0)), "grey"),
               (curve((-24, -30), (-10, -25), (0, -22)), "line"), (curve((24, -30), (10, -25), (0, -22)), "line"), (curve((-9, -55), (0, -61), (9, -54)), "line"))),
        hide=.25, few=.6, peek=.3, wrong=.22, jump=.01, likes=("saint", "giggle")),

    who("professor", "Prof. Clunol", "An experiment: somebody else every round.", skin(
        "brown", curve((0, -38), (24, -33), (33, -10), (26, 17), (0, 36), (-26, 17), (-33, -10), (-24, -33), (0, -38), (9, -37)),
        behind=(*both(line((-22, -26), (-40, -44), (-38, -28), (-56, -26), (-43, -14), (-56, -2), (-41, 0), (-46, 16), (-28, 8), (-22, -26)), "gold"),),
        eyes=(oval(-13, -2, 12), oval(14, -2, 9)), pupils=((-13, -2), (14, -2)),
        ink=(curve((-15, 14), (0, 16), (15, 14), (10, 24), (0, 26), (-10, 24), (-15, 14)), line((-9, 15), (-7, 24)), line((-3, 16), (-2, 26)), line((3, 16), (3, 26)), line((9, 15), (8, 24))),
        glasses=((oval(-13, -2, 14), "line", "redink", 4.5), (oval(14, -2, 11), "line", "blueink", 4.5), (line((-27, -4), (-34, -7)), "line"), (line((25, -4), (34, -7)), "line")),
        front=((line((3, -38), (-6, -56), (3, -54), (-1, -72), (14, -50), (5, -52), (10, -38), (3, -38)), "gold"),)),
        likes=("giggle", "devil", "shock")),

    who("clunicorn", "Clunicorn", "Believes that everybody is good.", skin(
        "card", curve((-24, -32), (0, -38), (24, -32), (32, -8), (26, 14), (22, 32), (0, 40), (-22, 32), (-26, 14), (-32, -8), (-24, -32), (-14, -37)),
        behind=(*both(curve((-18, -32), (-32, -54), (-34, -32), (-28, -20), (-18, -32)), "card"),
                (curve((-10, -40), (-40, -38), (-50, -6), (-44, 30), (-34, 42), (-28, 10), (-22, -20), (-10, -40)), "pink"), (curve((-16, -36), (-36, -24), (-42, 4), (-36, 28), (-29, 4), (-22, -20), (-16, -36)), "blue")),
        under=((curve((-20, 18), (0, 14), (20, 18), (21, 31), (0, 40), (-21, 31), (-20, 18)), "peach"), *both(line((-9, 21), (-6, 24)), "line")),
        ink=(*LASHES, curve((-9, 30), (0, 34), (9, 30))),
        front=((curve((-9, -30), (0, -84), (9, -30), (0, -27), (-9, -30)), "gold"), (line((-7, -42), (5, -47)), "line"), (line((-5, -54), (4, -59)), "line"), (line((-3, -66), (2, -70)), "line"),
               (curve((-4, -36), (-18, -40), (-28, -26), (-24, -14), (-14, -18), (-6, -24), (-4, -36)), "gold"), (curve((2, -36), (18, -40), (28, -26), (22, -18), (10, -22), (2, -36)), "pink"))),
        honest=True, sharp=0, nervous=0, moods=.3, likes=("laugh", "saint", "giggle")),

    who("octocluno", "Octocluno", "Eight arms: always first to touch the J.", skin(
        "pink", curve((0, -54), (30, -44), (40, -16), (32, 12), (22, 28), (0, 32), (-22, 28), (-32, 12), (-40, -16), (-30, -44), (0, -54), (10, -53)),
        behind=(*both(curve((-20, 14), (-40, 11), (-50, 22), (-45, 33), (-38, 26)), "tube", "pink", 8), *both(curve((-16, 22), (-27, 30), (-37, 43), (-25, 44)), "tube", "pink", 8), *both(curve((-7, 24), (-9, 36), (-14, 44), (-5, 44)), "tube", "pink", 8)),
        under=((oval(-22, -32, 5, 4), "line"), (oval(-10, -42, 3), "line"), (oval(24, -28, 4), "line")),
        eyes=BIG, pupils=((-13, -1), (13, -1)), ink=(oval(0, 20, 4, 4.5),)),
        reflex=.35, few=.1, likes=("cool", "giggle", "shock")),

    who("cactus", "Clunocactus", "Prickly: accuses whoever gives it a +.", skin(
        "green", curve((0, -50), (22, -42), (30, -18), (30, 20), (26, 42), (0, 46), (-26, 42), (-30, 20), (-30, -18), (-22, -42), (0, -50), (8, -49)),
        behind=((curve((-26, 20), (-48, 18), (-48, -4)), "tube", "green", 15), (curve((26, 8), (48, 6), (48, -18)), "tube", "green", 15)),
        under=tuple((line((x - 3, y - 3), (x + 3, y + 3)), "line") if i % 2 else (line((x + 3, y - 3), (x - 3, y + 3)), "line")
                    for i, (x, y) in enumerate(((-17, -30), (0, -38), (16, -28), (-22, 18), (23, 20), (-10, 36), (10, 37), (-48, 4), (48, -8), (-40, 19), (40, 7)))),
        ink=(*ANGRY, curve((-9, 21), (0, 16), (9, 21))),
        front=(*((oval(7 * math.cos(a), -58 + 7 * math.sin(a), 6), "pink") for a in (.3, 1.56, 2.8, 4.1, 5.3)), (oval(0, -58, 4.5), "gold"))),
        grudge="+", likes=("rage", "cool")),

    who("meow", "Cluno Meow", "Curious: peeks at every hand in reach.", skin(
        "peach", WIDE,
        behind=((curve((-36, -12), (-38, -50), (-10, -32), (-36, -12)), "orange"), (curve((36, -12), (38, -50), (26, -46), (10, -32), (36, -12)), "coal"), *both(line((-30, -24), (-31, -39), (-19, -31), (-30, -24)), "pink")),
        under=((curve((3, -12), (12, -18), (26, -12), (29, 2), (18, 13), (6, 9), (3, -12)), "orange"), (curve((-20, -28), (-8, -24), (4, -30), (-6, -31), (-20, -28)), "coal")),
        eyes=BIG, pupils=((-13, -1), (13, -1)),
        ink=(curve((-11, 17), (-6, 22), (0, 17), (6, 22), (11, 17)),),
        front=((line((-4, 10), (4, 10), (0, 15), (-4, 10)), "pink"), *both(line((-24, 12), (-52, 7)), "line"), *both(line((-24, 17), (-53, 18)), "line"), *both(line((-23, 22), (-49, 29)), "line"))),
        peek=.65, likes=("giggle", "sleep", "shock")),

    who("clunombus", "Clunombus", "Sailed the wrong way, and will do it again.", skin(
        "peach", ROUND,
        behind=((curve((-28, -26), (-43, -4), (-42, 26), (-26, 32), (26, 32), (42, 26), (43, -4), (28, -26), (0, -36), (-28, -26)), "brown"),),
        eyes=(oval(-12, -1, 8),), pupils=((-12, -1),),
        ink=(curve((-21, -12), (-12, -17), (-4, -12)), curve((-10, 18), (0, 20), (9, 16))),
        front=((curve((-36, -8), (-38, -26), (-22, -36), (22, -36), (38, -26), (36, -8), (26, -18), (0, -22), (-26, -18), (-36, -8)), "brown"),
               (curve((-30, -30), (-26, -54), (2, -62), (28, -52), (32, -30), (0, -34), (-30, -30)), "red"),
               (curve((-45, -24), (-38, -38), (-16, -32), (0, -42), (16, -32), (38, -38), (45, -24), (22, -22), (0, -26), (-22, -22), (-45, -24)), "red"), (oval(0, -34, 4), "gold")),
        glasses=((barrel(39, 7, 55, 12, 23), "gold"), (barrel(24, 2, 41, 7.5, 18), "brown"), (barrel(8, -3, 26, 2.5, 14), "gold"), (barrel(5, -4, 10, -2.5, 18), "coal"))),
        first="rev", likes=("cool", "shock")),

    who("clunocchio", "Clunocchio", "Cheats, and his face gives him away.", skin(
        "orange", LONG,
        under=((curve((-22, -22), (-18, -28), (-8, -24)), "line"), (curve((16, 24), (21, 14), (24, 4)), "line"), (curve((-26, 6), (-23, 16), (-17, 24)), "line"), *both(oval(-27, -2, 2), "line")),
        ink=(line((-11, 17), (-11, 35)), line((11, 17), (11, 35)), curve((-11, 17), (0, 21), (11, 17)), curve((-20, -12), (-12, -16), (-5, -12)), curve((5, -12), (12, -16), (20, -12))),
        front=((line((3, 9), (49, 4)), "tube", "orange", 9), (oval(49, 4, 2), "line"), (curve((18, 5), (26, 7), (36, 4)), "line", "brown", 2),
               (line((-34, -20), (0, -62), (34, -20), (0, -27), (-34, -20)), "card"), (line((0, -62), (0, -28)), "line"), (line((-40, -14), (-34, -28), (0, -36), (34, -28), (40, -14), (0, -22), (-40, -14)), "card"),
               (line((-20, -24), (-8, -27)), "line", "rule", 2), (line((8, -27), (22, -23)), "line", "rule", 2))),
        hide=.15, wrong=.15, few=.45, peek=.2, tell="shock"),

    who("gates", "Cluno Gates", "Merciless. Accuse him, and he only smiles.", skin(
        "grey", line((-36, -34), (36, -34), (38, 40), (-38, 40), (-36, -34)),
        behind=((line((0, -50), (0, -86)), "line"), (curve((0, -86), (14, -90), (24, -82), (36, -84), (30, -74), (36, -66), (22, -66), (12, -70), (0, -67), (0, -86)), "red")),
        under=tuple((line(*q), "line", "rule", 2.5) for q in (((-34, -18), (-27, -18), (-27, -26)), ((34, -20), (26, -20), (26, -12)), ((-36, 14), (-29, 14), (-29, 6)), ((36, 22), (30, 22), (30, 30)), ((-37, 30), (-30, 30), (-30, 24)))),
        ink=ANGRY,
        calm=((curve((-20, 40), (-20, 22), (-12, 14), (0, 12), (12, 14), (20, 22), (20, 40)), "coal"), *((line((x, 14 if abs(x) < 9 else 19), (x, 38)), "line", "card", 3) for x in (-12, -4, 4, 12)), (line((-18, 26), (18, 26)), "line", "card", 3)),
        front=((line((-43, -30), (-43, -56), (-27, -56), (-27, -45), (-9, -45), (-9, -56), (9, -56), (9, -45), (27, -45), (27, -56), (43, -56), (43, -30), (-43, -30)), "grey"),)),
        first="+", hide=.03, wrong=.05, dare=.2, few=.1, peek=.1, dark=.2, sharp=.3, hunts="leader", nervous=.02, immune=True, likes=("devil", "cool")),

    who("jobs", "Cluno Jobs", "Saves every + for when he is losing.", skin(
        "peach", ROUND,
        under=((oval(-36, 4, 5, 7), "peach"), (oval(36, 4, 5, 7), "peach")),
        ink=(line((-21, -11), (-5, -12)), line((21, -11), (5, -12)), curve((-8, 24), (0, 27), (8, 24))),
        calm=((curve((0, 11), (-10, 9), (-22, 20), (-10, 20), (0, 17), (10, 20), (22, 20), (10, 9), (0, 11)), "brown"),),
        front=((line((30, -12), (52, -30), (56, -26), (34, -7), (28, -6), (30, -12)), "green"), (line((49, -28), (53, -23)), "line"),
               (curve((-34, -19), (-33, -42), (-16, -56), (0, -58), (16, -56), (33, -42), (34, -19)) + [(-34, -19)], "gold"),
               (line((-8, -57), (-7, -24)), "line"), (line((8, -57), (7, -24)), "line"),
               (curve((-44, -17), (-30, -25), (0, -28), (30, -25), (44, -17), (26, -15), (0, -18), (-26, -15), (-44, -17)), "gold"))),
        first="not +", temper=True, likes=("cool", "sleep")),
))
