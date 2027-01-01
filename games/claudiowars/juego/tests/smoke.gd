extends Node
## Recorre el edificio, comprueba reglas y guarda capturas (con --shots).
var main: Node
var fails := 0
func ok(c: bool, t: String) -> void:
	print(("  ok  " if c else " FALLA ") + t)
	if not c: fails += 1
func _ready() -> void:
	main = get_parent(); run()
func ticks(n: int) -> void:
	for i in n: await get_tree().physics_frame
func run() -> void:
	main.start_server({"duel": true, "ai": false}, 0, false)
	var s: GameServer = Net.server
	var lv := s.level
	await ticks(3)
	s.add_player(1); s.add_player(77)
	var A: Actor = s.players[1].act; var B: Actor = s.players[77].act
	s.players[1].safe = 0; s.players[77].safe = 0
	var inp := func(yaw: float, btn := 0, mx := 0.0, mz := 0.0, ax := 0.0, az := 0.0) -> PackedFloat32Array: return PackedFloat32Array([0, mx, mz, yaw, btn, ax, az, 0])
	# escalera: subir andando desde el pasillo hasta la primera planta
	A.global_position = Vector3(10.8, 0.05, 3.0)
	for i in 340:
		await ticks(1)
		var p := A.global_position
		var d := Vector2(1, 0)
		if p.x > 14.9 and p.z > 1.2: d = Vector2(0, -1)
		elif p.z < 1.9: d = Vector2(-1, 0)
		if p.y > 2.9 and p.x < 10.9: break
		A.step(inp.call(0.0, 0, d.x, d.y), 1.0 / 60)
	ok(A.global_position.y > 2.9, "subir la escalera: y=%.2f x=%.1f z=%.1f" % [A.global_position.y, A.global_position.x, A.global_position.z])
	# visión: cobertura baja
	var see := func(a: Actor, b: Actor) -> int: return lv.sees(a.eye(), a.global_position.y, a.yaw, a.half_angle(), a.view_range(), b.global_position, b.h, b.lean_off())
	A.global_position = Vector3(6.3, 0.02, 16); B.global_position = Vector3(6.3, 0.02, 13.0)
	A.h = Actor.STAND; B.h = Actor.STAND; A.yaw = -PI / 2; B.yaw = PI / 2
	ok(see.call(A, B) == 2, "de pie se ven por encima del muro bajo")
	B.h = Actor.CROUCH
	ok(see.call(A, B) == 0, "agachado tras el muro bajo no se le ve")
	ok(see.call(B, A) == 0, "agachado tampoco ve al otro lado")
	B.h = Actor.PEEK
	ok(see.call(A, B) > 0 and see.call(B, A) > 0, "asomado ve y es visto")
	A.yaw = PI / 2
	ok(see.call(A, B) == 0, "a la espalda no se ve nada")
	# visión: plantas
	A.global_position = Vector3(15.2, 1.5, 2.0); A.h = Actor.STAND; A.yaw = PI
	B.h = Actor.STAND; B.global_position = Vector3(10.8, 0, 3.0)
	ok(see.call(A, B) > 0, "rellano -> pie de la escalera")
	B.global_position = Vector3(10.8, 3, 1.0)
	ok(see.call(A, B) > 0, "rellano -> primera planta")
	A.global_position = Vector3(10.8, 0, 3.0); A.yaw = -PI / 2
	ok(see.call(A, B) == 0, "de una planta a otra no se ve")
	# sonido
	var pr := func(a: Vector3, b: Vector3) -> Dictionary: return lv.propagate(a, 50, b)
	for i in lv.doors.size(): lv.set_door(i, false)
	await ticks(2)
	var c: Dictionary = pr.call(Vector3(3, 0, 7.5), Vector3(8, 0, 7.5))
	for i in lv.doors.size(): lv.set_door(i, true)
	await ticks(2)
	var o: Dictionary = pr.call(Vector3(3, 0, 5.6), Vector3(8, 0, 5.0))
	ok(o.db > c.db + 3, "la puerta abierta deja pasar más: %.0f frente a %.0f dB" % [o.db, c.db])
	ok(Vector2(o.from.x - 6, o.from.z - 7.55).length() < 0.8, "llega desde la puerta: " + str(o.from))
	var u: Dictionary = pr.call(Vector3(8, 3, 5), Vector3(8, 0, 5))
	ok(u.lvl == 1 and u.db > 14 and u.db < 40, "pasos arriba: %.0f dB, planta %d" % [u.db, u.lvl])
	# balas
	var shoot := func(target: Vector3) -> void:
		s.players[1].cd = 0; s.players[1].spread = 0.0; s.players[1].mag = 30
		A.yaw = atan2(target.z - A.global_position.z, target.x - A.global_position.x); A.aiming = true; A.speed_now = 0
		s.players[77].hist = [[s.tick, B.global_position, B.h, Vector3.ZERO]]
		s._fire(1, s.players[1], PackedFloat32Array([0, 0, 0, A.yaw, 0, target.x, target.z, s.tick]))
	var trial := func(apos: Vector3, bpos: Vector3, bh: float, n: int) -> int:
		var h := 0
		for i in n:
			s.players[77].hp = 100.0; s.players[77].safe = 0.0; A.global_position = apos; B.global_position = bpos; B.h = bh; A.h = Actor.STAND
			shoot.call(bpos)
			if s.players[77].hp < 100: h += 1
		s.players[77].hp = 100.0
		return h
	var h1: int = trial.call(Vector3(6.3, 0, 20), Vector3(6.3, 0, 15), Actor.STAND, 40)
	ok(h1 > 34, "a 5 m y a la vista: %d de 40" % h1)
	var h2: int = trial.call(Vector3(6.3, 0, 18), Vector3(6.3, 0, 13.0), Actor.CROUCH, 40)
	ok(h2 == 0, "agachado tras hormigón: %d de 40" % h2)
	var h3: int = trial.call(Vector3(8.5, 0, 5.2), Vector3(4.6, 0, 6.2), Actor.STAND, 40)
	ok(h3 > 8, "a través de tabique de yeso: %d de 40" % h3)
	var h4: int = trial.call(Vector3(5.5, 0, 12), Vector3(5.5, 0, 9.0), Actor.STAND, 40)
	ok(h4 == 0, "a través de fachada de ladrillo: %d de 40" % h4)
	var h5: int = trial.call(Vector3(15.2, 1.5, 2.6), Vector3(10.8, 0, 3.0), Actor.STAND, 40)
	ok(h5 > 25, "del rellano al pie de la escalera: %d de 40" % h5)
	# nada de enemigos ocultos en los datos
	A.global_position = Vector3(3, 0, 7.5); A.aiming = false; A.yaw = 0; B.global_position = Vector3(3, 3, 7.5); s.players[1].hp = 100.0
	ok(s.visible_to(1).is_empty(), "al cliente no le llega quien está en otra planta")
	# caminos de la IA
	var tb := Time.get_ticks_msec(); lv.build_paths(); print("  caminos: %d ms" % (Time.get_ticks_msec() - tb))
	for q: Vector3 in Level.AI_POINTS:
		var pth := lv.path(Vector3(-9, 0, 20), q)
		ok(pth.size() > 3 and pth[-1].distance_to(q) < 1.0, "camino hasta %s: %d pasos" % [q, pth.size()])
	# bosque, arbustos y troncos
	var tr: Array = lv.trees[0]
	for t in lv.trees: if Vector2(t[0], t[1]).distance_to(Vector2(-26, -12)) < Vector2(tr[0], tr[1]).distance_to(Vector2(-26, -12)): tr = t
	ok(lv.trees.size() > 200, "árboles: %d" % lv.trees.size())
	var tp := Vector3(tr[0], 0, tr[1])
	ok(not lv.clear(tp + Vector3(1, 1, 0), tp + Vector3(-1, 1, 0)), "un tronco para las balas")
	A.global_position = Vector3(11.0, 0.02, 51.0); B.global_position = Vector3(16.0, 0.02, 51.0); A.h = Actor.STAND; B.h = Actor.STAND; A.yaw = 0
	ok(see.call(A, B) > 0, "de pie en el trigo se le ve")
	B.h = Actor.CROUCH; ok(see.call(A, B) == 0, "agachado en el trigo no se le ve")
	ok(lv.in_veg(B.global_position), "el trigo cruje")
	# suministros
	for i in Level.LOOT.size():
		var q: Vector3 = Level.LOOT[i]; var can := false; var inside := 0
		for b in lv.boxes: if q.y + 0.1 > b.a.y and q.y + 0.1 < b.b.y and q.x > b.a.x and q.x < b.b.x and q.z > b.a.z and q.z < b.b.z: inside += 1
		for id in lv.astar.get_point_ids():
			var w := lv.astar.get_point_position(id)
			if absf(w.y - q.y) < 1.2 and Vector2(w.x - q.x, w.z - q.z).length() < 1.3 and lv.path(Vector3(-9, 0, 20), w).size() > 0 and lv.clear(w + Vector3(0, 1.6, 0), q + Vector3(0, 0.15, 0)): can = true; break
		ok(can and inside == 0 and lv.zone_of(q) != 0, "suministro %d al alcance (%s)" % [i, Level.ZONES[lv.zone_of(q)].n])
	for it in s.items: it.on = false; it.t = 0.0
	var got := []; var cb := func(w, x): if w in ["item", "gone"]: got.append([w, x[0]])
	Net.message.connect(cb)
	s.items[13].on = true; s.items[13].kind = 1; s.players[1].items = {}; s.players[1].hp = 100.0
	A.global_position = Vector3(-38.4, 0.02, -19.0); A.h = Actor.STAND; A.yaw = -PI / 2
	for i in lv.doors.size(): lv.set_door(i, false)
	await ticks(2); s._tick_items(); ok(got.is_empty(), "un suministro tras la puerta cerrada no se envía")
	for i in lv.doors.size(): lv.set_door(i, true)
	A.global_position = Vector3(-40.6, 0.02, -25.3); A.yaw = atan2(-0.9, -0.6)
	await ticks(2); s._tick_items(); ok(got.size() > 0 and got[0] == ["item", 13], "al verlo sí")
	var P: Dictionary = s.players[1]
	ok(s._take(1, P) and P.band == 2 and not s.items[13].on, "se recoge una venda")
	P.hp = 30.0; P.btn = 0; P.reload = 0.0; P.check = 0.0
	for i in 200: s._apply(1, P, inp.call(0.0, Actor.B.HEAL), 1.0 / 60)
	ok(P.hp == 80.0 and P.band == 1, "vendarse cura 50: salud %d, vendas %d" % [P.hp, P.band])
	print("FALLOS: %d" % fails); get_tree().quit(fails)
