class_name Level extends Node3D
## Mapa: una calle con un edificio de dos plantas, campo, bosque, una cabaña y una granja. Todo sale de estos datos:
## colisiones, dibujo, zonas de sonido y rejilla de caminos de la IA.
## Ejes: x = este, z = sur, y = altura. Cada planta mide 3 m.

const SOLID := 1
const RAIL := 2          # bloquea el paso, pero no la vista ni las balas
const VEG := 4           # arbustos y trigo: tapan la vista, pero no el paso ni las balas
const TREE := 8          # troncos: tapan vista, paso y balas, pero apenas el sonido
const WORLD := Rect2(-60, -50, 132, 114)
const PATHS := [[Vector2(-12, -2), Vector2(-20, -9), Vector2(-31, -14), Vector2(-38.5, -20)], [Vector2(24, 20), Vector2(33, 27), Vector2(42.5, 32.5)]]
const FLOOR_H := 3.0
const LOW := 1.0         # altura de una cobertura baja
const STAIR := Rect2(10, 0, 6, 4)

# pen: la bala lo atraviesa · loss: decibelios que quita al sonido
const MATS := {
	"brick": {"c": Color(0.36, 0.24, 0.20), "pen": false, "loss": 26.0},
	"concrete": {"c": Color(0.42, 0.42, 0.40), "pen": false, "loss": 26.0},
	"plaster": {"c": Color(0.50, 0.47, 0.40), "pen": true, "loss": 14.0},
	"wood": {"c": Color(0.40, 0.27, 0.15), "pen": true, "loss": 9.0},
	"metal": {"c": Color(0.27, 0.33, 0.36), "pen": false, "loss": 12.0},
	"asphalt": {"c": Color(0.20, 0.20, 0.21), "pen": false, "loss": 26.0},
	"tile": {"c": Color(0.36, 0.40, 0.38), "pen": false, "loss": 22.0},
	"planks": {"c": Color(0.38, 0.28, 0.18), "pen": false, "loss": 22.0},
	"hay": {"c": Color(0.55, 0.43, 0.20), "pen": true, "loss": 4.0},
	"trunk": {"c": Color(0.42, 0.33, 0.25), "pen": false, "loss": 1.0},
	"glass": {"c": Color(0.45, 0.60, 0.60), "pen": true, "loss": 2.0},
}
const ZONES := [
	{"n": "Exterior", "l": 0, "r": Rect2(-60, -50, 132, 114)},
	{"n": "Recepción", "l": 0, "r": Rect2(6, 4, 10, 6)},
	{"n": "Pasillo", "l": 0, "r": Rect2(6, 0, 4, 4)},
	{"n": "Almacén", "l": 0, "r": Rect2(0, 5, 6, 5)},
	{"n": "Cocina", "l": 0, "r": Rect2(0, 0, 6, 5)},
	{"n": "Escalera", "l": -1, "r": STAIR},
	{"n": "Corredor", "l": 1, "r": Rect2(6, 0, 4, 10)},
	{"n": "Dormitorio", "l": 1, "r": Rect2(10, 4, 6, 6)},
	{"n": "Despacho", "l": 1, "r": Rect2(0, 0, 6, 5)},
	{"n": "Baño", "l": 1, "r": Rect2(0, 5, 6, 5)},
	{"n": "Cabaña", "l": 0, "r": Rect2(-42, -27, 7, 6)},
	{"n": "Granja", "l": 0, "r": Rect2(40, 34, 6, 8)},
	{"n": "Granero", "l": 0, "r": Rect2(46, 34, 6, 8)},
]
const SPAWNS := [Vector3(-9, 0, 20), Vector3(25, 0, 19), Vector3(-10, 0, -3), Vector3(26, 0, -3)]
const AI_POINTS := [Vector3(11, 0, 7), Vector3(3, 0, 7.5), Vector3(8, 0, 2), Vector3(3, 0, 3.4), Vector3(8, 3, 5), Vector3(13, 3, 8.6), Vector3(3, 3, 1.4), Vector3(8, 0, 14),
	Vector3(-38, 0, -19), Vector3(-38, 0, -23.4), Vector3(-26, 0, -12), Vector3(-30, 0, 6), Vector3(-6, 0, -20), Vector3(18, 0, -24), Vector3(40, 0, -12),
	Vector3(36, 0, 29), Vector3(43, 0, 38), Vector3(49, 0, 36), Vector3(14, 0, 36), Vector3(-18, 0, 38), Vector3(55, 0, 14)]
const HOUSES := 9            # las zonas 1 a 9 son el edificio principal
## Dónde pueden aparecer suministros: siempre dentro de una casa.
const LOOT := [Vector3(11, 1.0, 5.95), Vector3(7.2, 1.0, 9.25), Vector3(14.6, 0, 9.3), Vector3(0.9, 0, 9.3), Vector3(4, 1.0, 7.8), Vector3(1.1, 1.0, 4.3), Vector3(4.8, 1.0, 0.6),
	Vector3(12, 3.6, 8.2), Vector3(15.2, 3, 9.2), Vector3(2.6, 4.0, 2.45), Vector3(0.8, 3, 4.3), Vector3(1.1, 3.6, 9.1), Vector3(9.1, 4.0, 9.2),
	Vector3(-41.2, 1.0, -26.2), Vector3(-36, 1.0, -24), Vector3(-41, 0, -21.9), Vector3(40.9, 1.0, 40.8), Vector3(44.7, 0, 34.8), Vector3(47.4, 1.0, 41), Vector3(51.2, 0, 35)]

