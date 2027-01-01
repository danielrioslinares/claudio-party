class_name Figure extends Node3D
## Cuerpo animado, hecho por código. Mira hacia +X. Las piernas siguen el movimiento real y las manos agarran el arma.

static var _mats := {}
var kind := 0
var hips := Node3D.new()
var chest := Node3D.new()
var head := Node3D.new()
var gun := Node3D.new()
var mag: Node3D
var legs := []                   # por lado: {thigh, shin, boot}
var arms := []                   # por lado: {up, low, hand}
var phase := 0.0
var last := Vector3.INF
var vel := Vector3.ZERO
var kick := 0.0
var aim := 0.0
var work := 0.0                  # segundos de recarga o cura transcurridos
var clock := 0.0

static func cloth(c: Color, pattern := 0.0) -> StandardMaterial3D:
	var key := [c, pattern]
	if _mats.has(key): return _mats[key]
	var m := StandardMaterial3D.new(); m.albedo_color = Color.WHITE; m.roughness = 0.95
	var nt := NoiseTexture2D.new(); nt.width = 128; nt.height = 128; nt.seamless = true
	var fn := FastNoiseLite.new(); fn.seed = hash(str(key)); fn.frequency = 0.035; fn.fractal_octaves = 4; nt.noise = fn
	var g := Gradient.new()
	if pattern > 0:                # manchas de camuflaje
		g.interpolation_mode = Gradient.GRADIENT_INTERPOLATE_CONSTANT
		g.offsets = [0.0, 0.42, 0.55, 0.68]
		g.colors = [c.darkened(pattern), c, c.lerp(Color(0.36, 0.28, 0.18), 0.6), c.lightened(pattern * 0.4)]
	else: g.offsets = [0.0, 1.0]; g.colors = [c.darkened(0.35), c.lightened(0.12)]
	nt.color_ramp = g; m.albedo_texture = nt
	m.uv1_triplanar = true; m.uv1_scale = Vector3.ONE * 2.2
	_mats[key] = m; return m

static func _add(p: Node3D, m: Mesh, pos: Vector3, mat: Material, rot := Vector3.ZERO, sc := Vector3.ONE) -> MeshInstance3D:
	var mi := MeshInstance3D.new(); mi.mesh = m; mi.position = pos; mi.rotation = rot; mi.scale = sc; mi.material_override = mat; p.add_child(mi); return mi
static func _box(x: float, y: float, z: float) -> BoxMesh: var m := BoxMesh.new(); m.size = Vector3(x, y, z); return m
static func _ball(r: float) -> SphereMesh: var m := SphereMesh.new(); m.radius = r; m.height = r * 2; m.radial_segments = 20; m.rings = 10; return m
static func _tube(r0: float, r1: float, l: float) -> CylinderMesh: var m := CylinderMesh.new(); m.top_radius = r0; m.bottom_radius = r1; m.height = l; m.radial_segments = 12; m.rings = 1; return m
static func _cap(r: float, l: float) -> CapsuleMesh: var m := CapsuleMesh.new(); m.radius = r; m.height = l; m.radial_segments = 14; m.rings = 5; return m

