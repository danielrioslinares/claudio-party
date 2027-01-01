class_name GameServer extends Node
## Decide todo lo que pasa. A cada jugador le envía solo lo que su personaje puede ver u oír.

const Voice := preload("res://src/voice.gd")
const FIRE_TICKS := 6            # 600 disparos por minuto
const MAG := 30
const MAX_PLAYERS := 2
const MAX_MAGS := 6
const MAX_BAND := 3
const LOOT_ON := 9              # suministros a la vez en el mapa
const HEAL_T := 3.0
const HISTORY := 40
const AUDIBLE := 14.0            # por debajo de esto el jugador no lo oye

var level: Level
var tick := 0
var duel := false                # duelo: os podéis herir entre vosotros
var with_ai := true
var players := {}                # peer -> datos
var ai: Actor
var items: Array = []            # {p, kind 0 cargador / 1 venda, on, t}
var _paths := -1
var a := {}                      # estado del Campanero
var rng := RandomNumberGenerator.new()

func _init(lv: Level, opts: Dictionary) -> void:
	level = lv
	duel = opts.get("duel", false); with_ai = opts.get("ai", true)

func _ready() -> void:
	rng.randomize()
	if with_ai:
		_paths = WorkerThreadPool.add_task(level.build_paths)
		ai = Actor.new(level, 1); add_child(ai)
		_ai_reset()
	var order := range(Level.LOOT.size())
	for i in order: items.append({"p": Level.LOOT[i], "kind": 0, "on": false, "t": 0.0})
	for k in LOOT_ON: _restock(k)

func _exit_tree() -> void:
	if _paths >= 0: WorkerThreadPool.wait_for_task_completion(_paths); _paths = -1

## Un suministro nuevo en un hueco libre que nadie tenga a la vista ni cerca. k alterna munición y vendas.
func _restock(k: int) -> void:
	var free := []
	for i in items.size():
		if items[i].on or items[i].t > 0: continue
		var near := false
		for o in players: near = near or players[o].act.global_position.distance_to(items[i].p) < 9.0
		if not near: free.append(i)
	if free.is_empty(): return
	var it: Dictionary = items[free[rng.randi() % free.size()]]
	it.on = true; it.kind = k % 2

func _tick_items() -> void:           # cada 6 ticks
	var on := 0; var ammo := 0
	for it in items:
		it.t = maxf(0, it.t - 0.1)
		if it.on: on += 1; ammo += int(it.kind == 0)
	if on < LOOT_ON and rng.randf() < 0.1 / 25.0: _restock(1 if ammo * 2 > on else 0)
	for peer in players:                  # solo se cuenta lo que tiene delante
		var p: Dictionary = players[peer]
		if p.hp <= 0: continue
		for i in items.size():
			var it: Dictionary = items[i]
			var known: int = p.items.get(i, -1)
			var now: int = it.kind if it.on else -1
			if known == now or not _sees_item(p, it.p): continue
			if it.on: p.items[i] = it.kind; Net.to_peer(peer, "item", [i, it.kind])
			else: p.items.erase(i); Net.to_peer(peer, "gone", [i])

func _sees_item(p: Dictionary, q: Vector3) -> bool:
	var v: Actor = p.act
	return level.sees(v.eye(), v.global_position.y, v.yaw, v.half_angle(), 14.0, q, 0.2, Vector3.ZERO) > 0

## Coge lo más cercano a mano. Devuelve si había algo.
func _take(peer: int, p: Dictionary) -> bool:
	var at: Vector3 = p.act.global_position
	var best := -1; var bd := 1.4
	for i in items.size():
		var it: Dictionary = items[i]
		if not it.on or absf(it.p.y - at.y) > 1.3: continue
		var d := Vector2(it.p.x - at.x, it.p.z - at.z).length()
		if d < bd and level.clear(p.act.eye(), it.p + Vector3(0, 0.15, 0)): bd = d; best = i
	if best < 0: return false
	var it: Dictionary = items[best]
	if it.kind == 0 and p.mags >= MAX_MAGS or it.kind == 1 and p.band >= MAX_BAND:
		Net.to_peer(peer, "info", ["No te caben más cargadores" if it.kind == 0 else "No te caben más vendas"]); return true
	if it.kind == 0: p.mags += 1
	else: p.band += 1
	it.on = false; it.t = 90.0; p.items.erase(best); count(peer, "loot")
	Net.to_peer(peer, "gone", [best]); Net.to_peer(peer, "info", ["Cargador recogido" if it.kind == 0 else "Venda recogida"])
	emit(at, "pickup", 44, peer)
	return true

