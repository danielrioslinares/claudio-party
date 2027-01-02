"""Interface texts: Spanish | English."""
LANG = "es"
T = {k: (a.strip(), b.strip()) for k, a, b in (l.split("|") for l in """
tag|Dibuja, adivina y ríete con tus amigos|Draw, guess and laugh with your friends
create|Crear sala|Create room
createsub|Tus amigos solo necesitan tu dirección: la verás en la sala|Friends only need your address: you see it in the room
roomname|Nombre de la sala|Room name
port|Puerto|Port
mode|Modo|Mode
guess|Dibuja y adivina|Draw and guess
broken|Frase rota|Broken sentence
from2|Desde 2 jugadores|From 2 players
from3|Desde 3 jugadores|From 3 players
password|Contraseña|Password
optional|Opcional|Optional
joinroom|Unirse a una sala|Join a room
ip|Dirección del anfitrión|Address of the host
join|Unirse|Join
lan|Salas en tu red|Rooms on your network
nolan|Buscando salas en tu red...|Looking for rooms on your network...
you|Tu jugador|Your player
nick|Apodo|Nickname
nickph|Escribe tu apodo|Type your nickname
stats|Mis estadísticas|My statistics
freedraw|Dibujar sin partida|Draw without a game
roomof|La sala de|Room of
connecting|Conectando...|Connecting...
cancel|Cancelar|Cancel
back|Volver|Back
leave|Salir|Leave
e_unreachable|No se puede conectar. Revisa la dirección y que la sala esté abierta.|Cannot connect. Check the address and that the room is open.
e_lost|Se ha perdido la conexión con la sala.|The connection to the room was lost.
e_full|La sala está llena.|The room is full.
e_password|Contraseña incorrecta.|Wrong password.
e_version|Tu versión del juego no coincide con la de la sala.|Your game version does not match the room's.
e_bad|La sala ha rechazado la conexión.|The room refused the connection.
e_port|No se puede abrir el puerto 47800 en este ordenador.|Port 47800 cannot be opened on this computer.
e_nick|Escribe primero tu apodo.|Type your nickname first.
e_ip|Escribe la dirección IP de la sala.|Type the room's IP address.
v_on|Micrófono encendido (F4)|Microphone on (F4)
v_off|Micrófono apagado (F4)|Microphone off (F4)
v_none|No hay micrófono, o Windows no deja usarlo|No microphone, or Windows does not allow it
v_sound1|Oyes a los demás (F5)|You hear the others (F5)
v_sound0|No oyes a los demás (F5)|You do not hear the others (F5)
reconnect|Conexión perdida. Reconectando...|Connection lost. Reconnecting...
players|Jugadores|Players
host|anfitrión|host
rounds|Rondas|Rounds
drawtime|Tiempo de dibujo|Drawing time
start|Empezar|Start
need|Faltan jugadores: mínimo|More players needed: at least
waithost|Esperando a que empiece el anfitrión|Waiting for the host to start
share|Comparte esta dirección|Share this address
sharelan|En la misma red (LAN)|On the same network (LAN)
sharenet|Por internet|Over the internet
copy|Copiar|Copy
copied|Copiado|Copied
openport|Abrir el puerto en el router|Open the port on the router
r_idle|Los amigos de fuera necesitan que tu router deje pasar el puerto.|Friends outside need your router to let the port through.
r_asking|Preguntando al router...|Asking the router...
r_open|Puerto abierto. Comparte esta dirección con amigos de fuera.|Port open. Share this address with friends outside.
r_shared|Tu operador comparte la IP (CG-NAT) y no se puede abrir. Usad Tailscale: ver LEEME.|Your provider shares the IP (CG-NAT), so it cannot be opened. Use Tailscale: see LEEME.
r_no|El router no lo permite. Abre a mano el puerto TCP 47800: ver LEEME.|The router does not allow it. Open TCP port 47800 by hand: see LEEME.
board|Clasificación de la sala|Room leaderboard
boardb|Clasificación|Leaderboard
close|Cerrar|Close
noboard|Aquí saldrán las victorias|Wins will appear here
wins|victorias|wins
turn|Turno|Turn
of|de|of
choose|Elige qué dibujar|Choose what to draw
easy|Fácil|Easy
medium|Media|Medium
hard|Difícil|Hard
choosing|está eligiendo palabra|is choosing a word
draw|Dibuja|Draw
draws|dibuja|draws
guessit|Adivina|Guess
answers|Respuestas|Guesses
typeguess|Escribe tu respuesta|Type your guess
chatoff|Estás dibujando: chat cerrado|You are drawing: chat closed
solvedchat|¡Acertaste! Habla con quien ya lo sabe|You got it! Chat with those who know
theword|La palabra era|The word was
c_ok|ha acertado|got it
c_near|¡Casi! Una letra de diferencia|Almost! One letter off
c_join|ha entrado|joined
c_leave|ha salido|left
round|Ronda|Round
write|Escribe una frase|Write a sentence
writesub|Otra persona la dibujará. Cuanto más rara, mejor.|Someone else will draw it. The stranger, the better.
writeph|Un pulpo tocando la batería|An octopus playing the drums
done|Listo|Done
edit|Cambiar|Change
waiting|Esperando a los demás|Waiting for the others
whofirst|Antes de dibujar, di quién la escribió|Before you draw, say who wrote it
whosub|Luego puedes cambiar de idea en el panel de la derecha.|You can change your mind later, in the panel on the right.
whowrote|¿Quién la escribió?|Who wrote it?
describe|¿Qué frase dibujaron?|What sentence was this?
describeph|Escribe la frase que ves aquí|Type the sentence you see here
story|Historia|Story
someonewrote|Alguien escribió|Someone wrote
wrote|escribió|wrote
drawingby|Dibujo de|Drawing by
thinks|cree que fue|thinks it was
noguess|no eligió a nadie|chose nobody
right|¡Correcto! +50|Correct! +50
wrong|Fallo|Wrong
described|describió|described
nodesc|(sin palabras)|(speechless)
survive|¿Cuánto sentido conserva?|How much meaning is left?
scale|1 = nada, 5 = todo|1 = none, 5 = all
meaning|Sentido conservado|Meaning kept
each|para dibujante y narrador|for artist and describer
novotes|Nadie ha votado|Nobody voted
listen|Escucha...|Listen...
h_wand|Clic en un color para seleccionarlo|Click a colour to select it
m_new|Selección nueva|New selection
m_add|Sumar a la selección (Mayús)|Add to the selection (Shift)
m_sub|Quitar de la selección (Ctrl)|Subtract from the selection (Ctrl)
m_copy|Copiar|Copy
m_straight|Recto|Regular
star|Dar estrella|Give a star
starred|Con estrella|Starred
votes|Votos|Votes
cantvote|Esta vez votan los demás|The others vote this time
next|Siguiente|Next
watching|Esta ronda miras. Entrarás en la próxima.|You are watching this round. You will join the next one.
over|Fin de la partida|Game over
winner|Ha ganado|Winner:
tie|Empate|Tie
duo|Puntuación en pareja|Score as a pair
again|Otra partida|Play again
tolobby|Volver a la sala|Back to the room
points|puntos|points
savepng|Guardar PNG|Save PNG
saved|Guardado en|Saved in
size|Tamaño|Size
opacity|Opacidad|Opacity
smooth|Suavizado|Smoothing
tol|Tolerancia|Tolerance
symm|Simetría|Symmetry
y_none|Ninguna|None
y_v|Vertical|Vertical
y_h|Horizontal|Horizontal
y_4|Cuatro|Four
y_6|Girar x6|Rotate x6
fillmode|Relleno|Fill
layers|Capas|Layers
layer|Capa|Layer
base|Fondo|Background
undo|Deshacer|Undo
redo|Rehacer|Redo
wipe|Borrar todo|Clear all
morecolor|+ Color|+ Colour
usecolor|Usar|Use
recolor|Cambiar color|Change colour
delsel|Vaciar|Clear
invert|Invertir|Invert
unsel|Quitar selección|Deselect
h_rep|Clic: todo lo de ese color pasa al color actual|Click: everything in that colour becomes the current one
h_poly|Clic en cada punto. Doble clic o Intro para cerrar|Click each point. Double click or Enter to close
h_curve|Arrastra una línea y luego dóblala con otro clic|Drag a line, then bend it with another click
h_move|Arrastra para mover|Drag to move
h_text|Clic en el dibujo y escribe|Click on the drawing and type
t_pencil|Lápiz (P)|Pencil (P)
t_brush|Pincel (B)|Brush (B)
t_marker|Rotulador (M)|Marker (M)
t_spray|Espray (A)|Spray (A)
t_calli|Pluma caligráfica (K)|Calligraphy pen (K)
t_high|Subrayador (H)|Highlighter (H)
t_eraser|Goma (E)|Eraser (E)
t_fill|Relleno (F)|Fill (F)
t_grad|Degradado (G)|Gradient (G)
t_pick|Cuentagotas (I)|Colour picker (I)
t_line|Línea (L)|Line (L)
t_curve|Curva (C)|Curve (C)
t_rect|Rectángulo (R)|Rectangle (R)
t_ell|Elipse (O)|Ellipse (O)
t_poly|Polígono (Y)|Polygon (Y)
t_star|Estrella (S)|Star (S)
t_select|Seleccionar rectángulo (Q)|Select rectangle (Q)
t_lasso|Lazo (J)|Lasso (J)
t_wand|Varita mágica: zona de un color (W)|Magic wand: one area of a colour (W)
t_color|Seleccionar todo lo de un color (U)|Select everything of one colour (U)
t_rep|Cambiar un color por otro (X)|Swap one colour for another (X)
t_move|Mover (V)|Move (V)
t_stamp|Sellos (N)|Stamps (N)
t_text|Texto (T)|Text (T)
s_games|Partidas|Games
s_wins|Victorias|Wins
s_streak|Mejor racha|Best streak
s_duo|Récord en pareja|Best pair score
s_guess|Palabras acertadas|Words guessed
s_avg|Tiempo medio|Average time
s_best|Más rápida|Fastest
s_draw|Tus dibujos se adivinan|Your drawings get guessed
s_auth|Autores acertados|Authors guessed
s_mean|El sentido sobrevive contigo|Meaning survives with you
s_stars|Estrellas|Stars
s_general|En general|Overall
s_after|desde 10 intentos|after 10 tries
sound|Sonidos|Sounds
voice|Voz|Voice
photocopy|Fotocopia|Photocopy
monster|Monstruo|Monster
fake|Título falso|Fake title
whose|¿De quién es?|Whose is it?
mole|El topo|The mole
cartoon|Dibujos animados|Cartoon
tale|Cuento|Tale
hands|A varias manos|Many hands
medley|Popurrí|Medley
d_guess|Uno dibuja una palabra y los demás la escriben en el chat. Cuanto antes aciertes, más puntos. Con pocos aciertos, quien dibuja también gana pocos.|One person draws a word and the others type it in the chat. The sooner you get it, the more points. The artist earns with your right guesses.
d_broken|Escribes una frase, otra persona la dibuja y una tercera adivina qué decía. Al final se ve lo que ha quedado de ella.|You write a sentence, somebody draws it and a third person guesses what it said. At the end you see what is left of it.
d_photocopy|Dibujas una frase del juego. Después ves cada dibujo 8 segundos y lo copias de memoria. ¿Quién rompe la cadena?|You draw a sentence of the game. Then you see each drawing for 8 seconds and copy it from memory. Who breaks the chain?
d_monster|Dibujas una cabeza, un cuerpo o unas piernas sin ver el resto. Luego votáis las mejores partes, y con ellas sale el campeón.|You draw a head, a body or legs without seeing the rest. Then you vote for the best parts, and together they make the champion.
d_fake|Cada dibujo tiene un título verdadero. Inventa uno falso que engañe a los demás, y no te dejes engañar.|Every drawing has a real title. Invent a false one that fools the others, and do not let them fool you.
d_whose|Todos dibujáis la respuesta a la misma pregunta. Después hay que adivinar de quién es cada dibujo.|Everybody draws an answer to the same question. Then you guess who drew what.
d_mole|Dibujáis juntos una palabra, un trazo cada uno. Pero uno de vosotros, el topo, no sabe qué palabra es. Descubridlo.|You draw a word together, one stroke each. But one of you, the mole, does not know the word. Find out who.
d_cartoon|Dibujas el siguiente fotograma de la animación de otra persona. Al final se ven todas, y se guardan como GIF. Sin puntos.|You draw the next frame of somebody else's animation. At the end you watch them all, and save them as a GIF. No points.
d_tale|Sigues un cuento del que solo ves la última frase. Al final la voz lee los cuentos junto a su portada. Sin puntos.|You go on with a story and only see its last sentence. At the end the voice reads the stories beside their cover. No points.
d_hands|Cada dibujo pasa de mano en mano y todos añaden algo. Sin puntos.|Every drawing goes from hand to hand and everybody adds something. No points.
d_medley|Cada ronda es otro modo al azar, de los que tienen puntos. El mejor de cada ronda gana 100 puntos, y los demás su parte.|Every round is another mode at random, of those with points. The best of each round gets 100 points, and the others their share.
inroom|El modo de juego se elige dentro de la sala, cuando ya estéis todos.|You pick the mode inside the room, when everybody is there.
minutes|min por ronda|min a round
needs|desde|from
needs2|jugadores|players
friendstype|Tus amigos escriben|Your friends type
connection|Conexión|Connection
twist|Giro|Twist
w_none|Ninguno|None
w_blind|A ciegas|Blind
w_line|De un trazo|One line
w_three|3 colores|3 colours
w_mirror|Espejo|Mirror
w_surprise|Sorpresa|Surprise
x_none|Se dibuja como siempre|You draw as always
x_blind|No ves lo que dibujas|You cannot see what you draw
x_line|Un solo trazo, sin levantar el lápiz|One stroke, without lifting the pen
x_three|Solo tienes tres colores, al azar|You only have three colours, at random
x_mirror|El lápiz va a la izquierda cuando tu mano va a la derecha|The pen goes left when your hand goes right
x_surprise|Un giro distinto cada vez|A different twist every time
t_line1|¡De un trazo!|One line!
sets|Palabras (puedes mezclar)|Words (you can mix)
nwords|palabras|words
links|Personas por frase|People per sentence
frames|Fotogramas|Frames
still|Fondo fijo|Fixed background
alone|Cada uno el suyo|Everybody their own
startwith|Se empieza con|You start with
q_question|Pregunta|Question
q_scribble|Garabato|Scribble
q_free|Tema libre|Free theme
gap|Desaparece un trozo|A piece disappears
yes|Sí|Yes
no|No|No
coming|Ahora toca|Now comes
k_gift|Dibuja|Draw
k_cover|Dibuja la portada de este cuento|Draw the cover of this story
k_scene|Dibuja el fondo, que no cambiará|Draw the background, which will stay
k_frame|Dibuja el primer fotograma|Draw the first frame
k_next|Dibuja el fotograma siguiente|Draw the next frame
k_look|¡Memorízalo!|Memorise it!
k_copy|Cópialo de memoria|Copy it from memory
k_part0|Dibuja la cabeza|Draw the head
k_part1|Dibuja el cuerpo|Draw the body
k_part2|Dibuja las piernas|Draw the legs
i_part0|El cuello va entre las dos marcas rojas de abajo.|The neck goes between the two red marks at the bottom.
i_part1|Sigue el cuello que asoma arriba. Las caderas van entre las marcas de abajo.|Go on from the neck at the top. The hips go between the marks at the bottom.
i_part2|Sigue el cuerpo que asoma arriba.|Go on from the body at the top.
i_copy|Solo queda lo que recuerdes.|All you have is what you remember.
i_next|En gris, el último fotograma. Solo te sirve de guía.|The last frame is grey. It is only a guide.
i_frame|Otra persona seguirá tu animación.|Somebody else will go on with your animation.
i_frame1|La animación es toda tuya.|The animation is all yours.
i_scene|Lo que se mueve lo dibujaréis encima.|What moves will be drawn on top.
i_gift|Otra persona verá tu dibujo unos segundos y lo copiará.|Somebody will see your drawing for a few seconds and copy it.
i_add0|Empieza tú. Otros seguirán tu dibujo.|You begin. Others will go on with your drawing.
i_add|Añade algo al dibujo de los demás.|Add something to the drawing of the others.
i_gone|¡Ha desaparecido un trozo! Repáralo como puedas.|A piece has disappeared! Repair it as you can.
i_sketch_question|Nadie sabrá de quién es hasta el final.|Nobody will know whose it is until the end.
i_sketch_scribble|Convierte el garabato en algo.|Turn the scribble into something.
i_sketch_free|Dibuja lo que quieras, sin prisa. Se sigue cuando todos estéis listos.|Draw what you like, without a hurry. It goes on when everybody is done.
i_sketch_gift|Los demás inventarán títulos falsos para tu dibujo.|The others will invent false titles for your drawing.
freetheme|Tema libre|Free theme
thescribble|¿Qué será este garabato?|What will this scribble be?
copyframe|Empezar con una copia|Start from a copy
frame|Fotograma|Frame
goon|Seguir ya|Go on now
t_begin|Empieza un cuento|Start a story
t_beginsub|Otra persona seguirá, y solo verá tu frase.|Somebody else goes on, and will only see your sentence.
t_beginph|Un caracol quería ganar una carrera.|A snail wanted to win a race.
t_go|¿Y qué pasó después?|And what happened then?
t_gosub|Del cuento solo ves la última frase.|You only see the last sentence of the story.
t_goph|Así que compró las zapatillas más rápidas.|So he bought the fastest shoes.
t_name|¿Cómo se llama esta criatura?|What is the name of this creature?
t_nameph|Capitán Muslito|Captain Drumstick
chain|Cadena|Chain
gameasked|El juego pedía|The game asked for
whobroke|¿Quién ha roto la cadena?|Who broke the chain?
whobrokesub|Cada voto en contra quita puntos.|Every vote against you costs points.
nobody|Nadie|Nobody
votesof|votos|votes
monstername|Os presento a...|Meet...
namedby|Nombre puesto por|Named by
bestsub|Elige la mejor cabeza, el mejor cuerpo y las mejores piernas. Los tuyos no.|Pick the best head, the best body and the best legs. Not your own.
best0|Mejor cabeza|Best head
best1|Mejor cuerpo|Best body
best2|Mejores piernas|Best legs
yours|tuyo|yours
champion|El campeón|The champion
picked|elegidos|picked
film|Animación|Cartoon
byframe|Fotograma a fotograma|Frame by frame
savegif|Guardar GIF|Save GIF
saving|Guardando...|Saving...
background|Fondo|Background
coverby|Portada de|Cover by
starcover|Estrella a la portada|Star for the cover
starhint|Una estrella para lo que más te guste: una frase o la portada.|One star for what you like best: a sentence or the cover.
bymany|Entre todos|All together
added|añadió|added
drawing|Dibujo|Drawing
invent|Invéntale un título|Invent a title for it
inventsub|Que parezca el verdadero, para que los demás piquen.|Make it look real, so that the others fall for it.
inventph|El fantasma que tenía miedo|The ghost that was afraid
tooclose|¡Ese es casi el verdadero! Inventa otro.|That is almost the real one! Invent another.
yourdrawing|Es tu dibujo|This is your drawing
yourtitle|Los demás le están inventando títulos. El verdadero es:|The others are inventing titles for it. The real one is:
believe|¿Cuál es el título verdadero?|Which one is the real title?
believesub|Los demás han inventado el resto.|The others invented the rest.
dontsay|Es tu dibujo. ¡No digas nada!|This is your drawing. Do not say a word!
realtitle|El título verdadero|The real title
inventedby|inventado por|invented by
invgame|inventado por el juego|invented by the game
namesub|Pon nombre a cada dibujo, y una estrella al que más te guste.|Put a name on each drawing, and a star on the one you like best.
namesall|Todos dibujaron una respuesta|Everybody drew an answer
nametap|Elige un dibujo y luego un nombre.|Pick a drawing, and then a name.
named|nombres|names
itsby|Es de|It is by
foundout|Lo sabían|They knew
nobodyknew|No lo sabía nadie|Nobody knew
yourword|La palabra es|The word is
youmole|¡Eres el topo!|You are the mole!
moleknows|Solo sabes que es|All you know is
molehint|Que nadie note que no sabes la palabra.|Do not let anybody notice that you do not know the word.
crewhint|Dibuja algo que demuestre que la sabes, sin regalársela al topo.|Draw something that shows you know it, without giving it away to the mole.
yourstroke|¡Te toca! Un solo trazo|Your turn! One stroke only
strokeof|Le toca a|It is the turn of
lap|Vuelta|Lap
word|Palabra|Word
whomole|¿Quién es el topo?|Who is the mole?
pointat|Señala a alguien. Los votos salen todos a la vez.|Point at somebody. All the votes appear at once.
havevoted|han votado|have voted
caughtmole|¡Te han pillado! Di la palabra y te salvas a medias.|They caught you! Say the word and you are half saved.
caughtother|era el topo. Le queda una oportunidad: decir la palabra.|was the mole. One last chance: to say the word.
lastwordph|La palabra|The word
wasmole|era el topo|was the mole
escaped|¡Y se ha escapado!|And got away!
wascaught|Y le habéis pillado.|And you caught the mole.
caughtright|Pillado, pero ha acertado la palabra.|Caught, but guessed the word.
moresaid|Dijo|Said
pointed|señaló a|pointed at
thanks|¡Qué arte!|What a show!
nopoints|Este modo no da puntos, solo estrellas.|This mode has no points, only stars.
notepre|Pista para dibujar|Hint for your drawing
s_link|Cadenas que no rompes|Chains you did not break
s_part|Votos a tus monstruos|Votes for your monsters
s_real|Títulos verdaderos|Real titles found
s_fool|Personas engañadas|People you fooled
s_name|Dibujos reconocidos|Drawings recognised
s_mole|Topos descubiertos|Moles found
s_hide|Escapas como topo|You escape as the mole
s_chains|Cadenas|Chains
s_lies|Mentiras|Lies
""".strip().splitlines())}


def t(k):
    return T[k][0 if LANG == "es" else 1]
