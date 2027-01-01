class_name GameClient extends Node3D
## Lo que ve, oye y pulsa una persona. Nunca decide nada del juego.

signal quit_game
const Voice := preload("res://src/voice.gd")
const RAYS := 512
const VIEW_MASK := Level.SOLID | Level.TREE | Level.VEG
const DELAY := 4                 # ticks de retraso con que se dibuja a los demás

var level: Level
var me: Actor
var audio: GameAudio
var voice: Voice
var cam: Camera3D
var hud: Control
var fog: ShaderMaterial
var ray_img: Image
var ray_tex: ImageTexture
var ray_buf := PackedFloat32Array()
var my_view: Figure
var items := {}                  # indice -> {n, kind}
var near_item := -1
var bodies := {}                 # id -> {node, last, a}
var snaps: Array = []
var pending: Array = []
var seq := 0
var srv_tick := 0.0
var hp := 100.0
var st := {"reload": false, "check": false, "heal": false, "mags": 2, "band": 1, "spread": 0.0, "dead": 0.0, "kills": 0, "deaths": 0}
var info := {"duel": false, "ai": true}
var msg := ""; var msg_t := 0.0
var mag_msg := ""; var mag_t := 0.0
var auto := true
var arcs: Array = []             # ayuda visual del sonido
var show_arcs := false
var hurt := 0.0
var tracers: Array = []
var menu_open := false
var aim_pt := Vector3.ZERO
var smooth_err := Vector3.ZERO
var bot: Callable                # para pruebas: sustituye al teclado
var ready_to_play := false

func _init(lv: Level) -> void: level = lv

func _ready() -> void:
	me = Actor.new(level); add_child(me); me.global_position = Vector3(-9, 0.05, 20)
	audio = GameAudio.new(); add_child(audio)
	voice = Voice.new(); add_child(voice)
	my_view = Figure.new(0, Color(0.30, 0.34, 0.22)); add_child(my_view)
	cam = Camera3D.new()
	cam.projection = Camera3D.PROJECTION_ORTHOGONAL; cam.size = 15.0; cam.near = 1.0; cam.far = 45.0
	cam.rotation.x = -PI / 2; add_child(cam); cam.current = true
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR; env.background_color = Color(0.01, 0.012, 0.016)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR; env.ambient_light_color = Color(0.62, 0.68, 0.8); env.ambient_light_energy = 0.55
	var we := WorldEnvironment.new(); we.environment = env; add_child(we)
	var sun := DirectionalLight3D.new()
	sun.rotation = Vector3(-1.25, 0.7, 0); sun.light_energy = 1.0; sun.shadow_opacity = 0.6; sun.light_color = Color(1, 0.93, 0.82); sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 60; add_child(sun)
	_make_fog()
	var cl := CanvasLayer.new(); add_child(cl)
	hud = Control.new(); hud.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT); hud.mouse_filter = Control.MOUSE_FILTER_IGNORE; cl.add_child(hud)
	hud.draw.connect(_draw_hud)
	Net.message.connect(_on_message)
	Input.mouse_mode = Input.MOUSE_MODE_HIDDEN

func _exit_tree() -> void:
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	if Net.message.is_connected(_on_message): Net.message.disconnect(_on_message)

func _make_fog() -> void:
	ray_buf.resize(RAYS); ray_buf.fill(0.0)
	ray_img = Image.create_from_data(RAYS, 1, false, Image.FORMAT_RF, ray_buf.to_byte_array())
	ray_tex = ImageTexture.create_from_image(ray_img)
	fog = ShaderMaterial.new(); fog.shader = load("res://src/fog.gdshader"); fog.render_priority = 100
	fog.set_shader_parameter("rays", ray_tex)
	var s := Level.STAIR
	fog.set_shader_parameter("stair", Vector4(s.position.x, s.position.y, s.end.x, s.end.y))
	var qm := QuadMesh.new(); qm.size = Vector2(2, 2)
	var mi := MeshInstance3D.new(); mi.mesh = qm; mi.material_override = fog; mi.extra_cull_margin = 16000
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF; mi.position.z = -5; cam.add_child(mi)

