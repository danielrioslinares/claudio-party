class_name Actor extends CharacterBody3D
## Un cuerpo del juego. El movimiento y la postura son idénticos en servidor y cliente,
## por eso el cliente puede adelantarse a su propio movimiento sin desviarse.

enum B { CROUCH = 1, AIM = 2, RUN = 4, FIRE = 8, RELOAD = 16, USE = 32, MODE = 64, CHECK = 128, LEAN_L = 256, LEAN_R = 512, HEAL = 1024 }
# posiciones dentro de un paquete de entrada
enum I { SEQ, MX, MZ, YAW, BTN, AX, AZ, TICK, N }
const STAND := 1.75
const CROUCH := 0.95
const PEEK := 1.45
const HALF_WIDE := 0.7854        # medio cono de 90°
const HALF_AIM := 0.3927         # medio cono de 45°

var level: Level
var kind := 0                    # 0 jugador, 1 Campanero
var yaw := -PI / 2
var h := STAND
var lean := 0.0
var aiming := false
var crouched := false
var at_cover := false            # agachado con una cobertura baja delante
var speed_now := 0.0
var speed_max := 2.7

func _init(lv: Level, k := 0) -> void:
	level = lv; kind = k
	collision_layer = 0; collision_mask = Level.SOLID | Level.RAIL | Level.TREE
	floor_snap_length = 0.45; floor_max_angle = deg_to_rad(50)
	var cs := CollisionShape3D.new()
	var c := CapsuleShape3D.new()
	c.radius = 0.28 if k == 0 else 0.22; c.height = 1.7
	cs.shape = c; cs.position.y = 0.85
	add_child(cs)

func dir() -> Vector3: return Vector3(cos(yaw), 0, sin(yaw))
func right() -> Vector3: return Vector3(-sin(yaw), 0, cos(yaw))
func lean_off() -> Vector3: return right() * lean * 0.45
func eye() -> Vector3: return global_position + Vector3(0, h - 0.15, 0) + lean_off()
func half_angle() -> float: return HALF_AIM if aiming else HALF_WIDE
func view_range() -> float: return 30.0 if aiming else 22.0

func step(inp: PackedFloat32Array, dt: float) -> void:
	var b := int(inp[I.BTN])
	yaw = inp[I.YAW]
	crouched = b & B.CROUCH; aiming = b & B.AIM
	at_cover = crouched and _low_cover()
	var target := STAND
	if crouched: target = PEEK if (aiming and at_cover) else CROUCH
	h = move_toward(h, target, 5.0 * dt)
	var want := (1.0 if b & B.LEAN_R else 0.0) - (1.0 if b & B.LEAN_L else 0.0)
	if want != 0.0 and not level.clear(global_position + Vector3(0, h - 0.2, 0), global_position + Vector3(0, h - 0.2, 0) + right() * want * 0.6): want = 0.0
	lean = move_toward(lean, want, 6.0 * dt)
	var mv := Vector2(inp[I.MX], inp[I.MZ]).limit_length(1.0)
	var sp := speed_max
	if crouched: sp = 1.5
	elif aiming: sp = 1.4
	elif b & B.RUN and lean == 0.0: sp = 4.6
	walk(mv * sp, dt)

func walk(v: Vector2, dt: float) -> void:
	var cur := Vector2(velocity.x, velocity.z).move_toward(v, 30.0 * dt)
	velocity = Vector3(cur.x, velocity.y - 18.0 * dt if not is_on_floor() else -0.5, cur.y)
	var before := global_position
	move_and_slide()
	speed_now = (global_position - before).length() / dt

func _low_cover() -> bool:
	var p := global_position
	var f := dir() * 1.2
	return not level.clear(p + Vector3(0, 0.55, 0), p + Vector3(0, 0.55, 0) + f) and level.clear(p + Vector3(0, 1.2, 0), p + Vector3(0, 1.2, 0) + f)

## Impacto de una recta con el cuerpo: 0 nada, 1 torso, 2 cabeza. Devuelve [zona, distancia].
static func hit_test(from: Vector3, d: Vector3, pos: Vector3, ht: float, off: Vector3, r_body := 0.27) -> Array:
	var head := pos + Vector3(0, ht - 0.13, 0) + off
	var t := (head - from).dot(d)
	if t > 0 and (from + d * t).distance_to(head) < 0.15: return [2, t]
	var d2 := Vector2(d.x, d.z); var l := d2.length()
	if l < 0.001: return [0, INF]
	var rel := Vector2(pos.x + off.x * 0.5 - from.x, pos.z + off.z * 0.5 - from.z)
	var s := rel.dot(d2) / (l * l)
	if s > 0 and (d2 * s - rel).length() < r_body:
		var y := from.y + d.y * s
		if y > pos.y and y < pos.y + ht - 0.26: return [1, s]
	return [0, INF]
