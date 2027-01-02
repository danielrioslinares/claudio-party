# Claudiorillo

Juego de dibujar, adivinar y mentir con amigos, en español e inglés. *English below.*

## Jugar

Ábrelo desde `Claudio Party.pyw`, dos carpetas más arriba. O solo, con doble clic en `Jugar.bat`: la primera vez prepara el juego y necesita internet y Python 3.10 o posterior.

- **Crear sala:** tu ordenador hace de servidor. La sala muestra la dirección que debes compartir.
- **Unirse:** escribe la IP y el puerto, o pega `IP:puerto` en el campo de la IP. Las salas de tu red (LAN) aparecen solas.
- **Dibujar sin partida:** el estudio de dibujo completo.

Si Windows pregunta por el cortafuegos, el anfitrión debe permitir el acceso.
Para probarlo a solas, abre `Jugar.bat` varias veces: cada ventana es un jugador distinto.

## Modos

El anfitrión elige el modo en la sala. Cada uno enseña cuántos jugadores necesita y cuánto dura como mucho.

| Modo | Qué se hace | Desde |
| --- | --- | --- |
| Dibuja y adivina | Uno dibuja una palabra y los demás la escriben | 2 |
| Frase rota | Frase, dibujo, frase... a ver qué queda al final. Pasa por 3, 5 o 7 personas | 3 |
| Fotocopia | Ves un dibujo 8 segundos y lo copias de memoria | 3 |
| Monstruo | Dibujas cabeza, cuerpo o piernas sin ver el resto | 2 |
| Título falso | Inventas un título que engañe a los demás | 3 |
| ¿De quién es? | Todos responden a una pregunta con un dibujo, y hay que adivinar de quién es cada uno | 3 |
| El topo | Dibujáis juntos una palabra, pero uno no sabe cuál es | 3 |
| Dibujos animados | Dibujas el fotograma siguiente. Se guarda como GIF | 2 |
| Cuento | Sigues un cuento del que solo ves la última frase | 2 |
| A varias manos | Todos añaden algo al mismo dibujo | 2 |
| Popurrí | Cada ronda, otro modo | 3 |

Dibujos animados, Cuento y A varias manos no dan puntos, solo estrellas. Un **giro** cambia cómo se dibuja: a ciegas, de un trazo, con tres colores o en espejo.

## Añadir palabras

Los grupos de palabras están en la carpeta `claudiorillo/palabras`, un archivo `.txt` por grupo. Ahora hay uno, `1-general`. Ábrelo con el Bloc de notas.

- **Una palabra más:** escribe una línea más y guarda. Vale en cuanto abras otra sala.
- **Un grupo nuevo:** copia un archivo, cámbiale el nombre y la línea `Nombre:`. Con dos o más, el anfitrión elige en la sala.
- Dentro de `1-general.txt` se explica cómo poner la dificultad, otras respuestas que también valen, una pista y la traducción.

Las frases raras y las preguntas del juego están en `claudiorillo/frases`. Solo cuentan los archivos del anfitrión.

## Jugar por internet

1. Al crear la sala, el juego pide al router que abra el puerto. Si funciona, comparte la dirección que aparece en la sala.
2. Si el router no lo permite, ábrelo a mano en su página de configuración: puerto **TCP 47800** hacia la IP local de tu ordenador (la que muestra la sala). Comparte tu IP pública. El puerto es el mismo para todos los juegos de Claudio Party.
3. Si tu operador usa **CG-NAT**, abrir el puerto no sirve. Instalad todos [Tailscale](https://tailscale.com), entrad en la misma red y usad la IP `100.x.x.x` del anfitrión.

La conexión no va cifrada: no uséis como contraseña de la sala una que uséis en otro sitio.

## Cambiar un color

| Herramienta | Qué hace |
| --- | --- |
| Varita mágica (W) | Selecciona una zona de un color |
| Seleccionar por color (U) | Selecciona todo lo que tenga ese color en la capa |
| Cambiar un color por otro (X) | Un clic y todo lo de ese color pasa al color actual |

Con algo seleccionado, elige un color y pulsa **Cambiar color**. *Tolerancia* decide cuánto pueden diferir los tonos. Con los botones **=**, **+** y **−** eliges si cada clic empieza, suma o quita selección (o con Mayús y Ctrl).

## Atajos

P lápiz · B pincel · M rotulador · A espray · K pluma · H subrayador · E goma · F relleno · G degradado · I cuentagotas · L línea · C curva · R rectángulo · O elipse · Y polígono · S estrella · Q rectángulo de selección · J lazo · W varita · U por color · X cambiar color · V mover · N sellos · T texto

Rueda: tamaño · Botón derecho: segundo color · Mayús: recto o regular · Ctrl+Z / Ctrl+Y: deshacer / rehacer · Supr: vaciar la selección · Esc: quitar la selección · F11: pantalla completa

## Otras cosas

- **Sin Python:** `Crear_exe.bat` genera `dist/Claudiorillo.exe` para tus amigos. Ese archivo también lee una carpeta `palabras` que esté a su lado.
- **Servidor sin ventana:** `python -m claudiorillo.net --name "Mi sala"`. El primero en entrar es el anfitrión.
- **Hablar:** el micrófono se abre en cuanto hay otra persona en la sala. F4 lo apaga y enciende, F5 calla a los demás. Quien habla tiene un anillo verde. Mejor con auriculares.
- **Voz de las frases:** usa las voces instaladas en Windows. Si no suena en un idioma, añade su voz en Configuración > Hora e idioma > Voz.
- **Datos:** estadísticas y ajustes se guardan en `%LOCALAPPDATA%\Claudiorillo`; los dibujos, en Imágenes.

---

## English

Open it from `Claudio Party.pyw`, two folders up. Or alone: double-click `Jugar.bat` (needs Python 3.10+ and, the first time, internet). Switch to EN at the top right.
Host a room and share its address, or join with the address of the host. Rooms on your network appear by themselves.
The host picks one of eleven modes in the room, its settings and a twist.
Words: one `.txt` in `claudiorillo/palabras` is one set of words, one word in each line. `1-general.txt` explains how to write them. A new file is a new set.
Over the internet, the game asks your router to open the port. If that fails, forward **TCP 47800** by hand, the same for all games of Claudio Party. Behind CG-NAT, everyone installs Tailscale and uses the host's `100.x.x.x` address.
The microphone opens as soon as somebody else is in the room. F4 turns it off and on, F5 the voices of the others. Use headphones.
To change a colour: press **X** and click it, or select with **W** / **U** and press **Change colour**.