var boxes: Array = []      # {a, b, mat, lvl, rail}
var doors: Array = []      # {pos, open, lvl, axis, body, shape, mesh}
var portals: Array = []    # {p, a, b, door}
var glass_rects: Array = [Rect2(11.6, 8.2, 2.6, 1.8), Rect2(-1.6, 1.2, 1.6, 2.2)]
var level1_nodes: Array[Node3D] = []
var astar: AStar3D
var draw_meshes := true
var trees: Array = []          # [x, z, radio, copa]
var canopy: ShaderMaterial
var grid_ready := false
var _mats := {}

func _init(with_meshes := true) -> void:
	draw_meshes = with_meshes

func _ready() -> void:
	_build()

func space() -> PhysicsDirectSpaceState3D:
	return get_world_3d().direct_space_state

# ---------------------------------------------------------------- construcción
func box(x0: float, z0: float, x1: float, z1: float, y0: float, y1: float, mat: String, lvl := 0, rail := false) -> void:
	var a := Vector3(x0, y0, z0)
	var b := Vector3(x1, y1, z1)
	boxes.append({"a": a, "b": b, "mat": mat, "lvl": lvl, "rail": rail})
	var body := StaticBody3D.new()
	body.collision_layer = RAIL if rail else SOLID
	body.collision_mask = 0
	body.set_meta("mat", mat)
	var cs := CollisionShape3D.new()
	var sh := BoxShape3D.new()
	sh.size = b - a
	cs.shape = sh
	body.add_child(cs)
	body.position = (a + b) * 0.5
	add_child(body)
	if draw_meshes:
		var m := BoxMesh.new()
		m.size = b - a
		_mesh(m, body.position, mat, lvl)

func _mesh(m: Mesh, pos: Vector3, mat: String, lvl: int) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.mesh = m
	mi.material_override = material(mat)
	mi.position = pos
	add_child(mi)
	if lvl == 1:
		level1_nodes.append(mi)
	return mi

func material(mat: String) -> Material:
	if not _mats.has(mat):
		var s := StandardMaterial3D.new()
		var nt := NoiseTexture2D.new()
		nt.width = 256; nt.height = 256; nt.seamless = true
		var fn := FastNoiseLite.new()
		fn.seed = hash(mat); fn.frequency = 0.03; fn.fractal_octaves = 5
		nt.noise = fn
		var g := Gradient.new()
		g.set_color(0, Color(0.5, 0.5, 0.5)); g.set_color(1, Color(1.15, 1.15, 1.15))
		nt.color_ramp = g
		s.albedo_texture = nt
		s.albedo_color = MATS[mat].c
		s.uv1_triplanar = true; s.uv1_world_triplanar = true
		s.uv1_scale = Vector3(0.35, 0.35, 0.35) if mat != "planks" else Vector3(0.08, 0.35, 1.6)
		s.roughness = 0.95
		_mats[mat] = s
	return _mats[mat]

## Pared recta con huecos. openings: [desde, hasta, "door"|"gap"|"win", zonaA, zonaB]
func wall(vertical: bool, at: float, from: float, to: float, lvl: int, mat: String, t: float, openings := []) -> void:
	var y0 := lvl * FLOOR_H
	var y1 := y0 + FLOOR_H - (0.02 if lvl == 0 else 0.6)
	var cur := from
	for o in openings:
		_seg(vertical, at, cur, o[0], y0, y1, mat, t, lvl)
		var mid: float = (o[0] + o[1]) * 0.5
		var p := Vector3(at, y0, mid) if vertical else Vector3(mid, y0, at)
		var di := -1
		if o[2] == "win":
			_seg(vertical, at, o[0], o[1], y0, y0 + LOW, mat, t, lvl)
		elif o[2] == "door":
			di = doors.size()
			_door(p, vertical, o[1] - o[0], lvl, di)
		portals.append({"p": p, "a": o[3], "b": o[4], "door": di})
		cur = o[1]
	_seg(vertical, at, cur, to, y0, y1, mat, t, lvl)

func _seg(vertical: bool, at: float, a: float, b: float, y0: float, y1: float, mat: String, t: float, lvl: int) -> void:
	if b - a < 0.01: return
	if vertical: box(at - t, a, at + t, b, y0, y1, mat, lvl)
	else: box(a, at - t, b, at + t, y0, y1, mat, lvl)

func _door(p: Vector3, vertical: bool, w: float, lvl: int, idx: int) -> void:
	var body := StaticBody3D.new()
	body.collision_layer = SOLID; body.collision_mask = 0
	body.set_meta("mat", "wood"); body.set_meta("door", idx)
	var cs := CollisionShape3D.new()
	var sh := BoxShape3D.new()
	var size := Vector3(0.08, 2.3, w) if vertical else Vector3(w, 2.3, 0.08)
	sh.size = size
	cs.shape = sh; body.add_child(cs)
	body.position = p + Vector3(0, 1.15, 0)
	add_child(body)
	var hinge: Node3D = null
	if draw_meshes:
		hinge = Node3D.new()
		var off := Vector3(0, 0, w * 0.5) if vertical else Vector3(w * 0.5, 0, 0)
		hinge.position = body.position - off
		var mi := MeshInstance3D.new()
		var bm := BoxMesh.new(); bm.size = size
		mi.mesh = bm; mi.material_override = material("wood"); mi.position = off
		hinge.add_child(mi); add_child(hinge)
		if lvl == 1: level1_nodes.append(hinge)
	doors.append({"p": p, "open": false, "lvl": lvl, "shape": cs, "hinge": hinge})

func set_door(i: int, open: bool) -> void:
	var d: Dictionary = doors[i]
	d.open = open
	d.shape.set_deferred("disabled", open)
	if d.hinge:
		var tw := create_tween()
		tw.tween_property(d.hinge, "rotation:y", 1.45 if open else 0.0, 0.25)

