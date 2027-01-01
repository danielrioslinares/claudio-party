extends Node
## Un jugador automático que entra por IP en un servidor real y mide lo que recibe.
var main: Node
var t := 0.0
var c: GameClient
var mx := 0.0; var sum := 0.0; var n := 0; var seen := 0; var snds := 0; var hits := 0; var snaps := 0; var alone := 0; var voices := 0; var who := 0
func _ready() -> void:
	main = get_parent(); who = int(OS.get_environment("BOT"))
	Net.failed.connect(func(w): print("BOT%d ERROR %s" % [who, w]); get_tree().quit(3))
	Net.message.connect(func(w, x):
		if w == "snap":
			snaps += 1
			if x[3].size(): seen += 1
		elif w == "sound": snds += 1
		elif w == "voice": voices += 1
		elif w == "hurt": hits += 1)
	Net.games_changed.connect(func(): if alone == 0: alone = 1; print("BOT%d ve en la LAN: %s" % [who, Net.games]))
	Net.listen_lan(true)
	await get_tree().create_timer(2.5).timeout
	Net.listen_lan(false)
	print("BOT%d entra: %d" % [who, Net.join("127.0.0.1", int(OS.get_environment("PORT")) if OS.has_environment("PORT") else 47800)])
var life := 0.0
func _physics_process(dt: float) -> void:
	life += dt
	if life > (float(OS.get_environment("SECS")) if OS.has_environment("SECS") else 14.0) + 8: print("BOT%d ERROR: no llegó a jugar" % who); get_tree().quit(4)
	c = main.client
	if not c or not c.ready_to_play: return
	t += dt
	if c.voice.company and who == 1:                     # el primero habla sin parar; el otro solo escucha
		var said := PackedVector2Array(); said.resize(800)
		for i in 800: said[i] = Vector2.ONE * 0.2 * sin(i * TAU * 300.0 / 48000.0)
		c.voice.feed(said, 48000)
	if not c.bot.is_valid(): c.bot = drive
	if t > 2:
		var e := c.smooth_err.length(); mx = maxf(mx, e); sum += e; n += 1
	if t > (float(OS.get_environment("SECS")) if OS.has_environment("SECS") else 14.0):
		print("BOT%d desvío medio %.3f m, máx %.3f m · snaps %d · con rival a la vista %d · sonidos %d · voces %d · impactos %d · retraso %d ticks" % [who, sum / n, mx, snaps, seen, snds, voices, hits, c.pending.size()])
		get_tree().quit()
func drive(_c: GameClient, x: PackedFloat32Array) -> void:
	var p := c.me.global_position
	var goal := Vector3(6.3, 0, 16.4) if who == 1 else Vector3(9.2, 0, 11.6)
	if p.distance_to(goal) > 1.5 and t < 9: x[1] = signf(goal.x - p.x) if absf(goal.x - p.x) > .5 else 0.0; x[2] = signf(goal.z - p.z) if absf(goal.z - p.z) > .5 else 0.0; x[4] = 4
	else: x[1] = 1.0 if int(t * 1.5) % 2 == 0 else -1.0
	var look := Vector3(9.2, 0, 11.6) if who == 1 else Vector3(6.3, 0, 16.4)
	for b in c.bodies.values(): look = b.n.position
	x[3] = atan2(look.z - p.z, look.x - p.x); x[5] = look.x; x[6] = look.z
	if c.bodies.size() and x[4] == 0: x[4] = 8 | 2
