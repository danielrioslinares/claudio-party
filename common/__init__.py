"""The code that several games share. See NOTES.md in the folder above.

files    saving without losing anything, and where a game keeps its things
net      finding games in the same network, opening the router, one JSON message per line
listen   drum hits, notes and the beat in a recording (needs NumPy and ONNX Runtime)
voice    talking to each other while playing (SDL3 for the sound, opus.dll packs the voice)
sdl3     finds SDL3 and links its functions
start    the Python for Windows that all games use, packed in runtime/

A game finds this folder through three lines in its own __init__.py. Adding something here is fine. Whoever changes something
that is here runs the tests of every game that uses it: python tests/check_common.py, and the list in NOTES.md.
"""
