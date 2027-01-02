# Cluno

A hand-drawn card game for 2 to 8 players, with an endless random deck and allowed cheating.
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
- Whoever takes the cards of a `+` can then play a card, or pass. Circle with a line: the next player loses their turn. Arrows: direction changes.
- Cards you must take, also as a punishment, are taken one by one from the deck, or with **Take all**. After 20 seconds the game hands over the rest.
  Punishments don't stop the others, but you can't play until you have taken yours.
- **J**: 2 of 100 cards are a normal number with a J in a jester's cap. When somebody plays one, everybody has to touch it: click it.
  The last one takes 2, also if it is the one who played it, and even if it was their last card. Who has not touched it after 10 seconds counts as last.
- **Lights out**: 2 of 100 cards are a normal number with a moon. They turn off the lights for two seconds: you only see your own cards.
  Nobody sees who peeks or hides a card then. If cheating is not allowed, this card does not appear.
- A hand holds at most 24 cards. With a full hand you take no more, whatever the reason. The host can choose another number.
- With one card left, the game says **CLUNO!** for you.
- When someone plays their last card, everybody has 10 seconds to accuse them before they win.
- A turn lasts 60 seconds. Then the game draws a card for you and moves on. The host can choose another time.
- Anybody can play a card at any moment, but out of turn it is cheating. The game goes on from whoever played it.
  Your last card has to wait for your turn.

## A match

Several rounds make a match. In each, the first four get 5, 3, 2 and 1 points, but whoever is last gets nothing. Equal hands get equal points.
Whoever reaches 15 points first wins the match. If two are level at the top, there is one more round.
At the end you see the first three, and who was the best liar, the worst one, the most paranoid, the best detective, the unluckiest and so on.
The host can choose another number of points, or single rounds. If you lose the connection between two rounds, your points wait for you.

## Computer players

There are 31, and everybody has a face, a name and a character. Some cheat a lot, some never do, some accuse everybody.
Hover over them before a round, or over their name after it, to read what they are like.
Accusing **Cluno Gates** costs him nothing: he shows his teeth and goes on. **Cluno Jobs** saves his `+` cards until he has more cards than anybody else. Then he gets red and plays them all.

## Cheating

| Cheat | How | What others notice |
|---|---|---|
| Peek | Hover over the cards of the player on your left or right and click. You only see the card that is closest to you | Your eyes look at that player for 2 seconds, nothing else |
| Illegal card | Play a card that does not match | The card stays on the pile, on top of the previous one |
| Play out of turn | Drag a card onto the table. A click is not enough, so nobody does it by accident. Not with your last card, nor while you owe cards, nor in the race for a J | The card is on the pile, and the next one is the player after you. Whoever was attacked with a `+` still takes those cards, but can't pass them on |
| Hide a card | Drag it off the table and let go. At any time, but never your last one | Your card count drops, nothing else. If one is left, CLUNO! only comes when it is your turn |
| Take too few | Press **That's all!** before you have taken them all, or even without taking any | They can count the cards as you take them |

**Accuse:** press **Cheater!** and click a player, at any time.

- Right: they must take 4, plus one for every card they hid, did not take, or played out of turn.
  Whatever they did while their hand was full costs them nothing.
- Wrong: you must take 2.
- If somebody else caught them up to 5 seconds before you, nothing happens to you.

Once the cheater's next turn starts, they got away with it, but every cheat can be called for at least 8 seconds.

When the round is over, everybody sees how often each player cheated, how, how often they were caught, and how often they accused somebody innocent.

## Match settings

The host opens them before dealing and clicks the cards that should not appear: changes of direction, lost turns, each `+`, the purple ones, the J and lights out.
The numbers always stay. Below are:

- how many computer players sit at the table. The buttons **add computer** and **remove one** outside the settings do the same
- the most cards that a hand can hold: 10 to 60, or no limit
- the seconds for a turn: 10 to 180. Who has to take cards has the same time, but at most 20 seconds
- the points that win the match: 10 to 100, or **one round**
- whether cheating is allowed. If not, cards that don't match can't be played, nobody can peek, hide cards, play out of turn or take too few,
  and the last card wins at once

All of it except the computer players is remembered for your next table, and the others see what you have chosen.

## Sounds

A card is played or taken, an accusation is right or wrong, your turn, one tick for each of your last ten seconds (in a short turn for its second half),
a J appears, a hand lands on it, the lights go out and on again, CLUNO!, and the end of the round. Cheating is silent. `F6` or the loudspeaker turns them off.

## Mouse

Click a card to play it, or drag it onto the table. Let go over your hand to keep it.

## Keys

`1` to `9` faces, `F4` microphone, `F5` voices of the others, `F6` sounds, `F7` the clicks of your mouse, `F11` full screen, `Esc` cancel.

## Talking

Your microphone is open as soon as another person sits at the table. Red waves show who is talking. Use headphones, or the others hear themselves.

The clicks of your mouse would tell everybody that you are cheating, so they are taken out of what the others hear. In the middle of a word
a click can still be heard a little. If your voice sounds strange, turn that off with `F7` or the button **my mouse clicks**.

## Files

- `cluno/rules.py` the rules, alone. All numbers (cards, times, penalties) are at the top.
- `cluno/server.py` the host and the computer players. Only the host knows the hands.
- `cluno/cast.py` the 31 computer players, of which up to 7 sit at the table: names, characters and drawings. `cluno/looks.py` the parts that people make theirs of.
- `common/net.py`, two folders up, finds tables in your network and opens the router's port. `common/profile.py` keeps who you are, your rounds and your ELO.
- `common/voice.py`, two folders up, is the voice chat.
- `cluno/net.py` the client connection.
- `cluno/draw.py` every drawing and both colour themes. `MOVE` at the top sets how lively the animation is.
- `cluno/sound.py` the sounds, computed when the game starts. `LOUD` at the top is how loud they are.
- `cluno/shapes.py` lines, curves and ovals. `cluno/geometry.py` filled shapes and thick lines, turned into triangles.
- `cluno/sdl.py` the only file that talks to SDL: window, input, smooth shrinking, text.
- `cluno/app.py` menu, table and mouse.
- `test_cluno.py` tests: `python -m unittest`.

Font: Gochi Hand by Juan Pablo del Peral, SIL Open Font License (`cluno/assets/OFL.txt`).