## Suministros que has visto. Se quedan dibujados hasta que ves que ya no están.
func _item_node(kind: int) -> Node3D:
	var n := Node3D.new()
	if kind == 0:
		var iron := Figure._metal(Color(0.40, 0.27, 0.13), 0.45)
		Figure._add(n, Figure._box(0.30, 0.10, 0.22), Vector3(0, 0.05, 0), Figure.cloth(Color(0.26, 0.31, 0.17)))
		for k in 3: Figure._add(n, Figure._box(0.21, 0.035, 0.05), Vector3(0.01 * k, 0.115, (k - 1) * 0.066), iron, Vector3(0, 0.08 * (k - 1), 0))
	else:
		Figure._add(n, Figure._box(0.28, 0.09, 0.2), Vector3(0, 0.045, 0), Figure.cloth(Color(0.72, 0.69, 0.60)))
		var g := Figure._metal(Color(0.12, 0.42, 0.24), 0.8)
		Figure._add(n, Figure._box(0.13, 0.01, 0.04), Vector3(0, 0.095, 0), g); Figure._add(n, Figure._box(0.04, 0.01, 0.13), Vector3(0, 0.095, 0), g)
	return n

func _near_item() -> int:
	var best := -1; var bd := 1.4
	for i in items:
		var p: Vector3 = Level.LOOT[i]
		var d := Vector2(p.x - me.global_position.x, p.z - me.global_position.z).length()
		if d < bd and absf(p.y - me.global_position.y) < 1.3 and level.clear(me.eye(), p + Vector3(0, 0.15, 0)): bd = d; best = i
	return best

# ---------------------------------------------------------------- mensajes del servidor
func _on_message(what: String, x: Array) -> void:
	match what:
		"welcome": info = x[0]; ready_to_play = true
		"snap": _on_snap(x)
		"sound":
			audio.play(x[0], x[1], x[2], x[3], x[4], x[5])
			if x[1] >= 0 and x[3] > 18: arcs.append({"az": x[1], "l": x[2], "t": 0.9, "s": clampf((x[3] - 14) / 50.0, 0.15, 1.0)})
		"voice": if x.size() == 6: voice.hear(x[0], x[1], x[2], x[3], x[4], x[5])
		"company": voice.company = x[0]
		"tracer":
			_tracer(x[0], x[1], x[2])
			if x[0] != x[1]:
				if x[2]: my_view.fired()
				else:
					for b in bodies.values(): if b.n.position.distance_to(x[0]) < 2.2: b.n.fired()
		"item":
			if items.has(x[0]): items[x[0]].n.queue_free()
			var n := _item_node(x[1]); add_child(n); n.position = Level.LOOT[x[0]]; n.rotation.y = x[0] * 1.3
			items[x[0]] = {"n": n, "kind": x[1]}
		"gone": if items.has(x[0]): items[x[0]].n.queue_free(); items.erase(x[0])
		"door": if Net.server == null: level.set_door(x[0], x[1])
		"mag": mag_msg = "Cargador %s · %d de reserva" % [x[0], x[1]]; mag_t = 3.0
		"mode": auto = x[0]; mag_msg = "Automático" if auto else "Tiro a tiro"; mag_t = 1.2
		"hurt": hurt = 1.0
		"info": msg = x[0]; msg_t = 3.0

func _on_snap(x: Array) -> void:
	if snaps.size() and x[0] <= snaps.back()[0]: return
	snaps.append(x)
	while snaps.size() > 20: snaps.pop_front()
	if absf(srv_tick - x[0]) > 20: srv_tick = x[0]
	else: srv_tick = lerpf(srv_tick, x[0], 0.1)
	var m: Array = x[2]
	var was_dead := hp <= 0
	hp = m[4]; st.reload = m[5]; st.check = m[6]; st.spread = m[7]; st.dead = m[8]; st.kills = m[9]; st.deaths = m[10]; st.mags = m[11]; st.band = m[12]; st.heal = m[13]
	while pending.size() and pending[0][0] <= x[1]: pending.pop_front()
	# parte del estado del servidor y repite lo que aún no ha confirmado
	_rec = [m, was_dead]

var _rec: Array = []
func _reconcile() -> void:
	if _rec.is_empty(): return
	var m: Array = _rec[0]; var teleport: bool = _rec[1] or hp <= 0; _rec = []
	var before := me.global_position
	me.global_position = m[0]; me.velocity = m[1]; me.h = m[2]; me.lean = m[3]
	if hp > 0:
		for p in pending: me.step(p, 1.0 / 60.0)
	var err := before - me.global_position
	smooth_err = Vector3.ZERO if teleport or err.length() > 1.5 else (smooth_err + err).limit_length(1.0)

# ---------------------------------------------------------------- bucle
func _physics_process(dt: float) -> void:
	_reconcile()
	srv_tick += 1.0
	smooth_err *= 0.85
	if hp > 0 and ready_to_play:
		var inp := _read_input()
		pending.append(inp)
		while pending.size() > 60: pending.pop_front()
		me.step(inp, dt)
		Net.send_input(pending.slice(-3))
	_cast_rays()

