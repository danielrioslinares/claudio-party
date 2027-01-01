"""A pretend 60 Hz screen: how old is the mouse position when the picture goes out, and does any picture come late?"""
import pathlib
import random
import sys
import time

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())
sys.path.insert(0, str(ROOT))
from beatit.pace import Pace


class Late:
    """The same loop without waiting."""
    def wait(self): ...
    def ready(self): ...
    def shown(self): ...


def run(pace, hertz, seconds=8.0):
    period, start, ages, late, previous = 1 / hertz, time.perf_counter(), [], 0, None
    random.seed(1)
    while time.perf_counter() - start < seconds:
        pace.wait()
        read = time.perf_counter()                                # the mice are read here
        busy = read + random.choice([0.002, 0.0025, 0.003, 0.003, 0.004, 0.0055])
        while time.perf_counter() < busy:                         # drawing
            pass
        pace.ready()
        tick = int((time.perf_counter() - start) / period) + 1    # the screen takes the picture at its next beat
        time.sleep(max(0.0, start + tick * period - time.perf_counter()))
        pace.shown()
        ages.append(start + tick * period - read)
        late += previous is not None and tick > previous + 1
        previous = tick
    ages = sorted(ages[60:])
    return 1000 * ages[len(ages) // 2], late, len(ages)


for hertz in (60, 144):
    before, now = run(Late(), hertz), run(Pace(hertz), hertz)
    print(f"{hertz} Hz: the mouse position is {now[0]:.1f} ms old when shown (was {before[0]:.1f}); late pictures {now[1]} of {now[2]} (was {before[1]})")
