"""The window of Claudio Party where you sign in and choose a game.

games.py    the games it finds, one game.json in each folder of games/, and how they start
window.py   the games, as slanted panels, and the yellow bar
door.py     who plays, making a profile, joining a friend
stats.py    the statistics of a profile
news.py     asks GitHub whether there is a newer version, and offers it
page.py     buttons, text and keys, which those pages share. photo.py: pictures of people

It runs with the Python that the games share (common/start.py) and draws with pygame-ce. Every game stays a program of its own:
they use different versions of SDL, and ClaudioWars another engine, which cannot live in one process.
"""
VERSION = "0.3"                                  # of Claudio Party as a whole: the release tool reads it here. Each game has its own