func _ramp(x0: float, x1: float, z0: float, z1: float, y0: float, y1: float) -> void:
	var body := StaticBody3D.new()
	body.collision_layer = SOLID; body.collision_mask = 0
	body.set_meta("mat", "metal")
	var cs := CollisionShape3D.new()
	var sh := ConvexPolygonShape3D.new()
	var base := minf(y0, y1) - 0.3
	sh.points = PackedVector3Array([Vector3(x0, y0, z0), Vector3(x0, y0, z1), Vector3(x1, y1, z0), Vector3(x1, y1, z1),
		Vector3(x0, base, z0), Vector3(x0, base, z1), Vector3(x1, base, z0), Vector3(x1, base, z1)])
	cs.shape = sh; body.add_child(cs); add_child(body)
	if draw_meshes:
		var steps := 9
		for i in steps:
			var bm := BoxMesh.new()
			var w := (x1 - x0) / steps
			bm.size = Vector3(w * 0.9, 0.12, z1 - z0 - 0.1)
			_mesh(bm, Vector3(x0 + w * (i + 0.5), lerpf(y0, y1, (i + 0.5) / steps) - 0.06, (z0 + z1) * 0.5), "metal", 0)

func _build() -> void:
	# suelo de la calle y límites
	_ground()
	for r in [[-61, -51, -60, 65], [72, -51, 73, 65], [-60, -51, 72, -50], [-60, 64, 72, 65]]:
		_hidden_box(r[0], r[1], r[2], r[3])
	# suelos interiores (láminas finas, para que cambie el sonido y el color)
	box(0, 0, 6, 5, 0, 0.02, "tile"); box(6, 0, 10, 4, 0, 0.02, "concrete")
	box(0, 5, 6, 10, 0, 0.02, "concrete"); box(6, 4, 16, 10, 0, 0.02, "tile"); box(10, 2, 11.5, 4, 0, 0.02, "concrete")
	# planta baja, fachada de ladrillo
	wall(false, 10, 0, 16, 0, "brick", 0.15, [[2.0, 4.0, "win", 3, 0], [8.5, 9.7, "door", 1, 0], [12.0, 14.0, "win", 1, 0]])
	wall(false, 0, 0, 16, 0, "brick", 0.15, [[2.0, 3.1, "door", 4, 0]])
	wall(true, 0, 0, 10, 0, "brick", 0.15, [[1.5, 3.0, "win", 4, 0]])
	wall(true, 16, 0, 10, 0, "brick", 0.15, [[6.0, 8.0, "win", 1, 0]])
	# planta baja, interior
	wall(true, 6, 0.15, 9.85, 0, "plaster", 0.08, [[1.4, 2.5, "door", 4, 2], [7.0, 8.1, "door", 3, 1]])
	wall(false, 5, 0.15, 5.92, 0, "plaster", 0.08, [[2.2, 3.3, "gap", 4, 3]])
	wall(false, 4, 6.08, 16, 0, "plaster", 0.08, [[7.4, 8.6, "gap", 2, 1]])
	wall(true, 10, 0.15, 3.92, 0, "concrete", 0.1, [[2.5, 3.6, "door", 2, 5]])
	# primera planta: forjado de hormigón con el hueco de la escalera
	box(0, 0, 10, 10, 2.99, 3.0, "planks", 1); box(10, 4, 16, 10, 2.99, 3.0, "planks", 1)
	box(0, 0, 10, 10, 2.8, 2.985, "concrete", 1); box(10, 4, 16, 10, 2.8, 2.985, "concrete", 1)
	wall(false, 10, 0, 16, 1, "brick", 0.15); wall(false, 0, 0, 16, 1, "brick", 0.15)
	wall(true, 0, 0, 10, 1, "brick", 0.15); wall(true, 16, 0, 10, 1, "brick", 0.15)
	wall(true, 6, 0.15, 9.85, 1, "plaster", 0.08, [[2.6, 3.7, "door", 8, 6], [8.0, 9.1, "door", 9, 6]])
	wall(false, 5, 0.15, 5.92, 1, "plaster", 0.08)
	wall(false, 4, 10, 16, 1, "plaster", 0.08)
	wall(true, 10, 0.15, 9.85, 1, "plaster", 0.1, [[0.5, 1.6, "gap", 6, 5], [6.0, 7.1, "door", 7, 6]])
	# escalera: tramo sur sube al rellano, tramo norte sube a la primera planta
	_ramp(11.5, 14.5, 2.05, 3.92, 0.0, 1.5)
	box(14.5, 0.15, 15.85, 3.92, 1.3, 1.5, "metal")
	_ramp(11.5, 14.5, 0.15, 1.95, 3.0, 1.5)
	box(11.5, 0.15, 14.5, 1.95, 0, 1.15, "concrete")
	box(10.1, 0.15, 11.5, 1.95, 0, 2.98, "concrete")
	box(10.1, 0.15, 11.5, 1.95, 2.98, 3.0, "metal", 1)
	box(10.1, 1.95, 14.5, 2.05, 0, 4.1, "metal", 0, true)
	# interior: coberturas
	box(9.6, 5.6, 12.6, 6.3, 0, LOW, "wood"); box(14.6, 4.2, 15.7, 5.0, 0, 2.2, "wood")
	box(6.6, 8.9, 7.8, 9.6, 0, LOW, "wood")
	box(0.4, 5.3, 1.2, 8.0, 0, 2.2, "metal"); box(3.4, 7.4, 4.6, 8.2, 0, LOW, "wood")
	box(0.3, 3.9, 1.9, 4.7, 0, LOW, "metal"); box(3.9, 0.3, 5.7, 0.9, 0, LOW, "metal")
	box(11.0, 7.6, 13.0, 8.9, 3, 3.0 + LOW * 0.6, "wood", 1); box(14.9, 4.4, 15.7, 6.0, 3, 5.1, "wood", 1)
	box(1.6, 2.0, 3.6, 2.9, 3, 3 + LOW, "wood", 1); box(0.3, 8.6, 1.9, 9.7, 3, 3.6, "tile", 1)
	box(8.6, 8.8, 9.7, 9.6, 3, 3 + LOW, "wood", 1)
	# calle: coches, barreras, sacos y un contenedor
	for c in [[-4.0, 13.0, 0.2, 14.9], [18.5, 14.6, 22.7, 16.5]]:
		box(c[0], c[1], c[2], c[3], 0.15, LOW, "metal"); box(c[0] + 1.1, c[1] + 0.15, c[2] - 1.0, c[3] - 0.15, LOW, 1.45, "glass")
	box(5.0, 13.4, 7.6, 13.9, 0, LOW, "concrete"); box(10.6, 13.4, 13.2, 13.9, 0, LOW, "concrete")
	box(2.4, 18.2, 5.0, 18.7, 0, LOW, "concrete"); box(12.0, 19.0, 14.6, 19.5, 0, LOW, "concrete")
	box(17.6, 9.0, 19.6, 10.4, 0, 1.6, "metal"); box(-6.4, 6.0, -5.4, 8.6, 0, LOW, "wood")
	box(-8.6, 17.4, -6.6, 18.0, 0, LOW, "wood"); box(22.6, 20.6, 23.2, 22.8, 0, LOW, "wood")
	box(20.6, 3.0, 23.2, 3.6, 0, LOW, "concrete"); box(-9.4, 1.6, -6.8, 2.2, 0, LOW, "concrete")
	_cabin(); _farm(); _nature()
	if draw_meshes:
		for r: Rect2 in glass_rects: _shards(r)

