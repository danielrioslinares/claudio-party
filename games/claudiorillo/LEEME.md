# Claudiorillo

Juego de dibujar y adivinar, en español e inglés. *English below.*

## Jugar

Ábrelo desde `Claudio Party.pyw`, dos carpetas más arriba. O solo, con doble clic en `Jugar.bat`: la primera vez prepara el juego y necesita internet y Python 3.10 o posterior.

- **Crear sala:** tu ordenador hace de servidor. La sala muestra la dirección que debes compartir.
- **Unirse:** escribe la IP y el puerto, o pega `IP:puerto` en el campo de la IP. Las salas de tu red (LAN) aparecen solas.
- **Dibujar sin partida:** el estudio de dibujo completo.

Si Windows pregunta por el cortafuegos, el anfitrión debe permitir el acceso.
Para probarlo a solas, abre `Jugar.bat` varias veces: cada ventana es un jugador distinto.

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

- **Palabras:** están en `claudiorillo/words.py`, en formato `español=inglés`.
- **Sin Python:** `Crear_exe.bat` genera `dist/Claudiorillo.exe` para tus amigos.
- **Servidor sin ventana:** `python -m claudiorillo.net --name "Mi sala"`. El primero en entrar es el anfitrión.
- **Hablar:** el micrófono se abre en cuanto hay otra persona en la sala. F4 lo apaga y enciende, F5 calla a los demás. Quien habla tiene un anillo verde. Mejor con auriculares.
- **Voz de las frases:** usa las voces instaladas en Windows. Si no suena en un idioma, añade su voz en Configuración > Hora e idioma > Voz.
- **Datos:** estadísticas y ajustes se guardan en `%LOCALAPPDATA%\Claudiorillo`; los dibujos, en Imágenes.

---

## English

Open it from `Claudio Party.pyw`, two folders up. Or alone: double-click `Jugar.bat` (needs Python 3.10+ and, the first time, internet). Switch to EN at the top right.
Host a room and share its address, or join with the address of the host. Rooms on your network appear by themselves.
Over the internet, the game asks your router to open the port. If that fails, forward **TCP 47800** by hand, the same for all games of Claudio Party. Behind CG-NAT, everyone installs Tailscale and uses the host's `100.x.x.x` address.
The microphone opens as soon as somebody else is in the room. F4 turns it off and on, F5 the voices of the others. Use headphones.
To change a colour: press **X** and click it, or select with **W** / **U** and press **Change colour**.