func add_player(peer: int, card := {}) -> void:
	if players.has(peer): return
	if card.is_empty(): card = Profile.card(Net.game_name) if peer == 1 else Profile.clean(null)
	for o in players: if players[o].card.id == card.id: card = Profile.clean({"name": card.name})      # el mismo perfil en otra ventana no es otra persona
	if card.name == "": card.name = "Jugador %d" % (players.size() + 1)
	end_match()
	var act := Actor.new(level); add_child(act)
	players[peer] = {"act": act, "q": [], "last": PackedFloat32Array(), "ack": 0, "hp": 100.0, "dead_t": 0.0, "mag": MAG, "mags": 2, "band": 1, "heal": 0.0, "items": {},
		"reload": 0.0, "check": 0.0, "cd": 0, "spread": 0.0, "auto": true, "btn": 0, "walked": 0.0, "hist": [], "kills": 0, "deaths": 0, "safe": 0.0, "card": card, "n": {}}
	_spawn(peer)
	Net.to_peer(peer, "welcome", [{"duel": duel, "ai": with_ai, "id": peer}])
	for i in level.doors.size(): Net.to_peer(peer, "door", [i, level.doors[i].open])
	for o in players: players[o].n = {}
	match_id = Profile.new_id(); began = Time.get_unix_time_from_system()
	for o in players:
		Net.to_peer(o, "company", [players.size() > 1])
		if o != peer: Net.to_peer(o, "info", ["Entra %s" % _called(peer)]); Net.to_peer(peer, "info", ["Juegas con %s" % _called(o)])

func _called(peer: int) -> String:
	var c: Dictionary = players[peer].card
	return c.name if c.elo == null else "%s, ELO %d" % [c.name, roundi(c.elo)]

func remove_player(peer: int) -> void:
	if players.has(peer):
		end_match()
		for o in players: if o != peer: Net.to_peer(o, "info", ["%s se ha ido" % players[peer].card.name])
		players[peer].act.queue_free(); players.erase(peer)
		for o in players: Net.to_peer(o, "company", [players.size() > 1])

# ---------------------------------------------------------------- lo que cuenta para los perfiles de Claudio Party
var match_id := ""
var began := 0.0

func count(peer: int, what: String, n := 1.0) -> void:
	if players.has(peer): players[peer].n[what] = players[peer].n.get(what, 0.0) + n

## Una partida va desde que entra alguien hasta que alguien se va. En un duelo gana quien ha abatido más veces al otro.
func tally() -> Dictionary:
	var list := []; var best := 0.0; var total := 0.0
	for o in players: best = maxf(best, players[o].n.get("rival", 0.0)); total += players[o].n.get("rival", 0.0)
	for o in players:
		var n: Dictionary = players[o].n; var c: Dictionary = players[o].card
		var shots: float = n.get("shots", 0.0); var t: float = maxf(0.1, n.get("time", 0.0))
		var place = null
		if duel and players.size() > 1: place = 1 if n.get("rival", 0.0) == best else 2
		list.append({"id": c.id, "name": c.name, "bot": false, "place": place, "score": int(n.get("rival", 0.0)), "elo": c.elo, "stats": {
			"Rivals shot down": int(n.get("rival", 0.0)), "Campaneros shot down": int(n.get("bell", 0.0)), "Deaths": int(n.get("deaths", 0.0)), "Shots": int(shots),
			"Shots that hit (%)": snappedf(100.0 * n.get("hits", 0.0) / maxf(1.0, shots), 0.1), "Head shots": int(n.get("heads", 0.0)), "Damage dealt": int(n.get("dealt", 0.0)), "Damage taken": int(n.get("taken", 0.0)),
			"Metres walked": int(n.get("metres", 0.0)), "Time crouched (%)": snappedf(100.0 * n.get("low", 0.0) / t, 0.1), "Time running (%)": snappedf(100.0 * n.get("run", 0.0) / t, 0.1),
			"Bandages used": int(n.get("bandages", 0.0)), "Supplies found": int(n.get("loot", 0.0))}})
	return {"v": 1, "id": match_id, "game": "claudiowars", "version": Net.VERSION, "mode": "Alone" if players.size() < 2 else ("Duel" if duel else "Together"), "when": int(began),
		"seconds": snappedf(Time.get_unix_time_from_system() - began, 0.1), "online": players.size() > 1, "ranked": duel and players.size() > 1 and total > 0, "weight": minf(1.0, total / 5.0) if duel else 1.0,
		"players": list, "about": {"campanero": with_ai}}

