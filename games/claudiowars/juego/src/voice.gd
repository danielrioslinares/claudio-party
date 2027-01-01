extends Node
## Hablar entre jugadores. El micrófono se envía al servidor, y él decide quién lo oye y cómo llega: más flojo con la
## distancia, apagado por las paredes y desde la puerta por la que entra, igual que los pasos (GameServer.recv_voice).
## Los demás juegos usan common/voice.py. Aquí el sonido va en ADPCM, 8 KB por segundo, porque GDScript no alcanza a Opus.
## Sin class_name: quien ya tenía el juego tiene una lista de clases sin esta, y no arrancaría. Se carga con preload.
## Las teclas son las mismas en todos: F4 micrófono, F5 voces de los demás.

const RATE := 16000
const FRAME := 640               # muestras por paquete: 40 ms
const SIZE := 3 + FRAME / 2      # primera muestra, paso, y cuatro bits por muestra
const HOLD := 10                 # paquetes que aún salen tras la última palabra
const BUFFER := 0.08             # segundos en reserva contra los cortes de la red
const LATE := 0.4                # lo más que puede acumularse
const NEAR := 52.0               # dB: así de cerca se oye entera (unos 3 m)
const FAR := 34.0                # por debajo ya no se oye (unos 25 m al aire libre)
const SOURCE := 62.0             # dB de quien habla
const STEPS: Array[int] = [7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767]
const MOVES: Array[int] = [-1, -1, -1, -1, 2, 4, 6, 8]

var company := false             # hay otra persona en la partida: solo entonces se abre el micrófono
var mic := true                  # lo que quiere el jugador
var sound := true
var missing := false             # no hay micrófono, o Windows no deja usarlo
var speaking := 0.0              # segundos que aún se marca que hablas
var _open := false
var _retry := 0.0
var _left := PackedFloat32Array()   # muestras que aún no llenan un paquete
var _sum := 0.0; var _count := 0; var _phase := 0.0
var _floor := -60.0; var _hold := 0; var _gain := 0.0; var _before := PackedFloat32Array()
var _step := 0
var _talkers := {}               # quien habla -> {p reproductor, b salida, l, r ganancias, tail}

func _exit_tree() -> void: _shut()

func label() -> String:
	return ("F4 micrófono " + ("no encontrado" if missing else "encendido") if mic else "F4 micrófono apagado") + " · F5 voces " + ("sí" if sound else "no")

func _process(dt: float) -> void:
	speaking = maxf(0, speaking - dt); _retry -= dt
	var want := mic and company
	if want and not _open and _retry <= 0:
		_retry = 4.0
		_open = AudioServer.set_input_device_active(true) == OK; missing = not _open
	elif _open and not want: _shut()
	if not _open: return
	var n := AudioServer.get_input_frames_available()
	if n <= 0: return
	var got := AudioServer.get_input_frames(n)
	if n < AudioServer.get_input_mix_rate() * 0.5: feed(got, AudioServer.get_input_mix_rate())        # más es que el PC se quedó parado: eso ya pasó

func _shut() -> void:
	if _open: AudioServer.set_input_device_active(false)
	_open = false; _hold = 0; _left.clear(); _before.clear(); speaking = 0.0; _retry = 0.0

# ---------------------------------------------------------------- lo que dices
## Baja el sonido del micrófono a 16 kHz, promediando, y envía cada paquete en el que se habla.
func feed(frames: PackedVector2Array, rate: float) -> void:
	var inc := RATE / rate
	for f in frames:
		_sum += f.x + f.y; _count += 1; _phase += inc
		if _phase >= 1.0:
			_phase -= 1.0
			_left.append(_sum * 0.5 / _count); _sum = 0.0; _count = 0
	while _left.size() >= FRAME:
		var one := _left.slice(0, FRAME)
		_left = _left.slice(FRAME)
		if gate(one):
			if _before.size(): Net.send_voice(pack(_before)); _before.clear()
			Net.send_voice(pack(one)); speaking = 0.2
		else: _before = one

## ¿Habla alguien? Aprende cuánto ruido hay en la habitación. Con alguien sonando exige más, por si sale de los altavoces.
func gate(x: PackedFloat32Array) -> bool:
	var s := 0.0
	for v in x: s += v * v
	var loud := 10.0 * log(s / x.size() + 1e-10) / log(10.0)
	if loud > -95: _floor = minf(loud, _floor + 0.05)
	var others := false
	for t in _talkers.values(): others = others or t.tail > 0
	if loud > minf(-26.0, maxf(-52.0, _floor + 10.0)) + (6.0 if others else 0.0):
		_hold = HOLD; _gain += clampf(clampf(-20.0 - loud, -10.0, 14.0) - _gain, -0.5, 0.3)
	else: _hold = maxi(0, _hold - 1)
	return _hold > 0

