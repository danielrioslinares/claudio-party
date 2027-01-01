extends Node
## La voz: el códec, quién oye a quién según la distancia y las paredes, y que nadie pueda inundar a los demás.
const Voice := preload("res://src/voice.gd")
var main: Node
var fails := 0
func ok(c: bool, t: String) -> void:
	print(("  ok  " if c else " FALLA ") + t)
	if not c: fails += 1
func _ready() -> void:
	main = get_parent(); run()
func tone(n: int, rate: float, amp: float) -> PackedVector2Array:
	var x := PackedVector2Array(); x.resize(n)
	for i in n: x[i] = Vector2.ONE * sin(i * TAU * 300.0 / rate) * amp
	return x
func db(x: PackedFloat32Array) -> float:
	var s := 0.0
	for v in x: s += v * v
	return 10.0 * log(s / x.size() + 1e-10) / log(10.0)
func run() -> void:
	# códec
	var v := Voice.new(); add_child(v)
	var clean := PackedFloat32Array(); var noise := 0.0; var all := 0.0
	for k in 12:
		clean.resize(Voice.FRAME)
		for i in Voice.FRAME: clean[i] = 0.3 * sin((k * Voice.FRAME + i) * TAU * 300.0 / Voice.RATE) + 0.1 * sin((k * Voice.FRAME + i) * TAU * 1900.0 / Voice.RATE)
		var p := v.pack(clean); var back := Voice.unpack(p)
		if not Voice.fits(p): fails += 1
		if k > 1: for i in Voice.FRAME: noise += pow(back[i] - clean[i], 2); all += clean[i] * clean[i]
	ok(10 * log(all / noise) / log(10) > 20, "lo que llega se parece a lo que se dijo: %.0f dB" % (10 * log(all / noise) / log(10)))
	var t := Time.get_ticks_usec()
	for k in 25: v.pack(clean)
	var t1 := Time.get_ticks_usec()
	for k in 25: Voice.unpack(v.pack(clean))
	print("  un segundo de voz: %.1f ms enviarlo" % ((t1 - t) / 1000.0))
	for bad in [PackedByteArray(), PackedByteArray([1, 2]), 5, null, "x"]: ok(not Voice.fits(bad), "no es voz: %s" % [bad])
	var junk := PackedByteArray(); junk.resize(Voice.SIZE)
	for k in 200:
		for i in Voice.SIZE: junk[i] = randi() % 256
		junk[2] = randi() % 89; Voice.unpack(junk)
	# puerta de ruido
	main.start_server({"duel": true, "ai": false}, 0, false)
	var s: GameServer = Net.server; await get_tree().physics_frame; await get_tree().physics_frame
	s.add_player(1); s.add_player(77)
	var got := []
	Net.message.connect(func(w, x): if w == "voice": got.append(x))
	var A: Actor = s.players[1].act; var B: Actor = s.players[77].act
	var place := func(a: Vector3, b: Vector3) -> Dictionary:
		A.global_position = a; B.global_position = b; got.clear(); s.players[77].talk = 50.0
		await get_tree().physics_frame
		s.recv_voice(77, v.pack(clean))
		return {} if got.is_empty() else {"db": got[0][3], "loud": Voice.loudness(got[0][3]), "az": got[0][2], "muf": got[0][4]}
	# distancia, en la calle
	var before := 9.0
	for d in [2, 5, 10, 18, 24]:
		var r: Dictionary = await place.call(Vector3(-9, 0, 20), Vector3(-9 - d, 0, 20))
		ok(r.size() > 0 and r.loud < before, "a %d m llega al %d %%" % [d, roundi(100 * r.get("loud", 0.0))]); before = r.get("loud", 0.0)
		ok(r.size() > 0 and absf(r.az - 0.75) < 0.03, "y viene de la izquierda: %.2f" % r.get("az", -1))
	ok((await place.call(Vector3(-9, 0, 20), Vector3(-9, 0, 48))).is_empty() or (await place.call(Vector3(-9, 0, 20), Vector3(-9, 0, 60))).is_empty(), "lejos no llega nada")
	for i in s.level.doors.size(): s.level.set_door(i, false)
	await get_tree().physics_frame; await get_tree().physics_frame
	var shut: Dictionary = await place.call(Vector3(8, 0, 7.5), Vector3(3, 0, 7.5))
	for i in s.level.doors.size(): s.level.set_door(i, true)
	await get_tree().physics_frame; await get_tree().physics_frame
	var open: Dictionary = await place.call(Vector3(8, 0, 5.0), Vector3(3, 0, 5.6))
	ok(open.size() > 0 and open.loud > shut.get("loud", 0.0), "la puerta abierta deja pasar más voz: %d %% frente a %d %%" % [roundi(100 * open.get("loud", 0.0)), roundi(100 * shut.get("loud", 0.0))])
	var l := Voice.ears(52, 0.75); var r2 := Voice.ears(52, 0.25); var c := Voice.ears(52, 0.0)
	ok(l.x > l.y * 4 and r2.y > r2.x * 4 and absf(c.x - c.y) < 0.01, "cada rumbo en su oído")
	# inundar, y hablar muerto
	A.global_position = Vector3(-9, 0, 20); B.global_position = Vector3(-11, 0, 20); got.clear(); s.players[77].talk = 50.0
	for i in 500: s.recv_voice(77, v.pack(clean))
	ok(got.size() >= 49 and got.size() < 60, "una inundación se corta: %d de 500" % got.size())
	got.clear(); s.players[77].talk = 50.0; s.players[77].hp = 0.0; s.recv_voice(77, v.pack(clean)); ok(got.is_empty(), "los muertos no hablan")
	s.players[77].hp = 100.0; s.recv_voice(1, v.pack(clean)); ok(got.is_empty(), "nadie se oye a sí mismo")
	s.recv_voice(5, v.pack(clean)); ok(got.is_empty(), "quien no juega no habla")
	# del micrófono a los paquetes
	got.clear(); s.players[1].talk = 50.0; s.players[77].talk = 50.0
	var said := [0]; var w := Voice.new(); add_child(w)
	var quiet := PackedVector2Array(); quiet.resize(4800)
	for k in 20:
		for i in 4800: quiet[i] = Vector2.ONE * randf_range(-0.0008, 0.0008)
		w.feed(quiet, 48000)
	ok(w.speaking == 0.0 and w._hold == 0, "el ruido de la habitación no se envía")
	w.feed(tone(4800, 48000, 0.2), 48000); ok(w.speaking > 0.0, "una voz sí")
	# se reproduce sin errores mientras llega
	GameAudio.setup_buses()
	for k in 60:
		v.hear(77, v.pack(clean), fmod(k * 0.02, 1.0), 45.0, k % 4, k % 2 == 0)
		if k % 3 == 0: await get_tree().process_frame
	ok(v._talkers.size() == 1 and v._talkers[77].tail > 0, "suena")
	print("FALLOS: %d" % fails); get_tree().quit(fails)