func end_match() -> void:
	if match_id == "" or players.is_empty(): return
	var t := tally(); var cards := players.values().map(func(p): return p.card)
	match_id = ""
	if t.seconds < 20: return
	Profile.keep(t, cards)
	_tell(t, cards)

func _tell(t: Dictionary, cards: Array) -> void:
	for o in players: if not Net.is_local(o): Net.to_peer(o, "tally", [t, cards])

func _spawn(peer: int) -> void:
	var p: Dictionary = players[peer]
	var best := 0; var bd := -1.0
	for i in Level.SPAWNS.size():       # el punto más alejado del peligro
		var d := 60.0
		for o in players:
			if o != peer and players[o].hp > 0: d = minf(d, players[o].act.global_position.distance_to(Level.SPAWNS[i])) if duel else d - 0.2 * players[o].act.global_position.distance_to(Level.SPAWNS[i])
		if ai and a.hp > 0: d = minf(d, ai.global_position.distance_to(Level.SPAWNS[i]) * 1.2)
		if d > bd: bd = d; best = i
	p.act.global_position = Level.SPAWNS[best] + Vector3(0, 0.05, 0); p.act.velocity = Vector3.ZERO
	p.hp = 100.0; p.mag = MAG; p.mags = 2; p.band = 1; p.heal = 0.0; p.reload = 0.0; p.check = 0.0; p.spread = 0.0; p.hist = []; p.safe = 2.0

func recv_input(peer: int, packs: Array) -> void:
	if not players.has(peer): return
	var p: Dictionary = players[peer]
	for x in packs:
		if not x is PackedFloat32Array or x.size() != Actor.I.N: continue
		var ok := true
		for f in x: ok = ok and is_finite(f)
		if not ok: continue
		var newest: float = p.q.back()[0] if p.q.size() else float(p.ack)
		if x[0] > newest: p.q.append(x)
	while p.q.size() > 12: p.q.pop_front()

func _physics_process(dt: float) -> void:
	tick += 1
	for peer in players: _tick_player(peer, players[peer], dt)
	if ai: _tick_ai(dt)
	for peer in players:
		var p: Dictionary = players[peer]
		p.hist.push_front([tick, p.act.global_position, p.act.h, p.act.lean_off()])
		if p.hist.size() > HISTORY: p.hist.pop_back()
	if ai:
		a.hist.push_front([tick, ai.global_position, 1.95, Vector3.ZERO])
		if a.hist.size() > HISTORY: a.hist.pop_back()
	if tick % 6 == 0: _tick_items()
	if tick % 300 == 0 and match_id != "" and players.size() > 1: _tell(tally(), players.values().map(func(p): return p.card))
	if tick % 2 == 0:
		for peer in players: _snapshot(peer)

# ---------------------------------------------------------------- jugadores
func _tick_player(peer: int, p: Dictionary, dt: float) -> void:
	if p.hp <= 0:
		p.dead_t -= dt
		if p.q.size(): p.ack = int(p.q.back()[0]); p.q.clear()
		if p.dead_t <= 0: _spawn(peer)
		return
	p.safe = maxf(0, p.safe - dt)
	# si se acumulan entradas se consume una de más, para no arrastrar retraso
	for i in (2 if p.q.size() > 4 else 1):
		if p.q.is_empty(): break
		var x: PackedFloat32Array = p.q.pop_front()
		p.ack = int(x[0]); p.last = x
		_apply(peer, p, x, dt)

