"""The words, sentences and questions. They are not here but in text files that anybody can extend:

palabras/*.txt         one file is one set of words, which the host picks in the room. How to write them: see 1-general.txt
frases/frases.txt      strange sentences that the game gives to draw
frases/preguntas.txt   questions for the mode "Whose is it?"

Only the host's files count: the words travel from there. New words are there as soon as a new room opens.
"""
import functools, pathlib, random, sys, unicodedata

HERE = pathlib.Path(__file__).resolve().parent
BESIDE = [pathlib.Path(sys.executable).parent] if getattr(sys, "frozen", False) else []        # Claudiorillo.exe also reads a folder "palabras" next to it


def _lines(path):
    """The lines of a text file, however Windows saved it."""
    raw = path.read_bytes()
    for how in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw.decode(how)
            break
        except UnicodeDecodeError:
            continue
    return [l.strip() for l in text.splitlines() if l.strip() and not l.lstrip().startswith("#")]


def _pair(text):
    """"gato = cat" -> ("gato", "cat"). Without = both are the same."""
    a, _, b = text.partition("=")
    return a.strip(), b.strip() or a.strip()


def _options(text):
    return [s.strip() for s in text.split("/") if s.strip()]


def read(path):
    """One set: its name in both languages, and its words as (Spanish answers, English answers, hint, kind, level 0 to 2)."""
    name, kind, words = None, ("", ""), []
    for line in _lines(path):
        if line.startswith("["):
            kind = _pair(line.strip("[] "))
        elif name is None and line.lower().startswith(("nombre:", "name:")):
            name = _pair(line.partition(":")[2])
        else:
            level = min(2, len(line) - len(line.lstrip("*")))
            left, _, rest = line.lstrip("* ").partition("=")
            word, _, note = left.partition(":")
            english, _, note2 = rest.partition(":")
            es = _options(word)
            if es:
                words.append((es, _options(english) or es, (note or note2).strip()[:90], kind, level))
    return dict(es=(name or ("",))[0] or path.stem, en=(name or ("", ""))[1] or path.stem, words=words)


@functools.lru_cache(1)
def sets():
    """{name of the file: set}, in the order of the names. A set without words does not count."""
    out = {}
    for path in sorted((p for d in [HERE, *BESIDE] for p in (d / "palabras").glob("*.txt")), key=lambda p: p.name):
        try:
            s = read(path)
        except OSError:
            continue
        if s["words"]:
            out[path.stem] = s
    return out


@functools.lru_cache(4)
def pairs(name):
    """Sentences or questions as (Spanish, English)."""
    return [_pair(l) for l in _lines(HERE / "frases" / (name + ".txt"))]


def chosen(ids):
    return [sets()[i] for i in ids if i in sets()] or list(sets().values())[:1]


def _free(words, used):
    return [w for w in words if w[0][0] not in used]


def three(ids, used):
    """One easy, one medium and one hard word not used yet in this game. Every set gets its turn, however many words it has."""
    out, mine = [], chosen(ids)
    for level in range(3):
        for s in random.sample(mine, len(mine)) * 2:
            pool = [w for w in s["words"] if w not in out]
            free = _free([w for w in pool if w[4] == level], used) or _free(pool, used)
            if free:
                break
        out.append(random.choice(free or pool or s["words"]))
    return out


def one(ids, used, hardest=1):
    """A word for everybody, easy or medium."""
    pool = [w for w in random.choice(chosen(ids))["words"] if w[4] <= hardest]
    return random.choice(_free(pool, used) or pool or chosen(ids)[0]["words"])


def some(name, n, used):
    """n sentences or questions that have not come up yet, and remembers them."""
    free = [p for p in pairs(name) if p not in used]
    if len(free) < n:
        used.clear()
        free = pairs(name)
    out = random.sample(free, min(n, len(free)))
    used.update(out)
    return out


def norm(s):
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c if c.isalnum() else " " for c in s if not unicodedata.combining(c))
    w = s.split()
    if len(w) > 1 and w[0] in ("el", "la", "los", "las", "un", "una", "the", "a", "an"):
        w = w[1:]
    return "".join(w)


def near(a, b):
    """True when a and b differ by one letter."""
    if a == b or abs(len(a) - len(b)) > 1 or len(b) < 4:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return a[i + 1:] == b[i + 1:] or a[i:] == b[i + 1:] or a[i + 1:] == b[i:]


def right(text, word):
    """Is this the word, in either language?"""
    return norm(text) in {norm(x) for lang in word[:2] for x in lang}


def almost(text, word):
    return any(near(norm(text), norm(x)) for lang in word[:2] for x in lang)