func _shards(r: Rect2) -> void:
	var rng := RandomNumberGenerator.new(); rng.seed = 5
	for i in 45:
		var bm := BoxMesh.new()
		bm.size = Vector3(rng.randf_range(0.04, 0.14), 0.01, rng.randf_range(0.03, 0.09))
		var mi := _mesh(bm, Vector3(rng.randf_range(r.position.x, r.end.x), 0.035, rng.randf_range(r.position.y, r.end.y)), "glass", 0)
		mi.rotation.y = rng.randf() * TAU

# ---------------------------------------------------------------- campo y bosque
static func yard(q: Vector2) -> bool: return q.x > -13 and q.x < 28 and q.y > -4 and q.y < 25

## Mayor que 0 dentro del bosque. La misma fórmula está en ground.gdshader.
static func forest(q: Vector2) -> float:
	return maxf(-8.0 - q.y, -18.0 - q.x) + 2.0 * sin(q.x * 0.21) + 1.5 * sin(q.y * 0.17 + 1.0)

static func path_dist(q: Vector2) -> float:
	var d := INF
	for line in PATHS:
		for i in line.size() - 1: d = minf(d, q.distance_to(Geometry2D.get_closest_point_to_segment(q, line[i], line[i + 1])))
	return d

func _hidden_box(x0: float, z0: float, x1: float, z1: float) -> void:
	var keep := draw_meshes
	draw_meshes = false; box(x0, z0, x1, z1, 0, 5, "wood", 0, true); draw_meshes = keep

func _ground() -> void:
	var keep := draw_meshes
	draw_meshes = false; box(-75, -65, 87, 79, -0.5, 0, "asphalt"); draw_meshes = keep
	if not draw_meshes: return
	var pm := PlaneMesh.new(); pm.size = Vector2(162, 144)
	var mi := MeshInstance3D.new(); mi.mesh = pm; mi.position = Vector3(6, 0, 7)
	var m := ShaderMaterial.new(); m.shader = load("res://src/ground.gdshader")
	for k in [["fine", 0.06, 6], ["broad", 0.012, 4]]:
		var nt := NoiseTexture2D.new(); nt.width = 512; nt.height = 512; nt.seamless = true; nt.generate_mipmaps = true
		var fn := FastNoiseLite.new(); fn.seed = hash(k[0]); fn.frequency = k[1]; fn.fractal_octaves = k[2]; nt.noise = fn
		m.set_shader_parameter(k[0], nt)
	mi.material_override = m; add_child(mi)

func _cabin() -> void:
	wall(false, -21, -42, -35, 0, "wood", 0.13, [[-39.1, -37.9, "door", 10, 0]])
	wall(false, -27, -42, -35, 0, "wood", 0.13)
	wall(true, -42, -27, -21, 0, "wood", 0.13, [[-25, -23.6, "win", 10, 0]])
	wall(true, -35, -27, -21, 0, "wood", 0.13, [[-25.2, -22.9, "win", 10, 0]])
	box(-42, -27, -35, -21, 0, 0.02, "planks")
	box(-41.8, -26.8, -40.4, -25.7, 0, LOW, "wood"); box(-39.6, -26.8, -38, -26, 0, 2.2, "wood")
	box(-36.6, -24.6, -35.2, -23.5, 0, LOW, "wood"); box(-41.8, -23.3, -40.9, -22.4, 0, 0.5, "wood")
	box(-34.6, -21.6, -32.9, -20.6, 0, LOW, "hay")   # leña apilada