func _apply(peer: int, p: Dictionary, x: PackedFloat32Array, dt: float) -> void:
	var act: Actor = p.act
	var b := int(x[Actor.I.BTN])
	var pressed: int = b & ~int(p.btn)
	p.btn = b
	act.step(x, dt)
	_steps(peer, p, dt)
	count(peer, "time", dt); count(peer, "metres", act.speed_now * dt)
	if act.crouched: count(peer, "low", dt)
	elif act.speed_now > 3.4: count(peer, "run", dt)
	p.cd = maxi(0, p.cd - 1)
	p.spread = move_toward(p.spread, 0.0, dt * 9.0)
	if p.reload > 0:
		p.reload -= dt
		if p.reload <= 0: p.mags -= 1; p.mag = MAG
	if p.check > 0:
		p.check -= dt
		if p.check <= 0: Net.to_peer(peer, "mag", [_mag_word(p.mag), p.mags])
	if p.heal > 0:
		p.heal -= dt
		if p.heal <= 0: p.band -= 1; p.hp = minf(100.0, p.hp + 50.0); count(peer, "bandages")
	var busy: bool = p.reload > 0 or p.check > 0 or p.heal > 0
	if pressed & Actor.B.RELOAD and not busy and p.mags > 0:
		p.reload = 2.5; emit(act.global_position, "reload", 52, peer)
	elif pressed & Actor.B.CHECK and not busy:
		p.check = 1.0; emit(act.global_position, "magcheck", 42, peer)
	elif pressed & Actor.B.HEAL and not busy:
		if p.band < 1: Net.to_peer(peer, "info", ["No te quedan vendas"])
		elif p.hp < 100: p.heal = HEAL_T; emit(act.global_position, "bandage", 46, peer)
	if pressed & Actor.B.MODE:
		p.auto = not p.auto; emit(act.global_position, "selector", 36, peer); Net.to_peer(peer, "mode", [p.auto])
	if pressed & Actor.B.USE and not _take(peer, p): _use(act)
	var running: bool = b & Actor.B.RUN and act.speed_now > 3.2
	if b & Actor.B.FIRE and p.cd == 0 and not busy and not running and (p.auto or pressed & Actor.B.FIRE):
		if p.mag > 0: _fire(peer, p, x)
		elif pressed & Actor.B.FIRE: emit(act.global_position, "dry", 40, peer)

func _mag_word(m: int) -> String:
	if m >= 28: return "lleno"
	if m >= 20: return "más de medio"
	if m >= 11: return "por la mitad"
	if m >= 4: return "casi vacío"
	return "en las últimas" if m > 0 else "vacío"

func _steps(peer: int, p: Dictionary, dt: float) -> void:
	var act: Actor = p.act
	if act.speed_now < 0.4: p.walked = minf(p.walked, 0.3); return
	p.walked += act.speed_now * dt
	var run := act.speed_now > 3.4
	if p.walked < (1.15 if run else (0.7 if act.crouched else 0.8)): return
	p.walked = 0.0
	var s := level.surface_at(act.global_position)
	if s in ["grass", "leaves", "dirt"] and level.in_veg(act.global_position): s = "leaves"
	var db := 62.0 if run else (36.0 if act.crouched else (44.0 if act.aiming else 50.0))
	db += {"glass": 11.0, "metal": 4.0, "wood": 2.0, "grass": -4.0, "leaves": 5.0}.get(s, 0.0)
	emit(act.global_position, "step_%s_%d" % [s, rng.randi() % 3], db, peer)

func _use(act: Actor) -> void:
	var best := -1; var bd := 1.7
	for i in level.doors.size():
		var d: Dictionary = level.doors[i]
		if absf(d.p.y - act.global_position.y) > 1.0: continue
		var v: Vector3 = d.p - act.global_position; v.y = 0
		if v.length() < bd and (v.length() < 0.7 or v.normalized().dot(act.dir()) > 0.3): bd = v.length(); best = i
	if best >= 0: toggle_door(best)

