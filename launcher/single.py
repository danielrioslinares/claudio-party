"""The .exe of one game: it starts at once, without the launcher. The profile and the hours are the same as in Claudio Party."""
import time

from common import profile, start
from .games import Hours


def play(game):
    hours = Hours()
    game.play(profile.current())
    while game.state:
        time.sleep(0.2)
        before, news = game.state, game.look()
        hours.look([game])
        if before == "playing" and news:
            hours.ended(game, [game])
        if news == "failed":
            start.complain(game.name, "{} could not start.\n\n{}".format(game.name, game.problem))