func _farm() -> void:
	wall(false, 34, 40, 52, 0, "brick", 0.15, [[42.0, 43.2, "door", 11, 0], [48.2, 50.2, "win", 12, 0]])
	wall(false, 42, 40, 52, 0, "brick", 0.15, [[42.4, 44.2, "win", 11, 0]])
	wall(true, 40, 34, 42, 0, "brick", 0.15, [[36.5, 38.2, "win", 11, 0]])
	wall(true, 52, 34, 42, 0, "brick", 0.15, [[38.8, 40.0, "door", 12, 0]])
	wall(true, 46, 34.15, 41.85, 0, "plaster", 0.08, [[37.4, 38.6, "door", 11, 12]])
	box(40, 34, 46, 42, 0, 0.02, "tile"); box(46, 34, 52, 42, 0, 0.02, "planks")
	box(40.3, 40.3, 41.7, 41.7, 0, LOW, "wood"); box(43.2, 36.4, 45.2, 37.4, 0, LOW, "wood"); box(40.3, 34.4, 41.2, 35.9, 0, 2.1, "wood")
	box(46.8, 40.4, 48.6, 41.6, 0, LOW, "hay"); box(48.9, 36.4, 50.4, 37.6, 0, LOW, "hay")
	for b in [[33.5, 38.4], [36.2, 43.2], [30.6, 45.5], [55.4, 36.0], [57.0, 41.6], [20.5, 34.5], [6.0, 32.4], [-8.4, 36.4]]:
		box(b[0], b[1], b[0] + 1.6, b[1] + 1.1, 0, LOW, "hay")
	# cercas con huecos para pasar
	for f in [[-4, 29.4, 6, 29.5], [8, 29.4, 18, 29.5], [27.9, 34, 28, 44], [27.9, 46.5, 28, 56]]:
		box(f[0], f[1], f[2], f[3], 0.35, LOW, "wood")

func _free(q: Vector2, m: float) -> bool:
	if yard(q) or (q.y > 10.5 and q.y < 22.5) or path_dist(q) < m + 1.4: return false
	if Rect2(-45, -30, 13, 12).grow(m).has_point(q) or Rect2(37, 31, 18, 14).grow(m).has_point(q): return false
	for s: Vector3 in SPAWNS + AI_POINTS:
		if Vector2(s.x, s.z).distance_to(q) < m + 1.2: return false
	for b in boxes:
		if b.b.y > 0.1 and not b.rail and Rect2(b.a.x, b.a.z, b.b.x - b.a.x, b.b.z - b.a.z).grow(m).has_point(q): return false
	return true

func _body(layer: int, mat: String) -> StaticBody3D:
	var b := StaticBody3D.new(); b.collision_layer = layer; b.collision_mask = 0; b.set_meta("mat", mat); add_child(b); return b

func _shape(b: StaticBody3D, sh: Shape3D, p: Vector3) -> void:
	var c := CollisionShape3D.new(); c.shape = sh; c.position = p; b.add_child(c)

## Misma semilla en todos los PC: el bosque es idéntico para servidor y clientes.
func _nature() -> void:
	var rng := RandomNumberGenerator.new(); rng.seed = 2033
	var wood := _body(TREE, "trunk")
	for tries in 2600:
		var q := Vector2(rng.randf_range(-59, 71), rng.randf_range(-49, 63))
		var f := forest(q)
		var rad := rng.randf_range(0.2, 0.42)
		var crown := rng.randf_range(1.5, 2.5)
		if f < 0 and rng.randf() > 0.018: continue
		if f >= 0 and f < 3 and rng.randf() > 0.5: continue
		var gap := 2.5 if f > 0 else 5.0
		var ok := true
		for t in trees:
			if absf(t[0] - q.x) < gap and absf(t[1] - q.y) < gap: ok = false; break
		if not ok or not _free(q, 0.6): continue
		trees.append([q.x, q.y, rad, crown])
		var c := CylinderShape3D.new(); c.radius = rad; c.height = 5.0
		_shape(wood, c, Vector3(q.x, 2.5, q.y))
	var veg := _body(VEG, "leaf")
	var bushes: Array[Transform3D] = []
	for i in 420:
		var q := Vector2(rng.randf_range(-58, 70), rng.randf_range(-48, 62))
		var w := rng.randf_range(1.1, 2.0)
		if (forest(q) < 0 and i % 4 != 0) or not _free(q, w * 0.5): continue
		var sh := CylinderShape3D.new(); sh.radius = w * 0.42; sh.height = 1.2
		_shape(veg, sh, Vector3(q.x, 0.6, q.y))
		bushes.append(Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(w, 1.0, w)), Vector3(q.x, 0, q.y)))
	# trigal: agachado dentro no te ven, y tú solo ves a un paso
	var corn: Array[Transform3D] = []
	var bx := BoxShape3D.new(); bx.size = Vector3(0.96, 1.25, 0.96)
	for ix in 20:
		for iz in 13:
			var p := Vector3(5.0 + ix, 0, 42.0 + iz)
			if (ix == 6 or iz == 6): continue          # dos pasillos en cruz
			_shape(veg, bx, p + Vector3(0, 0.62, 0))
			for k in 5: corn.append(Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(1, rng.randf_range(0.85, 1.1), 1)), p + Vector3(rng.randf_range(-0.45, 0.45), 0, rng.randf_range(-0.45, 0.45))))
	if draw_meshes: _draw_nature(rng, bushes, corn)

## Reparte por parcelas, para no dibujar lo que queda fuera de la pantalla.
func _multi(m: Mesh, mat: Material, xs: Array[Transform3D], shadow := true) -> void:
	var cells := {}
	for t in xs:
		var k := Vector2i((t.origin.x + 200) / 22.0, (t.origin.z + 200) / 22.0)
		if not cells.has(k): cells[k] = [] as Array[Transform3D]
		cells[k].append(t)
	for k in cells: _multi1(m, mat, cells[k], shadow)