func _read_input() -> PackedFloat32Array:
	seq += 1
	var x := PackedFloat32Array(); x.resize(Actor.I.N)
	x[Actor.I.SEQ] = seq; x[Actor.I.TICK] = floorf(srv_tick) - DELAY
	if bot.is_valid(): bot.call(self, x); aim_pt = Vector3(x[Actor.I.AX], 0, x[Actor.I.AZ]); return x
	aim_pt = cam.project_position(get_viewport().get_mouse_position(), 20.0)
	var e := me.global_position + me.lean_off()
	x[Actor.I.AX] = aim_pt.x; x[Actor.I.AZ] = aim_pt.z
	x[Actor.I.YAW] = atan2(aim_pt.z - e.z, aim_pt.x - e.x) if Vector2(aim_pt.x - e.x, aim_pt.z - e.z).length() > 0.25 else me.yaw
	if menu_open or not get_window().has_focus(): return x
	x[Actor.I.MX] = float(_k(KEY_D)) - float(_k(KEY_A)); x[Actor.I.MZ] = float(_k(KEY_S)) - float(_k(KEY_W))
	var b := 0
	if _k(KEY_CTRL) or _k(KEY_C): b |= Actor.B.CROUCH
	if _k(KEY_SHIFT): b |= Actor.B.RUN
	if _k(KEY_Q): b |= Actor.B.LEAN_L
	if _k(KEY_E): b |= Actor.B.LEAN_R
	if _k(KEY_R): b |= Actor.B.RELOAD
	if _k(KEY_F): b |= Actor.B.USE
	if _k(KEY_B): b |= Actor.B.MODE
	if _k(KEY_H): b |= Actor.B.HEAL
	if _k(KEY_T): b |= Actor.B.CHECK
	if Input.is_mouse_button_pressed(MOUSE_BUTTON_LEFT): b |= Actor.B.FIRE
	if Input.is_mouse_button_pressed(MOUSE_BUTTON_RIGHT): b |= Actor.B.AIM
	x[Actor.I.BTN] = b
	return x

func _k(k: Key) -> bool: return Input.is_physical_key_pressed(k)

func _cast_rays() -> void:
	var eye := me.eye()
	var pad := me.half_angle() + 0.12
	var stair := level.in_stair(me.global_position)
	var hs := [eye.y]
	if stair: hs = [eye.y, 1.2, 4.2]
	for i in RAYS:
		var ang := (i + 0.5) / RAYS * TAU
		var in_cone := absf(angle_difference(me.yaw, ang)) < pad
		if not in_cone and i % 4 != 0: ray_buf[i] = ray_buf[i - 1]; continue
		var rng := me.view_range() if in_cone else 1.7
		var d := Vector3(cos(ang), 0, sin(ang)) * rng
		var best := 0.0
		for y: float in hs:
			var o := Vector3(eye.x, y, eye.z)
			var hit := level.ray(o, o + d, [], VIEW_MASK)
			if hit.is_empty(): best = maxf(best, rng)
			else:                                       # una mata deja ver su borde
				var veg: bool = hit.collider.collision_layer == Level.VEG
				best = maxf(best, maxf(1.5, o.distance_to(hit.position) + 0.5) if veg else o.distance_to(hit.position))
		ray_buf[i] = best
	ray_img.set_data(RAYS, 1, false, Image.FORMAT_RF, ray_buf.to_byte_array())
	ray_tex.update(ray_img)

