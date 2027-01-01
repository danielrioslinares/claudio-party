# Cluno

A hand-drawn card game for 2 to 32 players, with an endless random deck and allowed cheating.
Python + SDL, called directly (PySDL2 only passes the calls on; pysdl2-dll brings SDL itself).

## Start

On Windows, double-click `Start Cluno.bat`. The first time it installs SDL.
Anywhere else: `python -m pip install -r requirements.txt`, then `python play.py`.
Cluno is one of the games of Claudio Party: `Claudio Party.pyw`, two folders up, starts it too, without installing anything.
Everyone who plays needs the whole Claudio Party folder and Python 3.9 or newer, or just `Cluno.exe`.

## One file to share

Double-click `Build Cluno exe.bat` to make `Cluno.exe`, which runs on 64-bit Windows 10 or 11 without installing anything.
Build it again after changing the code. Everybody at the table needs the same version.

## Playing with friends

**Same Wi-Fi:** one person presses **Host**. The others see that table in the menu and click it.
If it does not appear in a few seconds, press **search harder**: it asks every computer in your network one by one.
On the host's computer, Windows must let Cluno through its firewall. If you once answered no, search for
"Allow an app through Windows Firewall" in the Start menu and tick both boxes for Cluno. Guest Wi-Fi networks often keep computers apart.

**Over the internet:**

1. One person presses **Host** and lets Cluno through the Windows firewall if asked.
2. Cluno asks the router to open the door by itself (UPnP) and closes it again when you leave.
   When the address appears, press **copy** and send it to the others.
3. They paste it in **Join** (Ctrl+V). It is remembered for next time.

Friends only need the address: the port is 47800, the same for all games of Claudio Party. If the router refuses, forward TCP port
47800 to the host's computer in the router's settings, once for all games.
**find my address** then asks api.ipify.org which address the internet sees.
If Cluno says that your provider shares one address (CG-NAT), nobody can come in from outside. The same happens in many
offices and universities. Then use a VPN such as Tailscale and join with the host's VPN address, or run the host on a rented server:
`python play.py --server` (no window needed; the first player to join deals).

If the connection drops, Cluno tries to get back to your seat for 40 seconds. Meanwhile the computer plays for you.
If the host closes, the game ends.
The connection is not encrypted, so only share the address with people you want at the table.

## Rules

- Match the top card by **colour** or by **number/symbol**. Purple cards (star) always match, and you choose the colour.
  On the pile they stay purple, with the chosen colour in the middle.
- If you can't or don't want to play, draw one card, then play or pass.
- `+N`: the next player must take N cards, or answer with another `+` of the same colour or the same number (or a purple `+4`).
  Then the next one faces the sum of them all. Once you take the first card you can no longer answer.
- Whoever takes the cards of a `+` loses their turn. Circle with a line: the next player loses their turn. Arrows: direction changes.
- Cards you must take, also as a punishment, are taken one by one from the deck, or with **Take all**. After 20 seconds the game hands over the rest.
  Punishments don't stop the others, but you can't play until you have taken yours.
- **J**: 2 of 100 cards are a normal number with a J in a jester's cap. When somebody plays one, everybody has to touch it: click it.
  The last one takes 2, also if it is the one who played it, and even if it was their last card. Who has not touched it after 10 seconds counts as last.
- With one card left, the game says **CLUNO!** for you.
- When someone plays their last card, everybody has 10 seconds to accuse them before they win.
- A turn lasts 60 seconds. Then the game draws a card for you and moves on.

## Cheating

| Cheat | How | What others notice |
|---|---|---|
| Peek | Hover over the player on your left or right and click one of their cards | Your eyes look at that player for 2 seconds, nothing else |
| Illegal card | Play a card that does not match | The card stays on the pile, on top of the previous one |
| Hide a card | Drag it off the table and let go. At any time, but never your last one | Your card count drops, nothing else. If one is left, CLUNO! only comes when it is your turn |
| Take too few | Press **That's all!** before you have taken them all, or even without taking any | They can count the cards as you take them |

**Accuse:** press **Cheater!** and click a player, at any time.

- Right: they must take 4, plus one for every card they hid or did not take.
- Wrong: you must take 2.
- If somebody else caught them up to 5 seconds before you, nothing happens to you.

Once the cheater's next turn starts, they got away with it, but every cheat can be called for at least 8 seconds.

When the round is over, everybody sees how often each player cheated, how, and how often they were caught.

## Match settings

The host opens them before dealing and clicks the cards that should not appear: changes of direction, lost turns, each `+`, the purple ones and the J.
They are remembered for your next table. The others see what is banned. The numbers always stay.

## Mouse

Click a card to play it, or drag it onto the table. Let go over your hand to keep it.

## Keys

`1` to `9` faces, `F4` microphone, `F5` voices of the others, `F11` full screen, `Esc` cancel.

## Talking

Your microphone is open as soon as another person sits at the table. Red waves show who is talking. Use headphones, or the others hear themselves.

## Files

- `cluno/rules.py` the rules, alone. All numbers (cards, times, penalties) are at the top.
- `cluno/server.py` the host and the computer players. Only the host knows the hands.
- `cluno/looks.py` the parts of a character.
- `common/net.py`, two folders up, finds tables in your network and opens the router's port. `common/profile.py` keeps who you are, your rounds and your ELO.
- `common/voice.py`, two folders up, is the voice chat.
- `cluno/net.py` the client connection.
- `cluno/draw.py` every drawing and both colour themes. `MOVE` at the top sets how lively the animation is.
- `cluno/geometry.py` filled shapes and thick lines, turned into triangles.
- `cluno/sdl.py` the only file that talks to SDL: window, input, smooth shrinking, text.
- `cluno/app.py` menu, table and mouse.
- `test_cluno.py` tests: `python -m unittest`.

Font: Gochi Hand by Juan Pablo del Peral, SIL Open Font License (`cluno/assets/OFL.txt`).
