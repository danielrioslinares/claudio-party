"""Double-click to open Claudio Party: choose a game and play. The first time it unpacks the Python that the games share."""
import pathlib
import sys

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import start

# Claudio Hero has a Python of its own and made it with this one, so the launcher has to know which one this is
start.start("Claudio Party", HERE, ["-m", "launcher"], start.HOME / "launcher.log", {"CLAUDIO_PYTHON": sys.executable})
