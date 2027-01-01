class_name GameAudio extends Node
## Reproduce los clips binaurales ya calculados: 16 rumbos en tu planta, 8 arriba y 8 abajo.

static var index := {}
static var blob: PackedByteArray
static var cache := {}
var pool: Array[AudioStreamPlayer] = []
var amb_out: AudioStreamPlayer
var amb_in: AudioStreamPlayer
var amb_wood: AudioStreamPlayer
var ring := 0.0
var duck: AudioEffectLowPassFilter
var rng := RandomNumberGenerator.new()

static func setup_buses() -> void:
	if AudioServer.get_bus_index("World") >= 0: return
	_bus("World", "Master")
	AudioServer.add_bus_effect(AudioServer.get_bus_index("World"), _lp(20000))
	for i in 4:
		for inside in 2:
			var b := _bus("m%d%d" % [i, inside], "World")
			if i > 0: AudioServer.add_bus_effect(b, _lp([0, 3400, 1300, 520][i]))
			var r := AudioEffectReverb.new()
			r.room_size = 0.35 if inside else 0.8; r.damping = 0.6 if inside else 0.9
			r.wet = 0.16 if inside else 0.07; r.dry = 0.95; r.spread = 1.0
			AudioServer.add_bus_effect(b, r)

static func _bus(n: String, send: String) -> int:
	var i := AudioServer.bus_count
	AudioServer.add_bus(i); AudioServer.set_bus_name(i, n); AudioServer.set_bus_send(i, send)
	return i

static func _lp(hz: float) -> AudioEffectLowPassFilter:
	var f := AudioEffectLowPassFilter.new(); f.cutoff_hz = hz; f.resonance = 0.4; return f

static func clip(key: String) -> AudioStream:
	if index.is_empty():
		index = JSON.parse_string(FileAccess.get_file_as_string("res://data/sounds.json"))
		blob = FileAccess.get_file_as_bytes("res://data/sounds.bin")
	if not cache.has(key):
		var e = index.get(key)
		if e == null: push_error("falta el sonido " + key); return null
		cache[key] = AudioStreamOggVorbis.load_from_buffer(blob.slice(int(e[0]), int(e[0]) + int(e[1])))
	return cache[key]

func _ready() -> void:
	setup_buses()
	duck = AudioServer.get_bus_effect(AudioServer.get_bus_index("World"), 0)
	duck.cutoff_hz = 20000
	for i in 40:
		var p := AudioStreamPlayer.new(); add_child(p); pool.append(p)
	amb_out = _loop("amb_out/c"); amb_in = _loop("amb_in/c"); amb_wood = _loop("amb_wood/c")

func _loop(k: String) -> AudioStreamPlayer:
	var p := AudioStreamPlayer.new()
	var s: AudioStreamOggVorbis = clip(k); s.loop = true
	p.stream = s; p.bus = "World"; p.volume_db = -80; add_child(p); p.play(); return p

static func key_for(snd: String, az: int, lvl: int) -> String:
	if az < 0: return snd + "/c"
	if lvl == 0: return "%s/s%d" % [snd, az]
	return "%s/%s%d" % [snd, "a" if lvl > 0 else "b", roundi(az / 2.0) % 8]

static func gain(db: float) -> float: return clampf((db - 66.0) * 0.62, -36.0, 0.0)

func play(snd: String, az: int, lvl: int, db: float, muffle: int, inside: bool) -> void:
	var s := clip(key_for(snd, az, lvl))
	if s == null: return
	var p: AudioStreamPlayer = null
	for q in pool:
		if not q.playing: p = q; break
	if p == null:                                  # sin voces libres: se corta la más floja
		p = pool[0]
		for q in pool: if q.volume_db < p.volume_db: p = q
	p.stream = s; p.bus = "m%d%d" % [muffle, int(inside)]
	p.volume_db = gain(db) - (5.0 if az < 0 and snd.begins_with("step") else 0.0) + [0, 1, 3, 5][muffle]
	p.pitch_scale = rng.randf_range(0.96, 1.04); p.play()
	if az < 0 and snd == "shot" and inside:        # tu propio disparo en interior te ensordece
		if ring <= 0.2:
			var t := pool[pool.size() - 1]
			t.stream = clip("tinnitus/c"); t.bus = "Master"; t.volume_db = -14; t.pitch_scale = 1; t.play()
		ring = 1.5

func update(dt: float, inside: bool, wood := 0.0) -> void:
	ring = maxf(0, ring - dt)
	duck.cutoff_hz = lerpf(20000, 650, clampf(ring / 0.9, 0, 1))
	amb_out.volume_db = move_toward(amb_out.volume_db, -33 if inside else -21, dt * 40)
	amb_wood.volume_db = move_toward(amb_wood.volume_db, lerpf(-60, -19, sqrt(wood)) - (16.0 if inside else 0.0), dt * 25)
	amb_in.volume_db = move_toward(amb_in.volume_db, -26 if inside else -70, dt * 40)