func _init(k: int, c: Color) -> void:
	kind = k
	add_child(hips); add_child(chest); chest.add_child(head)
	var coat := cloth(c, 0.45 if k == 0 else 0.0)
	var pants := cloth(c.lerp(Color(0.2, 0.2, 0.18), 0.6))
	var leather := cloth(Color(0.14, 0.10, 0.07)); var skin := cloth(Color(0.62, 0.48, 0.38) if k == 0 else Color(0.66, 0.60, 0.52))
	var dark := cloth(Color(0.10, 0.11, 0.10)); var web := cloth(Color(0.25, 0.25, 0.17))
	var big := 1.0 if k == 0 else 1.25
	_add(hips, _ball(0.17 * big), Vector3.ZERO, pants, Vector3.ZERO, Vector3(0.85, 0.8, 1.05))
	for s in [-1, 1]:
		legs.append({"s": s, "thigh": _add(self, _cap(0.083 * big, 0.5), Vector3.ZERO, pants), "shin": _add(self, _cap(0.066 * big, 0.5), Vector3.ZERO, pants), "boot": Node3D.new()})
		var bt: Node3D = legs[-1].boot; add_child(bt)
		_add(bt, _cap(0.062, 0.29), Vector3(0.06, 0.05, 0), leather, Vector3(0, 0, PI / 2)); _add(bt, _tube(0.062, 0.066, 0.16), Vector3(-0.02, 0.11, 0), leather)
	# tronco: el origen de chest está a la altura de los hombros
	_add(chest, _ball(0.5), Vector3(0, -0.2, 0), coat, Vector3.ZERO, Vector3(0.29, 0.62, 0.43) * big)
	_add(chest, _cap(0.082 * big, 0.45 * big), Vector3(-0.01, -0.04, 0), coat, Vector3(PI / 2, 0, 0))
	for s in [-1, 1]: _add(chest, _ball(0.088 * big), Vector3(0, -0.05, s * 0.195 * big), coat)
	if k == 0:
		_add(chest, _box(0.27, 0.34, 0.31), Vector3(0.01, -0.22, 0), web)
		for z in [-0.105, 0.0, 0.105]: _add(chest, _box(0.07, 0.16, 0.085), Vector3(0.165, -0.27, z), cloth(Color(0.20, 0.21, 0.14)))
		for z in [-0.11, 0.11]: _add(chest, _box(0.25, 0.02, 0.045), Vector3(0.0, 0.045, z), leather)
		_add(chest, _box(0.17, 0.38, 0.30), Vector3(-0.21, -0.19, 0), cloth(Color(0.24, 0.21, 0.14)))      # mochila
		_add(chest, _box(0.09, 0.2, 0.2), Vector3(-0.32, -0.25, 0), cloth(Color(0.20, 0.18, 0.12)))
		_add(chest, _cap(0.062, 0.40), Vector3(-0.22, 0.035, 0), cloth(Color(0.33, 0.30, 0.24)), Vector3(PI / 2, 0, 0))
		for z in [-0.12, 0.12]: _add(chest, _box(0.135, 0.135, 0.018), Vector3(-0.22, 0.036, z), leather)
		_add(chest, _tube(0.095, 0.12, 0.07), Vector3(-0.01, 0.045, 0), dark)          # cuello
		head.position = Vector3(0.045, 0.155, 0)
		_add(head, _ball(0.1), Vector3(0.012, -0.02, 0), skin, Vector3.ZERO, Vector3(1.0, 1.15, 0.86))
		_add(head, _ball(0.128), Vector3(-0.012, 0.03, 0), cloth(c.lerp(Color(0.22, 0.23, 0.2), 0.75)), Vector3.ZERO, Vector3(1.08, 0.86, 0.95))  # casco
		_add(head, _tube(0.132, 0.139, 0.02), Vector3(-0.004, 0.0, 0), dark, Vector3.ZERO, Vector3(1.09, 1, 0.94))
		_add(head, _box(0.05, 0.05, 0.13), Vector3(0.105, 0.012, 0), leather)            # gafas
		for z in [-0.034, 0.034]: _add(head, _ball(0.027), Vector3(0.128, 0.014, z), _metal(Color(0.32, 0.42, 0.42), 0.15))
		_add(head, _tube(0.036, 0.036, 0.06), Vector3(0.12, -0.07, 0.03), dark, Vector3(0, 0.3, PI / 2))  # filtro
		_rifle()
	else:
		var rag := cloth(Color(0.19, 0.17, 0.15))
		_add(chest, _tube(0.2, 0.44, 0.95), Vector3(-0.05, -0.55, 0), rag, Vector3.ZERO, Vector3(0.85, 1, 1))
		for i in 7: _add(chest, _box(0.26, 0.02, 0.09), Vector3(-0.22 - 0.03 * (i % 3), -0.12 - 0.05 * (i % 2), -0.27 + i * 0.09), rag, Vector3(0, (i - 3) * -0.16, 0.5))
		head.position = Vector3(0.17, 0.05, 0)
		_add(head, _ball(0.125), Vector3.ZERO, skin, Vector3.ZERO, Vector3(1.2, 1, 0.86)); _add(head, _box(0.05, 0.05, 0.22), Vector3(0.075, 0.062, 0), dark)  # venda en los ojos
		_add(chest, _tube(0.07, 0.19, 0.28), Vector3(-0.30, 0.02, 0), _metal(Color(0.55, 0.43, 0.17), 0.4)); _add(chest, _tube(0.195, 0.2, 0.03), Vector3(-0.30, -0.12, 0), _metal(Color(0.4, 0.31, 0.12), 0.4))
		for i in 9:
			var t := TorusMesh.new(); t.inner_radius = 0.022; t.outer_radius = 0.05; t.rings = 10; t.ring_segments = 6
			_add(self, t, Vector3(-0.42 - i * 0.08, 0.04, 0.10 * sin(i * 1.1)), _metal(Color(0.3, 0.28, 0.26), 0.5), Vector3(PI / 2 * (i % 2), 0, 0))
	for s in [-1, 1]:
		var hand := Node3D.new(); add_child(hand)
		arms.append({"s": s, "up": _add(self, _cap(0.062 * big, 0.34), Vector3.ZERO, coat), "low": _add(self, _cap(0.05 * big, 0.32), Vector3.ZERO, coat), "hand": hand})
		_add(hand, _ball(0.046), Vector3.ZERO, leather if k == 0 else skin, Vector3.ZERO, Vector3(1.3, 0.8, 1))
		if k == 1:
			for f in 4: _add(hand, _tube(0.006, 0.013, 0.17), Vector3(0.1, 0, (f - 1.5) * 0.028), skin, Vector3(0, (f - 1.5) * -0.16, -PI / 2))