func _process(dt: float) -> void:
	if not me: return
	var pos := me.global_position + smooth_err
	my_view.pose(pos, me.yaw, me.h, me.lean, dt, me.aiming, 2 if st.heal else (1 if st.reload else 0)); my_view.visible = hp > 0
	near_item = _near_item()
	var look := Vector3(aim_pt.x - pos.x, 0, aim_pt.z - pos.z)
	var lead := look.limit_length(9.0) * (0.45 if me.aiming else 0.28)
	var goal := pos + lead; goal.y = me.global_position.y + 28.0
	cam.global_position = cam.global_position.lerp(goal, 1.0 - exp(-dt * 10.0)) if cam.global_position.distance_to(goal) < 15 else goal
	cam.size = lerpf(cam.size, 15.0 if me.aiming else 12.0, 1.0 - exp(-dt * 5.0))
	var up_vis := me.global_position.y > 1.35
	for n in level.level1_nodes: n.visible = up_vis
	for i in items: items[i].n.visible = (Level.LOOT[i].y > 2.9) == up_vis
	hurt = maxf(0, hurt - dt * 1.5)
	var eye := me.eye() + smooth_err
	var pars := {"eye": eye, "feet": me.global_position.y, "yaw": me.yaw, "half_angle": me.half_angle(), "range_m": me.view_range(), "hurt": maxf(hurt, 0.6 * (1.0 - hp / 100.0))}
	for k in pars: fog.set_shader_parameter(k, pars[k])
	if level.canopy:
		for k in ["eye", "yaw", "half_angle", "range_m"]: level.canopy.set_shader_parameter(k, pars[k])
		level.canopy.set_shader_parameter("upstairs", float(up_vis))
	_draw_others(dt)
	for t in tracers.duplicate():
		t.t -= dt
		if t.t <= 0: t.n.queue_free(); tracers.erase(t)
	for r in arcs.duplicate():
		r.t -= dt
		if r.t <= 0: arcs.erase(r)
	msg_t -= dt; mag_t -= dt
	audio.update(dt, level.zone_of(me.global_position) != 0, clampf(Level.forest(Vector2(me.global_position.x, me.global_position.z)) / 6.0 + 0.4, 0, 1))
	hud.queue_redraw()

func _draw_others(dt: float) -> void:
	var at := srv_tick - DELAY
	var s0: Array = []; var s1: Array = []
	for s in snaps:
		if s[0] <= at: s0 = s
		elif s1.is_empty(): s1 = s
	if s0.is_empty(): s0 = s1
	if s0.is_empty(): return
	if s1.is_empty(): s1 = s0
	var f := clampf((at - s0[0]) / maxf(1.0, s1[0] - s0[0]), 0, 1)
	var now := {}
	for e in s1[3]:
		var p: Array = e
		for o in s0[3]:
			if o[0] == e[0]: p = o
		now[e[0]] = [e[1], p[2].lerp(e[2], f), lerp_angle(p[3], e[3], f), lerpf(p[4], e[4], f), lerpf(p[5], e[5], f)]
	for id in now:
		if not bodies.has(id):
			var n := Figure.new(now[id][0], Color(0.45, 0.25, 0.2) if now[id][0] == 0 and info.duel else (Color(0.27, 0.32, 0.36) if now[id][0] == 0 else Color(0.33, 0.3, 0.26)))
			add_child(n); bodies[id] = {"n": n, "a": 0.0}
		var e: Array = now[id]
		bodies[id].n.pose(e[1], e[2], e[3], e[4], dt)
		# el servidor lo manda con un pequeño margen; aquí se aplica el cono exacto
		var off: Vector3 = Vector3(-sin(e[2]), 0, cos(e[2])) * e[4] * 0.45
		if level.sees(me.eye(), me.global_position.y, me.yaw, me.half_angle(), me.view_range(), e[1], e[3], off) > 0: bodies[id].a = 0.12
	for id in bodies.keys():
		bodies[id].a -= dt
		bodies[id].n.visible = bodies[id].a > 0 and hp > 0
		if not now.has(id) and bodies[id].a <= 0: bodies[id].n.queue_free(); bodies.erase(id)

func _tracer(from: Vector3, to: Vector3, own: bool) -> void:
	var d := to - from
	if d.length() > 0.6:
		var bm := BoxMesh.new(); bm.size = Vector3(0.025, 0.025, d.length())
		var mi := MeshInstance3D.new(); mi.mesh = bm; mi.material_override = _glow(Color(1, 0.82, 0.45))
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(mi); mi.look_at_from_position(from + d * 0.5 + d.normalized() * 0.3, to, Vector3.UP if absf(d.normalized().y) < 0.95 else Vector3.RIGHT)
		tracers.append({"n": mi, "t": 0.045})
		var l := OmniLight3D.new(); l.omni_range = 5.0; l.light_energy = 3.0; l.light_color = Color(1, 0.75, 0.4)
		add_child(l); l.global_position = from + d.normalized() * 0.8 + Vector3.UP * 0.4; tracers.append({"n": l, "t": 0.04})
	var sp := SphereMesh.new(); sp.radius = 0.05; sp.height = 0.1
	var im := MeshInstance3D.new(); im.mesh = sp; im.material_override = _glow(Color(1, 0.9, 0.7)); add_child(im); im.global_position = to
	tracers.append({"n": im, "t": 0.08})

