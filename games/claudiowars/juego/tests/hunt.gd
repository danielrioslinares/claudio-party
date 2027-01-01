extends Node
## El Campanero: caza a quien corre, ignora a quien va agachado lejos, y llega a la primera planta.
var main: Node
func _ready() -> void: main = get_parent(); run()
func run() -> void:
	main.start_server({"duel": false, "ai": true}, 0, false)
	var s: GameServer = Net.server
	s.rng.seed = 3
	s.add_player(1); await get_tree().physics_frame
	var p: Dictionary = s.players[1]; var act: Actor = p.act
	var res := {}
	for mode in ["quieto", "agachado", "corriendo", "arriba"]:
		s._ai_reset(); s.ai.global_position = Vector3(8, 0.05, 15); s.a.wait = 999.0
		p.hp = 100.0; p.safe = 0.0; p.dead_t = 0.0
		act.global_position = Vector3(8, 3.05, 7) if mode == "arriba" else Vector3(22, 0.05, 12)
		var t := 0; var seqn := int(p.ack)
		while t < 60 * 25 and p.hp >= 100:
			t += 1; seqn += 1
			var x := PackedFloat32Array([seqn, 0, 0, 0, 0, 0, 0, 0])
			if mode != "quieto":
				x[1] = 1.0 if (t / 40) % 2 == 0 else -1.0
				x[4] = 1 if mode == "agachado" else 4
			s.recv_input(1, [x]); await get_tree().physics_frame
		res[mode] = "golpeado a los %.1f s" % (t / 60.0) if p.hp < 100 else "a salvo 25 s"
	print("CAMPANERO ", res)
	# vuelta larga: que no se atasque patrullando
	s._ai_reset(); act.global_position = Vector3(26, 0.05, 25)
	var last := s.ai.global_position; var still := 0; var worst := 0; var floors := {}
	for i in 60 * 180:
		await get_tree().physics_frame
		floors[roundi(s.ai.global_position.y / 3)] = true
		if s.ai.global_position.distance_to(last) > 0.3: last = s.ai.global_position; still = 0
		else: still += 1; worst = maxi(worst, still)
	print("PATRULLA 180 s: parada máxima %.1f s, plantas %s" % [worst / 60.0, floors.keys()])
	get_tree().quit()