func toggle_door(i: int, by := 0) -> void:
	var d: Dictionary = level.doors[i]
	if d.open:                              # no se cierra con alguien en el umbral
		for t in _targets():
			if t.pos.distance_to(d.p) < 0.65: return
	level.set_door(i, not d.open)
	emit(d.p, "door_open" if d.open else "door_close", 60, by)
	for peer in players:
		if not Net.is_local(peer): Net.to_peer(peer, "door", [i, d.open])

func _targets() -> Array:
	var out := []
	for o in players:
		if players[o].hp > 0: out.append({"id": o, "pos": players[o].act.global_position, "h": players[o].act.h, "off": players[o].act.lean_off(), "hist": players[o].hist})
	if ai and a.hp > 0: out.append({"id": -1, "pos": ai.global_position, "h": 1.95, "off": Vector3.ZERO, "hist": a.hist})
	return out

func _rewind(t: Dictionary, to_tick: int) -> Array:
	for s in t.hist:
		if s[0] <= to_tick: return s
	return t.hist.back() if t.hist.size() else [tick, t.pos, t.h, t.off]

func _fire(peer: int, p: Dictionary, x: PackedFloat32Array) -> void:
	var act: Actor = p.act
	p.mag -= 1; p.cd = FIRE_TICKS; count(peer, "shots")
	var blind := act.crouched and act.at_cover and not act.aiming
	var muzzle := act.global_position + Vector3(0, act.h - 0.35, 0) + act.lean_off()
	if blind: muzzle.y = act.global_position.y + 1.15
	var seen_tick := clampi(int(x[Actor.I.TICK]), tick - 30, tick)
	var aim := Vector2(x[Actor.I.AX], x[Actor.I.AZ])
	var flat := aim - Vector2(muzzle.x, muzzle.z)
	if flat.length() < 0.5: flat = Vector2(act.dir().x, act.dir().z)
	# altura: a la parte visible de quien esté bajo el cursor; si no hay nadie, recto
	var pitch := 0.0
	var best := 1.0
	if not blind:
		for t in _targets():
			if t.id == peer: continue
			var s := _rewind(t, seen_tick)
			var off := Vector2(s[1].x, s[1].z).distance_to(aim)
			if off < best:
				var part := level.sees(act.eye(), act.global_position.y, act.yaw, act.half_angle() + 0.1, 40.0, s[1], s[2], s[3])
				if part > 0:
					best = off
					var y: float = s[1].y + (s[2] * 0.6 if part == 2 else s[2] - 0.13)
					pitch = (y - muzzle.y) / maxf(0.6, Vector2(s[1].x, s[1].z).distance_to(Vector2(muzzle.x, muzzle.z)))
		if best == 1.0 and level.in_stair(act.global_position):
			var g := level.ray(Vector3(aim.x, act.global_position.y + 1.7, aim.y), Vector3(aim.x, act.global_position.y - 1.8, aim.y))
			if g: pitch = clampf((g.position.y + 1.05 - muzzle.y) / maxf(0.8, flat.length()), -0.9, 0.9)
	var spread: float = p.spread + (8.0 if blind else (0.7 if act.aiming else 3.0)) + act.speed_now * 0.8
	p.spread = minf(p.spread + (1.0 if act.aiming else 1.6), 9.0)
	var ang := flat.angle() + deg_to_rad(rng.randfn(0.0, spread * 0.45))
	var d := Vector3(cos(ang), pitch + deg_to_rad(rng.randfn(0.0, spread * 0.12)), sin(ang)).normalized()
	var end := _bullet(peer, muzzle, d, seen_tick)
	emit(act.global_position, "shot", 128, peer)
	for o in players:
		var v: Actor = players[o].act
		var sees_shooter: bool = o == peer or (players[o].hp > 0 and level.sees(v.eye(), v.global_position.y, v.yaw, v.half_angle(), v.view_range(), act.global_position, act.h, act.lean_off()) > 0)
		if sees_shooter: Net.to_peer(o, "tracer", [muzzle, end, o == peer])
		elif _sees_point(players[o], end): Net.to_peer(o, "tracer", [end, end, false])