func _multi1(m: Mesh, mat: Material, xs: Array[Transform3D], shadow := true) -> void:
	var mm := MultiMesh.new(); mm.transform_format = MultiMesh.TRANSFORM_3D; mm.mesh = m; mm.instance_count = xs.size()
	for i in xs.size(): mm.set_instance_transform(i, xs[i])
	var n := MultiMeshInstance3D.new(); n.multimesh = mm; n.material_override = mat
	n.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if shadow else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(n)

## Hojas sueltas en racimo: cada una es un rombo doblado que sale del centro.
static func leaf_mesh(n: int, r0: float, r1: float, y0: float, y1: float, w: float, seed_: int, tone: Color) -> ArrayMesh:
	var g := RandomNumberGenerator.new(); g.seed = seed_
	var st := SurfaceTool.new(); st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for i in n:
		var a := (i + g.randf()) * TAU * 0.382
		var k := float(i) / n
		var d := Vector3(cos(a), 0, sin(a)); var s := Vector3(-d.z, 0, d.x) * w * g.randf_range(0.6, 1.2)
		var out := lerpf(r1, r0 + (r1 - r0) * 0.35, k) * g.randf_range(0.75, 1.0)
		var y := lerpf(y0, y1, k)
		var p0 := d * r0 + Vector3(0, y + 0.12, 0); var p1 := d * out + Vector3(0, y - 0.22, 0); var m := d * (r0 + out) * 0.5 + Vector3(0, y + 0.1, 0)
		var c := tone * g.randf_range(0.65, 1.25); c.a = 1
		for t in [[p0, m - s, p1], [p0, p1, m + s]]:
			for v in t: st.set_color(c * (1.15 if v == p1 else 0.8)); st.set_normal((Vector3.UP + d * 0.5).normalized()); st.add_vertex(v)
	return st.commit()

func _draw_nature(rng: RandomNumberGenerator, bushes: Array[Transform3D], corn: Array[Transform3D]) -> void:
	canopy = ShaderMaterial.new(); canopy.shader = load("res://src/canopy.gdshader")
	var leaf := StandardMaterial3D.new(); leaf.vertex_color_use_as_albedo = true; leaf.cull_mode = BaseMaterial3D.CULL_DISABLED; leaf.roughness = 1.0
	var trunks: Array[Transform3D] = []; var tops: Array[Array] = [[], [], []]; var roots: Array[Transform3D] = []
	for t in trees:
		var b := Basis(Vector3.UP, rng.randf() * TAU)
		trunks.append(Transform3D(b.scaled(Vector3(t[2], 1, t[2])), Vector3(t[0], 1.3, t[1])))
		roots.append(Transform3D(b.scaled(Vector3(t[2], 1, t[2])), Vector3(t[0], 0.04, t[1])))
		tops[rng.randi() % 3].append(Transform3D(b.scaled(Vector3(t[3], 1, t[3])), Vector3(t[0], 4.5, t[1])))
	# bosque cerrado más allá del límite, solo como decorado
	for i in 520:
		var q := Vector2(rng.randf_range(-74, 86), rng.randf_range(-64, 78))
		if WORLD.grow(0.8).has_point(q): continue
		tops[i % 3].append(Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(2.4, 1, 2.4)), Vector3(q.x, 4.5, q.y)))
	var cy := CylinderMesh.new(); cy.top_radius = 0.82; cy.bottom_radius = 1.0; cy.height = 2.6; cy.radial_segments = 9; cy.rings = 1
	_multi(cy, material("trunk"), trunks)
	_multi(leaf_mesh(7, 0.6, 2.1, 0.0, 0.05, 0.35, 9, Color(0.24, 0.17, 0.11)), leaf, roots, false)
	for i in 3:
		var xs: Array[Transform3D] = []; xs.assign(tops[i])
		_multi(leaf_mesh(140, 0.05, 1.0, 0.0, 2.2, 0.062, 20 + i, [Color(0.13, 0.22, 0.12), Color(0.17, 0.24, 0.11), Color(0.22, 0.21, 0.10)][i]), canopy, xs)
	_multi(leaf_mesh(110, 0.03, 0.55, 0.35, 1.15, 0.042, 31, Color(0.20, 0.31, 0.14)), leaf, bushes)
	_multi(leaf_mesh(9, 0.0, 0.34, 0.7, 1.2, 0.035, 41, Color(0.62, 0.50, 0.24)), leaf, corn)
	var tufts: Array[Transform3D] = []; var litter: Array[Transform3D] = []
	for i in 7000:
		var q := Vector2(rng.randf_range(-60, 72), rng.randf_range(-50, 64))
		if yard(q) or (q.y > 11 and q.y < 22) or path_dist(q) < 1.4 or zone_of(Vector3(q.x, 0, q.y)) != 0: continue
		var tr := Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3.ONE * rng.randf_range(0.6, 1.3)), Vector3(q.x, 0, q.y))
		if forest(q) > 0: litter.append(tr)
		else: tufts.append(tr)
	_multi(leaf_mesh(9, 0.0, 0.30, 0.10, 0.3, 0.028, 51, Color(0.30, 0.36, 0.17)), leaf, tufts, false)
	_multi(leaf_mesh(8, 0.06, 0.42, 0.24, 0.26, 0.05, 61, Color(0.36, 0.24, 0.12)), leaf, litter, false)

# ---------------------------------------------------------------- consultas
func in_stair(p: Vector3) -> bool:
	return STAIR.has_point(Vector2(p.x, p.z)) and p.y < 5.0

