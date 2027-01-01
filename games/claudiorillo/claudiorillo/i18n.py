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
""".strip().splitlines())}


def t(k):
    return T[k][0 if LANG == "es" else 1]