func _sees_point(p: Dictionary, q: Vector3) -> bool:
	var v: Actor = p.act
	var d := Vector2(q.x - v.eye().x, q.z - v.eye().z)
	if p.hp <= 0 or absf(q.y - v.eye().y) > 1.8 or d.length() > v.view_range() or absf(angle_difference(v.yaw, d.angle())) > v.half_angle(): return false
	return level.clear(v.eye(), q + (v.eye() - q).normalized() * 0.1)

func _bullet(peer: int, from: Vector3, d: Vector3, seen_tick: int) -> Vector3:
	var power := 1.0
	var pos := from
	var skip: Array[RID] = []
	var tg := []
	for t in _targets():
		if t.id == peer: continue
		var s := _rewind(t, seen_tick)
		var hit := Actor.hit_test(from, d, s[1], s[2], s[3], 0.27 if t.id >= 0 else 0.36)
		if hit[0] > 0: tg.append([hit[1], t.id, hit[0]])
	tg.sort_custom(func(m, n): return m[0] < n[0])
	for i in 6:
		var h := level.ray(pos, from + d * 70.0, skip)
		var wall_d: float = INF if h.is_empty() else from.distance_to(h.position)
		if tg.size() and tg[0][0] < wall_d:
			count(peer, "hits")
			if tg[0][2] == 2: count(peer, "heads")
			_damage(tg[0][1], (110.0 if tg[0][2] == 2 else 42.0) * power, peer)
			return from + d * tg[0][0]
		if h.is_empty(): return from + d * 70.0
		var mat: String = h.collider.get_meta("mat")
		emit(h.position - Vector3(0, minf(h.position.y, 1.0), 0), "impact_1" if mat == "metal" else "impact_0", 66)
		if not Level.MATS[mat].pen or power < 0.3: return h.position
		power *= 0.65; pos = h.position; skip.append(h.rid)
	return pos

func _damage(id: int, dmg: float, by: int) -> void:
	if id == -1:
		if a.hp <= 0: return
		a.hp -= dmg; count(by, "dealt", dmg)
		if a.hp <= 0:
			emit(ai.global_position, "death", 74); a.dead_t = 25.0
			if players.has(by): players[by].kills += 1; count(by, "bell"); Net.to_peer(by, "info", ["Campanero abatido"])
		else:
			emit(ai.global_position, "flesh", 56, -1)
			if players.has(by): _ai_heard(players[by].act.global_position, 99.0)
		return
	if not players.has(id): return
	var p: Dictionary = players[id]
	if p.hp <= 0 or p.safe > 0 or (by > 0 and not duel): return
	p.hp -= dmg; count(id, "taken", dmg); count(by, "dealt", dmg)
	emit(p.act.global_position, "hurt", 60, id)
	Net.to_peer(id, "hurt", [])
	if p.hp <= 0:
		p.hp = 0.0; p.dead_t = 5.0; p.deaths += 1; count(id, "deaths")
		emit(p.act.global_position, "heavy_0", 60)
		if players.has(by): players[by].kills += 1; count(by, "rival"); Net.to_peer(by, "info", ["Rival abatido"])
		if players.size() > 1: _tell(tally(), players.values().map(func(q): return q.card))

# ---------------------------------------------------------------- sonido
## owner: quien lo produce. Lo oye en el centro, sin dirección.
func emit(pos: Vector3, snd: String, db: float, owner := 0) -> void:
	for peer in players:
		var act: Actor = players[peer].act
		if peer == owner:
			Net.to_peer(peer, "sound", [snd, -1, 0, clampf(db, 0, 90), 0, _inside(pos)])
			continue
		var r := level.propagate(pos, db, act.global_position)
		if r.db < AUDIBLE: continue
		# solo viaja lo que se percibe: rumbo en 16 pasos, planta, nivel y lo apagado que llega
		var v: Vector3 = r.from - act.global_position
		var az := posmod(roundi(atan2(v.x, -v.z) / TAU * 16.0), 16)
		var mf := _muffle(r.loss)
		Net.to_peer(peer, "sound", [snd, az, r.lvl, snappedf(r.db, 2.0), mf, _inside(pos)])
	if ai and owner != -1 and a.hp > 0 and not snd.begins_with("impact"):
		var r := level.propagate(pos, db, ai.global_position)
		if r.db > 27.0: _ai_heard(pos, r.db)