func zone_of(p: Vector3) -> int:
	if in_stair(p): return 5
	var l := 1 if p.y > 1.4 else 0
	var q := Vector2(p.x, p.z)
	for i in range(1, ZONES.size()):
		if ZONES[i].l == l and ZONES[i].r.has_point(q): return i
	return 0

func surface_at(p: Vector3) -> String:
	var q := Vector2(p.x, p.z)
	if p.y < 0.5:
		for r: Rect2 in glass_rects:
			if r.has_point(q): return "glass"
	match zone_of(p):
		0:
			if q.y > 12 and q.y < 21: return "concrete"
			if yard(q) or path_dist(q) < 1.3: return "dirt"
			return "leaves" if forest(q) > 0 else "grass"
		10, 12: return "wood"
		11: return "tile"
		1, 4: return "tile"
		5: return "metal"
		6, 7, 8: return "wood"
		9: return "tile"
	return "concrete"

func ray(from: Vector3, to: Vector3, exclude: Array[RID] = [], mask := SOLID | TREE) -> Dictionary:
	var q := PhysicsRayQueryParameters3D.create(from, to, mask, exclude)
	q.hit_from_inside = false
	return space().intersect_ray(q)

func in_veg(p: Vector3) -> bool:
	var q := PhysicsPointQueryParameters3D.new(); q.position = p + Vector3(0, 0.5, 0); q.collision_mask = VEG
	return space().intersect_point(q, 1).size() > 0

func clear(from: Vector3, to: Vector3) -> bool:
	return ray(from, to).is_empty()

## Como clear, pero también tapan los arbustos y el trigo. Desde dentro de una mata sí se ve hacia fuera.
func in_sight(from: Vector3, to: Vector3) -> bool:
	return ray(from, to, [], SOLID | TREE | VEG).is_empty()

## Regla de visión única para servidor y cliente. Devuelve qué parte se ve: 0 nada, 1 cabeza, 2 torso.
func sees(eye: Vector3, feet_y: float, yaw: float, half: float, rng: float, t_pos: Vector3, t_h: float, t_off := Vector3.ZERO) -> int:
	var d := Vector2(t_pos.x + t_off.x - eye.x, t_pos.z + t_off.z - eye.z)
	var dist := d.length()
	if dist > rng or absf(t_pos.y - feet_y) > 1.65: return 0
	if dist > 1.5 and absf(angle_difference(yaw, d.angle())) > half: return 0
	var mask := SOLID | TREE if dist < 1.5 else SOLID | TREE | VEG
	if ray(eye, t_pos + Vector3(0, t_h * 0.55, 0) + t_off * 0.5, [], mask).is_empty(): return 2
	if ray(eye, t_pos + Vector3(0, t_h - 0.1, 0) + t_off, [], mask).is_empty(): return 1
	return 0

# ---------------------------------------------------------------- sonido
## Calcula cómo llega un sonido: directo a través de paredes, o doblando por puertas y huecos.
## Devuelve {db, loss, from, lvl}; db es el nivel recibido.
func propagate(src: Vector3, src_db: float, dst: Vector3) -> Dictionary:
	var a := src + Vector3(0, 1.0, 0)
	var b := dst + Vector3(0, 1.3, 0)
	var loss := 0.0
	var from := a
	var skip: Array[RID] = []
	for i in 6:
		var h := ray(from, b, skip, SOLID)
		if h.is_empty(): break
		loss += MATS[h.collider.get_meta("mat")].loss
		skip.append(h.rid)
	var best := {"db": src_db - _spread(a.distance_to(b)) - loss, "loss": loss, "from": a}
	if loss > 5.0:
		var viap := _portal_path(a, zone_of(src), b, zone_of(dst))
		if not viap.is_empty():
			var db: float = src_db - _spread(viap.dist) - viap.loss - 1.5 * viap.bends
			if db > best.db: best = {"db": db, "loss": viap.loss + 2.0 * viap.bends, "from": viap.from}
	var dy := src.y - dst.y
	best["lvl"] = 1 if dy > 1.2 else (-1 if dy < -1.2 else 0)
	return best

func _spread(d: float) -> float:
	return 20.0 * log(maxf(d, 1.0)) / log(10.0)

func _portal_path(a: Vector3, za: int, b: Vector3, zb: int) -> Dictionary:
	if za == zb: return {}
	var n := portals.size()
	var cost := PackedFloat32Array(); cost.resize(n); cost.fill(INF)
	var dist := PackedFloat32Array(); dist.resize(n)
	var loss := PackedFloat32Array(); loss.resize(n)
	var bends := PackedInt32Array(); bends.resize(n)
	var prev := PackedInt32Array(); prev.resize(n); prev.fill(-1)
	var done := {}
	for i in n:
		var p: Dictionary = portals[i]
		if p.a == za or p.b == za:
			dist[i] = a.distance_to(p.p + Vector3.UP); loss[i] = _door_loss(p); bends[i] = 1
			cost[i] = dist[i] + loss[i]
	while true:
		var u := -1
		for i in n:
			if not done.has(i) and cost[i] < INF and (u < 0 or cost[i] < cost[u]): u = i
		if u < 0: break
		done[u] = true
		for v in n:
			if done.has(v): continue
			var pu: Dictionary = portals[u]; var pv: Dictionary = portals[v]
			if not (pu.a == pv.a or pu.a == pv.b or pu.b == pv.a or pu.b == pv.b): continue
			var d: float = pu.p.distance_to(pv.p)
			var c := cost[u] + d + _door_loss(pv) + 2.0
			if c < cost[v]:
				cost[v] = c; dist[v] = dist[u] + d; loss[v] = loss[u] + _door_loss(pv); bends[v] = bends[u] + 1; prev[v] = u
	var e := -1
	var ec := INF
	for i in n:
		if portals[i].a != zb and portals[i].b != zb: continue
		var c: float = cost[i] + b.distance_to(portals[i].p + Vector3.UP)
		if c < ec: ec = c; e = i
	if e < 0: return {}
	var total: float = dist[e] + b.distance_to(portals[e].p + Vector3.UP)
	var near: Vector3 = portals[e].p
	if Vector2(near.x - b.x, near.z - b.z).length() < 0.7:
		near = portals[prev[e]].p if prev[e] >= 0 else a   # estás en el umbral: manda lo que hay detrás
	return {"dist": total, "loss": loss[e], "bends": bends[e], "from": near}

