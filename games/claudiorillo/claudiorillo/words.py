"""Words in Spanish and English. 'a/b' means both are accepted. Edit freely: one 'spanish=english' per item."""
import random, unicodedata

EASY = """sol=sun, luna=moon, casa=house, árbol=tree, flor=flower, gato=cat, perro=dog, pez=fish, pájaro=bird, coche/carro=car,
barco=boat/ship, avión=plane/airplane, tren=train, bicicleta/bici=bicycle/bike, pelota/balón=ball, libro=book, mesa=table, silla=chair,
cama=bed, puerta=door, ventana=window, llave=key, reloj=clock/watch, gafas=glasses, sombrero=hat, zapato=shoe, camiseta=t-shirt,
mano=hand, ojo=eye, nariz=nose, boca=mouth, oreja=ear, corazón=heart, estrella=star, nube=cloud, lluvia=rain, montaña=mountain,
playa=beach, manzana=apple, plátano/banana=banana, pizza=pizza, helado=ice cream, huevo=egg, queso=cheese, pan=bread, tarta/pastel=cake,
vaso=glass, taza=cup/mug, cuchara=spoon, tijeras=scissors, lápiz=pencil, globo=balloon, regalo=gift/present, robot=robot, serpiente=snake,
araña=spider, mariposa=butterfly, caracol=snail, pato=duck, vaca=cow, cerdo=pig, ratón=mouse, seta=mushroom, zanahoria=carrot"""
MEDIUM = """faro=lighthouse, castillo=castle, puente=bridge, volcán=volcano, isla=island, desierto=desert, cascada=waterfall, arcoíris=rainbow,
paraguas=umbrella, mochila=backpack, maleta=suitcase, tienda de campaña=tent, linterna=flashlight/torch, brújula=compass, mapa=map, tesoro=treasure,
pirata=pirate, bruja=witch, fantasma=ghost, dragón=dragon, sirena=mermaid, princesa=princess, payaso=clown, astronauta=astronaut, cohete=rocket,
submarino=submarine, helicóptero=helicopter, tractor=tractor, ambulancia=ambulance, semáforo=traffic light, guitarra=guitar, piano=piano,
tambor=drum, trompeta=trumpet, micrófono=microphone, cámara=camera, televisión=television/tv, ordenador/computadora=computer, teléfono=telephone/phone,
nevera/frigorífico=fridge/refrigerator, lavadora=washing machine, ducha=shower, espejo=mirror, escalera=ladder/stairs, martillo=hammer,
elefante=elephant, jirafa=giraffe, canguro=kangaroo, pingüino=penguin, cocodrilo=crocodile, tortuga=turtle/tortoise, pulpo=octopus,
tiburón=shark, ballena=whale, búho=owl, murciélago=bat, erizo=hedgehog, piña=pineapple, sandía=watermelon, hamburguesa=hamburger/burger,
palomitas=popcorn, espagueti=spaghetti, muñeco de nieve=snowman, molino=windmill, cactus=cactus, ancla=anchor, corona=crown, espada=sword"""
HARD = """gravedad=gravity, electricidad=electricity, imán=magnet, telescopio=telescope, microscopio=microscope, laberinto=maze/labyrinth,
eclipse=eclipse, terremoto=earthquake, tornado=tornado, contaminación=pollution, reciclaje=recycling, esqueleto=skeleton, vampiro=vampire,
extraterrestre=alien, máquina del tiempo=time machine, sonámbulo=sleepwalker, pesadilla=nightmare, cumpleaños=birthday, boda=wedding,
vacaciones=holidays/vacation, atasco=traffic jam, ascensor=elevator/lift, paracaídas=parachute, montaña rusa=roller coaster, noria=ferris wheel,
ajedrez=chess, rompecabezas/puzle=puzzle/jigsaw, escondite=hide and seek, siesta=nap, hipo=hiccups, estornudo=sneeze, cosquillas=tickles,
secreto=secret, silencio=silence, amistad=friendship, celos=jealousy, vergüenza=embarrassment/shame, resaca=hangover, dieta=diet,
detective=detective, mago=magician/wizard, bombero=firefighter/fireman, dentista=dentist, peluquero=hairdresser/barber, camarero=waiter,
espantapájaros=scarecrow, buzo=diver, equilibrista=tightrope walker, domador=tamer, funeral=funeral, huelga=strike, examen=exam/test,
satélite=satellite, código de barras=barcode, contraseña=password, videollamada=video call, bola de cristal=crystal ball, hormiguero=anthill,
telaraña=spider web/cobweb, eco=echo, sombra=shadow, marea=tide, avalancha=avalanche, camuflaje=camouflage"""

SENTENCES = {
    "es": ["Un pulpo tocando la batería", "Una abuela haciendo surf", "Un robot enamorado de una tostadora", "Un dinosaurio en el dentista",
           "Una vaca que viaja a la Luna", "Un pingüino vendiendo helados", "Un vampiro tomando el sol", "Dos caracoles echando una carrera",
           "Un fantasma con miedo a la oscuridad", "Un gato dando clase de matemáticas"],
    "en": ["An octopus playing the drums", "A grandma surfing", "A robot in love with a toaster", "A dinosaur at the dentist",
           "A cow travelling to the Moon", "A penguin selling ice cream", "A vampire sunbathing", "Two snails having a race",
           "A ghost afraid of the dark", "A cat teaching maths"]}


def _parse(t):
    return [tuple(s.strip().split("/") for s in item.split("=")) for item in t.replace("\n", " ").split(",")]


LEVELS = [_parse(EASY), _parse(MEDIUM), _parse(HARD)]


def three(used):
    """One easy, one medium and one hard word not used yet in this game."""
    out = []
    for lv in LEVELS:
        free = [w for w in lv if w[0][0] not in used] or lv
        out.append(random.choice(free))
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