## Lo que alguien dice. Cada uno lo oye como le llega: por eso se decide aquí y no en su PC.
func recv_voice(peer: int, data: PackedByteArray) -> void:
	if not players.has(peer) or not Voice.fits(data): return
	var p: Dictionary = players[peer]
	var now := Time.get_ticks_msec() / 1000.0
	p.talk = minf(50.0, p.get("talk", 50.0) + (now - p.get("talk_t", now)) * 32.0); p.talk_t = now       # nadie puede inundar a los demás
	if p.talk < 1.0 or p.hp <= 0: return
	p.talk -= 1.0
	var pos: Vector3 = p.act.global_position
	for o in players:
		if o == peer: continue
		var act: Actor = players[o].act
		var r := level.propagate(pos, Voice.SOURCE, act.global_position)
		if r.db < Voice.FAR: continue
		var v: Vector3 = r.from - act.global_position
		Net.to_peer(o, "voice", [peer, data, snappedf(fposmod(atan2(v.x, -v.z) / TAU, 1.0), 0.01), snappedf(r.db, 0.5), _muffle(r.loss), _inside(pos)])

static func _muffle(loss: float) -> int: return 0 if loss < 5 else (1 if loss < 13 else (2 if loss < 27 else 3))

func _inside(p: Vector3) -> bool: return level.zone_of(p) != 0

# ---------------------------------------------------------------- Campanero: ciego, caza de oído
func _ai_reset() -> void:
	a = {"hp": 260.0, "dead_t": 0.0, "path": PackedVector3Array(), "i": 0, "hunt": 0.0, "wait": 1.0, "walked": 0.0, "bell": 3.0, "hit": 0.0, "wind": 0.0, "hist": [], "stuck": 0.0, "alert": 0.0}
	var best: Vector3 = Level.AI_POINTS[0]; var bd := -INF
	for q: Vector3 in Level.AI_POINTS:       # lejos, pero no en la otra punta del mapa
		var d := 99.0
		for o in players: d = minf(d, players[o].act.global_position.distance_to(q))
		d = -absf(d - 32.0) + rng.randf() * 8.0
		if d > bd: bd = d; best = q
	ai.global_position = best + Vector3(0, 0.05, 0)

func _ai_heard(pos: Vector3, db: float) -> void:
	if a.alert <= 0:
		a.alert = 6.0; emit(ai.global_position, "alert", 74, -1)
	# cuanto más flojo lo oye, peor sabe de dónde viene
	var err := clampf((45.0 - db) * 0.12, 0.0, 2.0)
	_ai_go(pos + Vector3(rng.randfn(0, err), 0, rng.randfn(0, err)))
	a.hunt = 7.0; a.wait = 0.0

## Ronda cerca de los jugadores casi siempre, para que el mapa grande no se quede vacío.
func _patrol() -> Vector3:
	var pts: Array = Level.AI_POINTS.duplicate()
	var who := []
	for o in players: if players[o].hp > 0: who.append(players[o].act.global_position)
	if who.is_empty() or rng.randf() < 0.25: return pts[rng.randi() % pts.size()]
	var c: Vector3 = who[rng.randi() % who.size()]
	pts.sort_custom(func(m, n): return m.distance_to(c) < n.distance_to(c))
	return pts[rng.randi() % 7]

func _ai_go(to: Vector3) -> void:
	a.path = level.path(ai.global_position, to); a.i = 0; a.stuck = 0.0

