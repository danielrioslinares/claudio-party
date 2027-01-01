"""What a character is made of. Only names and numbers; the drawings are in draw.py.

A look is a list with one number per part, in this order. It travels as is between players."""
import random

PARTS = (("head", 5), ("skin", 9), ("eyes", 8), ("mouth", 8), ("hair", 11), ("hair colour", 10),
         ("hat", 13), ("hat colour", 10), ("extra", 9))


def random_look(rng=random):
    look = [rng.randrange(n) for _, n in PARTS]
    if rng.random() < .4:
        look[6] = 0                       # not everybody wears a hat
    if rng.random() < .4:
        look[8] = 0
    return look


def clean_look(look):
    """Whatever arrives from outside becomes a valid look."""
    if not isinstance(look, list) or len(look) != len(PARTS) or not all(type(v) is int for v in look):
        return random_look()
    return [v % n for v, (_, n) in zip(look, PARTS)]
