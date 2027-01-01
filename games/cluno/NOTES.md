# Cluno: notes

Read `NOTES.md` two folders up first. Written on 29 December 2026 from reading the code, not from the chat where the game was made. Correct it where it is wrong.

- Hand-drawn card game for 2 to 32 players, with allowed cheating. Rules and files are in `README.md`. Style proposal: https://claude.ai/artifact/H8pe3gkWZPrjPAguvxGABu
- It moved from pygame-ce to PySDL2 on 29 December 2026. The pygame version was not copied here; it is in `backup pygame version` in the old folder.
- Brought over on 1 January 2027: Daniel's version with protocol 3 (`auto.py` finds tables and opens the router, `looks.py` makes characters of nine parts, stacking, hiding cards by dragging, accusing at any time). It stood on `common/net.py` from then on.
- Protocol 4 (1 January 2027): the common port and addresses, profiles, and matches with numbers for each player (`rules.py`, `count`; `server.py`, `finish`). `auto.py` is gone, `common/net.py` does all of it.
- The launcher starts it with the shared Python. `Start Cluno.bat` starts it alone. Settings are in `.cluno.json` in the user's folder.
- `python play.py --server` hosts without a window. One JSON message per line over TCP. Not encrypted.
- `python -m unittest` runs the tests. All 45 pass on Linux. `Window.test_as_host` plays at random against the clock and failed now and then on a busy PC, also before `common/`.
- The reaction `giggle` (1 January 2027), at Daniel's request and after his own drawing: eyes looking up, a wide smile, a round hand over the middle of it. It took the place, and key `7`, of the one with the monocle (`suspicious`). My choice: pink. A new reaction needs a name in `EMOTES` (`server.py`) and a face in `emote_shapes` (`draw.py`); the nine keys and places are full.
- 0.6, protocol 5 (1 January 2027): talking while playing, see `NOTES.md` two folders up. Message `voice` in `server.py`, `App.speakers` draws the waves and the two switches. Computer players don't count as somebody to talk to.
- 0.7, protocol 6 (1 January 2027), decided by Daniel:
  - Peeking is only seen in the eyes. The host no longer says which card was looked at, not even to the victim.
  - "Take all" next to taking one by one. The reminder that cards can be hidden is gone. "That's all!" says that it is cheating only when the mouse is on it.
  - CLUNO! is automatic (`Game.announce`). My choice: whoever hides their second-to-last card is announced when their turn comes, because at once would give the cheat away.
  - How often everybody cheated, at the end of the round (`CHEATS` in `rules.py`, `did` in the view only when the phase is `over`, `App.results`). The numbers also go into the profiles.
  - Match settings: the host bans kinds of cards (`CHANCES` in `rules.py` has them all with their chances, message `ban`, only between rounds). What is banned becomes numbers.
  - The J: a number card with `"j": True`, 2%. My reading of "any color and any number": it has one of each and is matched like any other, it is not wild. Whoever played it has to touch it too.
- How the race for the J works: phase `touch`, `Game.race`. Everything else waits, except taking cards you owe and accusing. Each PC measures its own time and the host believes it within `LAG` (0.5 s), so a slow connection does not lose every time. Once only one is left, they get those 0.5 s and then it is over. Computer players need 0.8 to 2.2 s (`bot_touch`), a guess: nobody has compared it with real people yet.