func _door_loss(p: Dictionary) -> float:
	return 12.0 if p.door >= 0 and not doors[p.door].open else 0.0

# ---------------------------------------------------------------- caminos de la IA
const CELL := 0.5
static func _pid(ix: int, l: int, iz: int) -> int: return ((ix + 200) * 400 + iz + 200) * 2 + l

## Tarda en un mapa grande, así que la partida lo lanza en otro hilo; la IA espera a grid_ready.
func build_paths() -> void:
	var g := AStar3D.new()
	var x0 := int(WORLD.position.x / CELL); var x1 := int(WORLD.end.x / CELL)
	var z0 := int(WORLD.position.y / CELL); var z1 := int(WORLD.end.y / CELL)
	g.reserve_space((x1 - x0) * (z1 - z0) + 800)
	var no := {}
	for b in boxes:                              # marca las celdas que ocupa cada caja
		if b.rail: continue
		for l in 2:
			var y := l * FLOOR_H
			if b.b.y <= y + 0.3 or b.a.y >= y + 1.6: continue
			_mark(no, l, b.a.x - 0.24, b.b.x + 0.24, b.a.z - 0.24, b.b.z + 0.24)
	for t in trees: _mark(no, 0, t[0] - t[2] - 0.3, t[0] + t[2] + 0.3, t[1] - t[2] - 0.3, t[1] + t[2] + 0.3)
	for ix in range(x0, x1):
		for iz in range(z0, z1):
			var x := ix * CELL + 0.25
			var z := iz * CELL + 0.25
			var home := x > 0 and x < 16 and z > 0 and z < 10
			var stair := STAIR.has_point(Vector2(x, z))
			for l in (2 if home else 1):
				var y := _walk_y(x, z, l) if home else 0.0
				if y < -0.5 or (_blocked(x, y, z) if stair else no.has(_pid(ix, l, iz))): continue
				g.add_point(_pid(ix, l, iz), Vector3(x, y, z))
	for ix in range(x0, x1):
		for iz in range(z0, z1):
			var x := ix * CELL + 0.25
			var z := iz * CELL + 0.25
			var home := x > -1 and x < 17 and z > -1 and z < 11
			for l in (2 if home else 1):
				var id := _pid(ix, l, iz)
				if not g.has_point(id): continue
				if not home:
					for d in [[1, 0], [0, 1], [1, 1], [1, -1]]:
						var o := _pid(ix + d[0], 0, iz + d[1])
						if g.has_point(o) and (d[0] == 0 or d[1] == 0 or (g.has_point(_pid(ix + d[0], 0, iz)) and g.has_point(_pid(ix, 0, iz + d[1])))): g.connect_points(id, o)
					continue
				var pa := g.get_point_position(id)
				for dl in 2:
					for d in [[1, 0], [0, 1], [1, 1], [1, -1], [-1, 0], [0, -1]]:
						var o := _pid(ix + d[0], dl, iz + d[1])
						if not g.has_point(o): continue
						if d[0] != 0 and d[1] != 0 and not (g.has_point(_pid(ix + d[0], l, iz)) and g.has_point(_pid(ix, l, iz + d[1]))): continue
						var pb := g.get_point_position(o)
						if absf(pa.y - pb.y) > 0.4: continue
						# el pasamanos separa los dos tramos salvo en el rellano
						if in_stair(pa) and in_stair(pb) and (pa.z - 2.0) * (pb.z - 2.0) < 0 and minf(pa.x, pb.x) < 14.5: continue
						g.connect_points(id, o)
	astar = g
	grid_ready = true

func _mark(no: Dictionary, l: int, ax: float, bx: float, az: float, bz: float) -> void:
	for ix in range(ceili((ax - 0.25) / CELL), floori((bx - 0.25) / CELL) + 1):
		for iz in range(ceili((az - 0.25) / CELL), floori((bz - 0.25) / CELL) + 1): no[_pid(ix, l, iz)] = true

func _walk_y(x: float, z: float, l: int) -> float:
	var inside := x > 0 and x < 16 and z > 0 and z < 10
	if STAIR.has_point(Vector2(x, z)):
		if x > 14.5: return 1.5 if l == 0 else -1.0
		if z > 2.0: return (0.0 if x < 11.5 else (x - 11.5) * 0.5) if l == 0 else -1.0
		return (3.0 if x < 11.5 else 3.0 - (x - 11.5) * 0.5) if l == 1 else -1.0
	if l == 0: return 0.0
	return 3.0 if inside else -1.0

func _blocked(x: float, y: float, z: float) -> bool:
	var m := 0.24
	for b in boxes:
		if b.rail: continue
		if b.b.y <= y + 0.3 or b.a.y >= y + 1.6: continue
		if x > b.a.x - m and x < b.b.x + m and z > b.a.z - m and z < b.b.z + m: return true
	return false

func path(from: Vector3, to: Vector3) -> PackedVector3Array:
	if not grid_ready: return PackedVector3Array()
	return astar.get_point_path(astar.get_closest_point(from), astar.get_closest_point(to))