static func _metal(c: Color, r: float) -> StandardMaterial3D:
	var key := [c, r, "m"]
	if not _mats.has(key):
		var m := StandardMaterial3D.new(); m.albedo_color = c; m.metallic = 0.35; m.roughness = r; _mats[key] = m
	return _mats[key]

func _rifle() -> void:           # origen en la empuñadura
	add_child(gun)
	var iron := _metal(Color(0.13, 0.13, 0.14), 0.4); var wood := cloth(Color(0.42, 0.23, 0.10))
	_add(gun, _box(0.25, 0.06, 0.042), Vector3(0.04, 0.035, 0), iron); _add(gun, _box(0.22, 0.02, 0.034), Vector3(0.03, 0.073, 0), _metal(Color(0.2, 0.2, 0.21), 0.35))
	_add(gun, _box(0.25, 0.075, 0.036), Vector3(-0.20, 0.01, 0), wood, Vector3(0, 0, 0.12)); _add(gun, _box(0.015, 0.1, 0.038), Vector3(-0.325, -0.005, 0), iron)
	_add(gun, _box(0.17, 0.045, 0.046), Vector3(0.255, 0.03, 0), wood); _add(gun, _box(0.13, 0.024, 0.03), Vector3(0.25, 0.068, 0), wood)
	_add(gun, _tube(0.0095, 0.0095, 0.32), Vector3(0.46, 0.04, 0), iron, Vector3(0, 0, PI / 2)); _add(gun, _tube(0.016, 0.014, 0.05), Vector3(0.625, 0.04, 0), iron, Vector3(0, 0, PI / 2))
	_add(gun, _box(0.02, 0.07, 0.014), Vector3(0.555, 0.065, 0), iron); _add(gun, _box(0.04, 0.028, 0.02), Vector3(0.145, 0.09, 0), iron)
	_add(gun, _box(0.04, 0.1, 0.03), Vector3(-0.03, -0.04, 0), wood, Vector3(0, 0, -0.3)); _add(gun, _box(0.035, 0.012, 0.045), Vector3(0.05, 0.06, 0.035), iron)
	mag = Node3D.new(); gun.add_child(mag)
	for i in 3: _add(mag, _box(0.066, 0.075, 0.03), Vector3(0.115 + i * i * 0.012, -0.03 - i * 0.062, 0), _metal(Color(0.24, 0.16, 0.10), 0.5), Vector3(0, 0, 0.12 + i * 0.16))

## Coloca un hueso (cápsula a lo largo de Y) entre dos puntos.
static func _bone(n: Node3D, a: Vector3, b: Vector3, rest: float) -> void:
	var d := b - a; var l := maxf(d.length(), 0.01); var y := d / l
	var x := y.cross(Vector3.FORWARD if absf(y.z) < 0.9 else Vector3.RIGHT).normalized()
	n.transform = Transform3D(Basis(x, y * (l / rest), x.cross(y)), (a + b) * 0.5)

## Articulación de dos tramos: devuelve el codo o la rodilla.
static func _joint(a: Vector3, b: Vector3, l1: float, l2: float, pole: Vector3) -> Vector3:
	var d := b - a; var l := clampf(d.length(), absf(l1 - l2) + 0.01, l1 + l2 - 0.005); var u := d.normalized()
	var k := (l1 * l1 - l2 * l2 + l * l) / (2 * l)
	var side := (pole - u * pole.dot(u)).normalized()
	return a + u * k + side * sqrt(maxf(0.0, l1 * l1 - k * k))

func fired() -> void: kick = 1.0