func _tick_ai(dt: float) -> void:
	if a.hp <= 0:
		a.dead_t -= dt
		if a.dead_t <= 0: _ai_reset()
		return
	a.alert = maxf(0, a.alert - dt); a.hunt = maxf(0, a.hunt - dt); a.hit = maxf(0, a.hit - dt); a.bell -= dt
	if a.bell <= 0:
		a.bell = rng.randf_range(4.0, 6.5) if a.hunt <= 0 else 9.0
		emit(ai.global_position, "bell", 72, -1)
	# al alcance de la mano nota a cualquiera
	var prey := 0
	for o in players:
		var q: Actor = players[o].act
		if players[o].hp > 0 and players[o].safe <= 0 and q.global_position.distance_to(ai.global_position) < 1.35 and level.clear(ai.global_position + Vector3(0, 1.3, 0), q.global_position + Vector3(0, q.h * 0.7, 0)): prey = o
	if a.wind > 0:
		a.wind -= dt
		if a.wind <= 0 and prey: _damage(prey, 45.0, -1); a.hunt = 5.0
		ai.walk(Vector2.ZERO, dt); return
	if prey and a.hit <= 0:
		a.wind = 0.4; a.hit = 1.5
		var v: Vector3 = players[prey].act.global_position - ai.global_position
		ai.yaw = atan2(v.z, v.x)
		emit(ai.global_position, "attack", 70, -1); return
	if a.i >= a.path.size():
		ai.walk(Vector2.ZERO, dt); a.wait -= dt
		if a.wait <= 0:
			a.wait = rng.randf_range(1.5, 4.0) if a.hunt <= 0 else 1.0
			if a.hunt <= 0: _ai_go(_patrol())
		return
	var to: Vector3 = a.path[a.i] - ai.global_position
	var f := Vector2(to.x, to.z)
	if f.length() < 0.22: a.i += 1; return
	ai.yaw = rotate_toward(ai.yaw, f.angle(), dt * 8.0)
	ai.walk(f.normalized() * (3.5 if a.hunt > 0 else 1.1), dt)
	for i in level.doors.size():
		var d: Dictionary = level.doors[i]
		if not d.open and absf(d.p.y - ai.global_position.y) < 1.0 and Vector2(d.p.x - ai.global_position.x, d.p.z - ai.global_position.z).length() < 0.85: toggle_door(i, -1)
	a.stuck = a.stuck + dt if ai.speed_now < 0.2 else 0.0
	if a.stuck > 1.2: a.path = PackedVector3Array(); a.stuck = 0.0
	a.walked += ai.speed_now * dt
	if a.walked > 0.85:
		a.walked = 0.0
		emit(ai.global_position, "chain_%d" % (rng.randi() % 3), 60 if a.hunt > 0 else 54, -1)
		emit(ai.global_position, "heavy_%d" % (rng.randi() % 2), 50, -1)

# ---------------------------------------------------------------- estado por jugador
## Un enemigo que no puedes ver no aparece aquí de ninguna forma.
func visible_to(peer: int) -> Array:
	var p: Dictionary = players[peer]
	var v: Actor = p.act
	var out := []
	for t in _targets():
		if t.id == peer: continue
		var show := false
		# margen de 0,12 s y 8° para que no aparezca de golpe al asomar
		for lead in [0.0, 0.12]:
			var vel: Vector3 = v.get_real_velocity() * lead
			var tv: Vector3 = (ai if t.id == -1 else players[t.id].act).get_real_velocity() * lead
			if level.sees(v.eye() + vel, v.global_position.y, v.yaw, v.half_angle() + 0.14, v.view_range() + 1.0, t.pos + tv, t.h, t.off) > 0: show = true; break
		if show:
			var act: Actor = ai if t.id == -1 else players[t.id].act
			out.append([t.id, act.kind, t.pos, act.yaw, t.h, act.lean])
	return out

func _snapshot(peer: int) -> void:
	var p: Dictionary = players[peer]
	var v: Actor = p.act
	var me := [v.global_position, v.velocity, v.h, v.lean, p.hp, p.reload > 0, p.check > 0, snappedf(p.spread, 0.1), p.dead_t, p.kills, p.deaths, p.mags, p.band, p.heal > 0]
	Net.to_peer(peer, "snap", [tick, p.ack, me, visible_to(peer) if p.hp > 0 else []])