var _gl := {}
func _glow(c: Color) -> StandardMaterial3D:
	if not _gl.has(c):
		var m := StandardMaterial3D.new(); m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED; m.albedo_color = c; _gl[c] = m
	return _gl[c]

# ---------------------------------------------------------------- pantalla
func _draw_hud() -> void:
	var f := ThemeDB.fallback_font
	var sz := hud.size
	var dim := Color(0.82, 0.84, 0.80, 0.75)
	if hp <= 0:
		hud.draw_rect(Rect2(Vector2.ZERO, sz), Color(0, 0, 0, 0.75))
		hud.draw_string(f, Vector2(0, sz.y / 2), "Has caído. Vuelves en %d…" % ceili(st.dead), HORIZONTAL_ALIGNMENT_CENTER, sz.x, 28, Color(0.9, 0.85, 0.8))
	elif not menu_open:
		var m := hud.get_local_mouse_position()
		var gap: float = 7.0 + st.spread * 3.0 + (0.0 if me.aiming else 7.0)
		var c := Color(0.95, 0.93, 0.85, 0.3 if st.reload or st.check or st.heal else 0.9)
		for d in [Vector2.RIGHT, Vector2.LEFT, Vector2.UP, Vector2.DOWN]: hud.draw_line(m + d * gap, m + d * (gap + 7), c, 2.0, true)
		hud.draw_circle(m, 1.5, c)
		if me.crouched and me.at_cover: hud.draw_string(f, m + Vector2(18, -14), "asomado" if me.aiming else "a cubierto", HORIZONTAL_ALIGNMENT_LEFT, -1, 14, dim)
	if show_arcs:
		var c := sz / 2.0
		for r in arcs:
			var an: float = r.az / 16.0 * TAU - PI / 2
			var col := Color(1, 0.85, 0.5) if r.l == 0 else (Color(0.95, 0.95, 1) if r.l > 0 else Color(0.45, 0.65, 1))
			col.a = r.t * r.s
			hud.draw_arc(c, 210, an - 0.17, an + 0.17, 12, col, 3 + 6 * r.s, true)
			if r.l != 0: hud.draw_string(f, c + Vector2.from_angle(an) * 235 - Vector2(6, -6), "▲" if r.l > 0 else "▼", HORIZONTAL_ALIGNMENT_LEFT, -1, 16, col)
	var state := "Curándote…" if st.heal else "Recargando…" if st.reload else ("Mirando el cargador…" if st.check else (mag_msg if mag_t > 0 else ""))
	if state != "": hud.draw_string(f, Vector2(0, sz.y - 34), state, HORIZONTAL_ALIGNMENT_CENTER, sz.x, 18, dim)
	if near_item >= 0 and hp > 0 and not menu_open and items.has(near_item):
		var ip := cam.unproject_position(Level.LOOT[near_item])
		hud.draw_string(f, ip + Vector2(-100, -22), "F · coger " + ("cargador" if items[near_item].kind == 0 else "venda"), HORIZONTAL_ALIGNMENT_CENTER, 200, 16, Color(1, 0.93, 0.7))
	hud.draw_string(f, Vector2(150, sz.y - 22), "Cargadores %d · Vendas %d%s" % [st.mags, st.band, " (H para curarte)" if hp < 60 and st.band > 0 else ""], HORIZONTAL_ALIGNMENT_LEFT, -1, 16, dim)
	hud.draw_string(f, Vector2(20, sz.y - 22), "Salud %d" % ceili(hp), HORIZONTAL_ALIGNMENT_LEFT, -1, 18, dim if hp > 40 else Color(1, 0.5, 0.4))
	hud.draw_string(f, Vector2(sz.x - 320, sz.y - 22), "%s · Bajas %d · Muertes %d" % ["Duelo" if info.duel else "Cooperativo", st.kills, st.deaths], HORIZONTAL_ALIGNMENT_RIGHT, 300, 15, dim * Color(1, 1, 1, 0.8))
	if voice.company:
		var vc := Color(1, 0.85, 0.5) if voice.speaking > 0 else (dim if voice.mic and not voice.missing and voice.sound else Color(1, 0.5, 0.4))
		hud.draw_string(f, Vector2(20, sz.y - 46), voice.label(), HORIZONTAL_ALIGNMENT_LEFT, -1, 14, vc)
		if voice.speaking > 0: hud.draw_circle(Vector2(12, sz.y - 51), 4, vc)
	if msg_t > 0: hud.draw_string(f, Vector2(0, 60), msg, HORIZONTAL_ALIGNMENT_CENTER, sz.x, 22, dim)