func pose(pos: Vector3, yaw: float, h: float, lean: float, dt: float, aiming := false, action := 0) -> void:
	position = pos; rotation.y = -yaw; clock += dt
	if last == Vector3.INF or last.distance_to(pos) > 2.0: last = pos
	vel = vel.lerp((pos - last) / maxf(dt, 0.001), 1.0 - exp(-dt * 14.0)); last = pos
	var loc := vel.rotated(Vector3.UP, yaw); loc.y = 0
	var sp := minf(loc.length(), 6.0); var go := loc / sp if sp > 0.15 else Vector3.ZERO
	phase = fposmod(phase + sp * dt * (3.1 if sp > 3.4 else 4.0), TAU)
	kick = maxf(0, kick - dt * 9.0); aim = move_toward(aim, 1.0 if aiming else 0.0, dt * 6.0); work = work + dt if action else 0.0
	var tall := h / 1.75
	var low := clampf((1.75 - h) / 0.8, 0, 1)
	var hip_y := lerpf(0.9, 0.42, low) + sin(phase * 2.0) * 0.018 * minf(sp, 3.0)
	var stride := clampf(sp * 0.13, 0.0, 0.42) * (1.0 - low * 0.25)
	hips.position = Vector3(-0.05 * low, hip_y, lean * 0.12)
	for g in legs:
		var ph: float = phase + (PI if g.s > 0 else 0.0)
		var side: float = g.s * (0.105 + 0.03 * low)
		var foot := Vector3(0.03 + 0.13 * low * g.s, 0, side) + go * cos(ph) * stride
		foot.y = maxf(0, -sin(ph)) * 0.16 * minf(sp / 2.0, 1.0)
		var a := hips.position + Vector3(0, -0.02, side * 0.85)
		var ankle := foot + Vector3(0, 0.1, 0)
		var knee := _joint(a, ankle, 0.43, 0.43, Vector3(1, 0, g.s * (0.12 + 0.5 * low)))
		_bone(g.thigh, a, knee, 0.42); _bone(g.shin, knee, ankle, 0.42)
		g.boot.position = foot; g.boot.rotation = Vector3(0, -g.s * 0.16, -foot.y * 2.2)
	var breath := sin(clock * (1.7 + sp * 0.5)) * 0.006
	var sway := cos(phase) * 0.035 * minf(sp, 3.0)
	chest.position = Vector3(0.05 + 0.10 * low + 0.035 * maxf(0, go.x) * sp / 2.0, h - 0.32 * lerpf(1.0, 0.85, low) + breath, lean * 0.45)
	if kind == 1: chest.position.y = h - 0.35
	chest.rotation = Vector3(lean * 0.22, sway + (0.12 if kind == 0 else 0.0), -0.10 - 0.32 * low - 0.045 * maxf(0, go.x) * sp - (0.25 if kind == 1 else 0.0))
	head.rotation = Vector3(0, -chest.rotation.y, -chest.rotation.z * 0.8)
	var targets: Array[Vector3]
	if kind == 0:
		var run := clampf((sp - 3.2) / 1.0, 0, 1) * (1.0 - aim)
		var heal: bool = action == 2
		gun.position = chest.position + Vector3(lerpf(0.24, 0.27, aim) - kick * 0.045, lerpf(-0.17, 0.0, aim) - (0.12 if heal else 0.0), lerpf(0.13, 0.055, aim) + sway * 0.4)
		gun.rotation = Vector3(0, lerpf(0.05 + sway * 0.6, 0.0, aim) + run * 0.75 + (0.7 if heal else 0.0), -0.05 * (1.0 - aim) + kick * 0.03 - run * 0.3)
		var grip := gun.transform * Vector3(-0.035, -0.03, 0); var fore := gun.transform * Vector3(0.27, 0.0, -0.01)
		mag.visible = true
		if action == 1:                 # la mano izquierda saca el cargador, busca otro y lo encaja
			var well := gun.transform * Vector3(0.13, -0.1, 0); var pouch := chest.transform * Vector3(0.17, -0.25, -0.1)
			var k := clampf(work / 2.5, 0, 1)
			if k < 0.12: fore = fore.lerp(well, k / 0.12)
			elif k < 0.38: fore = well.lerp(pouch, (k - 0.12) / 0.26)
			elif k < 0.52: fore = pouch
			elif k < 0.76: fore = pouch.lerp(well, (k - 0.52) / 0.24)
			elif k < 0.9: fore = well.lerp(gun.transform * Vector3(0.05, 0.07, 0.03), (k - 0.76) / 0.14)
			mag.visible = k < 0.14 or k > 0.72
			gun.rotation.x = 0.35 * sin(k * PI)
		elif heal: grip = chest.transform * Vector3(0.24 + 0.05 * cos(work * 9), -0.2, -0.13 + 0.05 * sin(work * 9)); fore = chest.transform * Vector3(0.24, -0.25, -0.17)
		targets = [fore, grip]
	else:
		var w := sin(clock * 1.3) * 0.06
		targets = [chest.position + Vector3(0.52 + w, -0.28, -0.24 + w), chest.position + Vector3(0.52 - w, -0.24, 0.24 + w)]
	for i in 2:
		var g: Dictionary = arms[i]
		var a := chest.transform * Vector3(0, -0.05, g.s * 0.2 * (1.0 if kind == 0 else 1.25))
		var l := 0.29 if kind == 0 else 0.4
		var b: Vector3 = a + (targets[i] - a).limit_length(l * 2 - 0.01)
		var el := _joint(a, b, l, l, Vector3(-0.2, -0.7, g.s * 0.8))
		_bone(g.up, a, el, 0.29); _bone(g.low, el, b, 0.28)
		g.hand.position = b; g.hand.rotation.y = 0.0 if kind == 1 else -g.s * 0.4