func pack(x: PackedFloat32Array) -> PackedByteArray:
	var out := PackedByteArray(); out.resize(SIZE)
	var g := db_to_linear(_gain) * 32767.0
	var now := clampi(int(x[0] * g), -32768, 32767)
	out.encode_s16(0, now); out[2] = _step
	var k := _step; var half := 0
	for i in FRAME:
		var d := clampi(int(x[i] * g), -32768, 32767) - now
		var st := STEPS[k]; var c := 0; var add := st >> 3
		if d < 0: c = 8; d = -d
		if d >= st: c |= 4; d -= st; add += st
		if d >= st >> 1: c |= 2; d -= st >> 1; add += st >> 1
		if d >= st >> 2: c |= 1; add += st >> 2
		now = clampi(now - add if c & 8 else now + add, -32768, 32767)
		k = clampi(k + MOVES[c & 7], 0, 88)
		if i & 1: out[3 + (i >> 1)] = half | (c << 4)
		else: half = c
	_step = k
	return out

static func fits(x) -> bool: return x is PackedByteArray and x.size() == SIZE and x[2] <= 88

static func unpack(x: PackedByteArray) -> PackedFloat32Array:
	var out := PackedFloat32Array(); out.resize(FRAME)
	var now := x.decode_s16(0); var k := x[2]
	for i in FRAME:
		var c := (x[3 + (i >> 1)] >> (4 if i & 1 else 0)) & 15
		var st := STEPS[k]; var add := st >> 3
		if c & 4: add += st
		if c & 2: add += st >> 1
		if c & 1: add += st >> 2
		now = clampi(now - add if c & 8 else now + add, -32768, 32767)
		k = clampi(k + MOVES[c & 7], 0, 88)
		out[i] = now / 32768.0
	return out

# ---------------------------------------------------------------- lo que oyes
## De 0 a 1, según los dB que llegan.
static func loudness(db: float) -> float: return 0.0 if db < FAR else db_to_linear(remap(minf(db, NEAR), FAR, NEAR, -28.0, 0.0))

## Lo fuerte que llega a cada oído. az: rumbo de 0 a 1 en el sentido del reloj, 0 es arriba en la pantalla.
static func ears(db: float, az: float) -> Vector2:
	var side := sin(az * TAU)
	return Vector2(cos((side + 1.0) * PI / 4.0), sin((side + 1.0) * PI / 4.0)) * loudness(db) * 1.2

func hear(who: int, data: PackedByteArray, az: float, db: float, muffle: int, inside: bool) -> void:
	if not sound or not fits(data): return
	var v := ears(db, az)
	if not _talkers.has(who):
		var g := AudioStreamGenerator.new(); g.mix_rate = RATE; g.buffer_length = 1.0
		var p := AudioStreamPlayer.new(); p.stream = g; add_child(p); p.play()
		_talkers[who] = {"p": p, "b": p.get_stream_playback(), "ear": v, "tail": 0.0, "old": PackedFloat32Array()}
	var t: Dictionary = _talkers[who]
	t.p.bus = "m%d%d" % [clampi(muffle, 0, 3), int(inside)]
	var b: AudioStreamGeneratorPlayback = t.b
	var room := RATE - 1
	var waiting := maxi(0, room - b.get_frames_available())
	if t.tail <= 0.0:                                                    # empieza a hablar: un poco de silencio de reserva
		t.ear = v
		var quiet := PackedVector2Array(); quiet.resize(int(BUFFER * RATE)); b.push_buffer(quiet)
	elif waiting > LATE * RATE: return                                   # mejor perder una palabra que oírla tarde
	var x := unpack(data)
	# el oído de la sombra lo recibe hasta 0,6 ms después: con auriculares, eso es lo que da el rumbo
	var late := roundi(absf(sin(az * TAU)) * 10.0)
	var old: PackedFloat32Array = t.old
	if old.size() != 10: old = PackedFloat32Array(); old.resize(10)
	var line := old + x
	var from_right := sin(az * TAU) > 0
	var out := PackedVector2Array(); out.resize(FRAME)
	for i in FRAME:
		var e: Vector2 = t.ear.lerp(v, float(i) / FRAME)                 # sin saltos mientras se mueve
		var near := line[i + 10]; var far := line[i + 10 - late]
		out[i] = Vector2(far * e.x, near * e.y) if from_right else Vector2(near * e.x, far * e.y)
	b.push_buffer(out)
	t.ear = v; t.old = x.slice(FRAME - 10); t.tail = (waiting + FRAME) / float(RATE) + 0.1

func _physics_process(dt: float) -> void:
	for t in _talkers.values(): t.tail = maxf(0.0, t.tail - dt)
