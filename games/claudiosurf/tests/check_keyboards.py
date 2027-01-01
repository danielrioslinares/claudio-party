"""Two players hold the same key on two keyboards: nobody's presses or releases may get lost."""
import pathlib
import sys

sys.path.insert(0, str(next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())))
from beatit.crew import Crew
from beatit.keyboards import Keyboards

A, D, LEFT = (0x1E, 0), (0x20, 0), (0x4B, 2)
k, crew = Keyboards(), Crew()


def hear(device, key, up=False):
    k.heard(device, key[0], key[1] | up)
    for e in k.take():
        crew.join(e) or crew.steer(e, 400)


for device in (71, 72):                                    # both join with A, one also with the arrows
    hear(device, A), hear(device, A, True)
hear(72, LEFT), hear(72, LEFT, True)
one, two, three = crew.seats
start = one.column, two.column
hear(71, A), hear(72, A), hear(72, A)                      # both hold A; keyboard 72 also repeats by itself
assert (one.column, two.column) == (start[0] - 1, start[1] - 1), "a press got lost or counted twice"
hear(71, A, True)
assert one._held == 0 and two._held == -1, "one player's release changed the other one"
hear(72, A, True)
assert two._held == 0, "a release got lost"
hear(72, D)
assert two.column == start[1] and three.column == 1 and one.column == start[0] - 1
print("Two keyboards, the same key held on both: every press and release arrives")
