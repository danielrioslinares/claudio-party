class_name EarTest extends Control
## Prueba de oído: suenan pasos en una habitación y hay que señalarla en el plano.

signal closed
const ROUNDS := 10
const LISTEN := [Vector3(8, 0, 2), Vector3(11, 0, 7), Vector3(8, 3, 5), Vector3(3, 0, 7), Vector3(3, 3, 3.6)]
var level: Level
var audio: GameAudio
var ear := Vector3.ZERO
var target := 0
var n := 0; var hits := 0; var floors := 0
var t := 0.0; var left := 0
var pos := Vector3.ZERO; var vel := Vector3.ZERO
var answered := -1
var again: Button; var next: Button
var results := []
var rng := RandomNumberGenerator.new()

func _ready() -> void:
	set_anchors_and_offsets_preset(PRESET_FULL_RECT); rng.randomize()
	level = Level.new(false); add_child(level)
	audio = GameAudio.new(); add_child(audio)
	var row := HBoxContainer.new(); row.set_anchors_and_offsets_preset(PRESET_BOTTOM_WIDE); row.offset_top = -70; row.offset_bottom = -22; row.alignment = BoxContainer.ALIGNMENT_CENTER; row.add_theme_constant_override("separation", 16); add_child(row)
	again = _btn(row, "Repetir sonido", func(): left = 6)
	next = _btn(row, "Siguiente", _next)
	_btn(row, "Volver al menú", func(): closed.emit())
	for i in level.doors.size():
		if i % 2 == 0: level.set_door(i, true)
	_next.call_deferred()

func _btn(p: Node, s: String, f: Callable) -> Button:
	var b := Button.new(); b.text = s; b.custom_minimum_size = Vector2(180, 44); b.pressed.connect(f); p.add_child(b); return b

func _next() -> void:
	if n >= ROUNDS: n = 0; hits = 0; floors = 0
	n += 1; answered = -1
	ear = LISTEN[rng.randi() % LISTEN.size()]
	var here := level.zone_of(ear)
	while true:
		target = rng.randi_range(1, Level.HOUSES)
		if target != here: break
	left = 6; t = 0.6; _place()
	next.disabled = true; again.disabled = false; queue_redraw()

func _place() -> void:
	var r: Rect2 = Level.ZONES[target].r.grow(-0.9)
	var q := Vector2(rng.randf_range(r.position.x, r.end.x), rng.randf_range(r.position.y, r.end.y))
	pos = Vector3(q.x, maxi(0, Level.ZONES[target].l) * 3.0, q.y)
	if target == 5: pos = Vector3(15.2, 1.5, q.y)
	vel = Vector3(rng.randf_range(-1, 1), 0, rng.randf_range(-1, 1)).normalized() * 0.5

func _physics_process(dt: float) -> void:
	audio.update(dt, true)
	if left <= 0: return
	t -= dt
	if t > 0: return
	t = 0.48; left -= 1
	if left == 0: t = 0.3
	var r: Rect2 = Level.ZONES[target].r.grow(-0.4)
	if not r.has_point(Vector2(pos.x + vel.x, pos.z + vel.z)): vel = -vel
	pos += vel
	var s := level.surface_at(pos)
	var p := level.propagate(pos, 58, ear)
	var v: Vector3 = p.from - ear
	var mf := 0 if p.loss < 5 else (1 if p.loss < 13 else (2 if p.loss < 27 else 3))
	audio.play("step_%s_%d" % [s, rng.randi() % 3], posmod(roundi(atan2(v.x, -v.z) / TAU * 16.0), 16), p.lvl, maxf(p.db, 24), mf, true)

func _rect(i: int) -> Rect2:
	var sc := minf(size.x / 38.0, (size.y - 210) / 11.0)
	var ox := size.x / 2 - 18 * sc + (20 * sc if Level.ZONES[i].l == 1 else 0.0)
	var r: Rect2 = Level.ZONES[i].r
	return Rect2(Vector2(ox, 110) + r.position * sc, r.size * sc)

func _gui_input(e: InputEvent) -> void:
	if e is InputEventMouseButton and e.pressed and answered < 0:
		for i in range(1, Level.HOUSES + 1):
			if _rect(i).has_point(e.position): answer(i); return

func answer(i: int) -> void:
	answered = i
	if i == target: hits += 1
	if Level.ZONES[i].l == Level.ZONES[target].l: floors += 1
	next.disabled = false; next.text = "Repetir la prueba" if n >= ROUNDS else "Siguiente"; queue_redraw()

func _draw() -> void:
	var f := ThemeDB.fallback_font
	draw_rect(Rect2(Vector2.ZERO, size), Color(0.05, 0.055, 0.06))
	draw_string(f, Vector2(0, 42), "¿Dónde suenan los pasos?   %d de %d" % [n, ROUNDS], HORIZONTAL_ALIGNMENT_CENTER, size.x, 26, Color(0.9, 0.9, 0.85))
	var sub := "Ponte auriculares y pulsa la habitación. El punto azul eres tú."
	if answered >= 0: sub = ("Correcto: " if answered == target else "Era: ") + Level.ZONES[target].n + ".   Habitación %d, planta %d de %d." % [hits, floors, n]
	if n >= ROUNDS and answered >= 0: sub += "   Objetivo: 8 de 10."
	draw_string(f, Vector2(0, 72), sub, HORIZONTAL_ALIGNMENT_CENTER, size.x, 17, Color(0.7, 0.72, 0.7))
	for i in range(1, Level.HOUSES + 1):
		var r := _rect(i)
		var c := Color(0.16, 0.17, 0.18)
		if answered >= 0 and i == target: c = Color(0.2, 0.42, 0.25)
		elif i == answered: c = Color(0.45, 0.2, 0.18)
		draw_rect(r.grow(-2), c); draw_rect(r.grow(-2), Color(0.5, 0.5, 0.48), false, 1.5)
		draw_string(f, r.get_center() + Vector2(-r.size.x / 2, 6), Level.ZONES[i].n, HORIZONTAL_ALIGNMENT_CENTER, r.size.x, 15, Color(0.85, 0.85, 0.8))
	var sc := _rect(1).size.x / 10.0
	for l in 2:
		var o := Vector2(size.x / 2 - 18 * sc + 20 * sc * l, 110)
		draw_string(f, o + Vector2(0, 10.6 * sc + 14), "Planta baja" if l == 0 else "Primera planta", HORIZONTAL_ALIGNMENT_CENTER, 16 * sc, 16, Color(0.7, 0.72, 0.7))
		if roundi(ear.y / 3) == l: draw_circle(o + Vector2(ear.x, ear.z + 0.9) * sc, 7, Color(0.35, 0.6, 1))
