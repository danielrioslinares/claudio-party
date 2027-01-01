extends Node
## Capturas de situaciones concretas, para revisar la imagen.
var main: Node
func _ready() -> void:
	main = get_parent(); run()
func run() -> void:
	var out := OS.get_environment("SHOTS")
	main.start_server({"duel": true, "ai": false}, 0, false); main._start_client()
	var s: GameServer = Net.server; var c: GameClient = main.client
	s.add_player(77)
	for i in s.level.doors.size(): s.level.set_door(i, i != 3)
	await get_tree().create_timer(0.5).timeout
	# nombre, yo, mirada, botones, otro, altura del otro
	var cases := [
		["1_calle", Vector3(6.3, 0.05, 16.5), Vector3(8.5, 0, 9), 0, Vector3(9.1, 0, 11.6)],
		["2_agachado", Vector3(6.3, 0.05, 14.45), Vector3(6.3, 0, 9), 1, Vector3(9.1, 0, 11.6)],
		["3_asomado", Vector3(6.3, 0.05, 14.45), Vector3(8, 0, 10), 3, Vector3(8.4, 0, 11.6)],
		["4_recepcion", Vector3(9.1, 0.05, 9.2), Vector3(8, 0, 2), 0, Vector3(8.2, 0, 2.2)],
		["5_pie_escalera", Vector3(10.7, 0.05, 3.0), Vector3(16, 0, 2.6), 0, Vector3(15.2, 1.5, 2.6)],
		["6_rellano", Vector3(15.3, 1.55, 2.0), Vector3(8, 0, 2.0), 0, Vector3(10.8, 0, 3.0)],
		["7_rellano_arriba", Vector3(15.3, 1.55, 2.0), Vector3(8, 0, 1.6), 0, Vector3(10.7, 3, 1.0)],
		["8_primera_planta", Vector3(8, 3.05, 7), Vector3(9, 0, 0), 0, Vector3(8.3, 3, 2.5)],
		["a_campo", Vector3(2, 0.05, 27.5), Vector3(8, 0, 36), 0, Vector3(7.5, 0, 33.5)],
		["b_bosque", Vector3(-22, 0.05, -11), Vector3(-31, 0, -14), 4, Vector3(-28, 0, -14)],
		["c_bosque_apuntando", Vector3(-6, 0.05, -20), Vector3(-2, 0, -30), 2, Vector3(-5, 0, -25)],
		["d_cabana", Vector3(-38.5, 0.05, -21.8), Vector3(-39.8, 0, -26), 0, Vector3(-37.5, 0, -25)],
		["e_granja", Vector3(42.6, 0.05, 32.6), Vector3(43, 0, 40), 0, Vector3(42.5, 0, 39.0)],
		["f_trigo", Vector3(11, 0.05, 51), Vector3(17, 0, 51), 1, Vector3(14, 0, 49)],
	]
	for it in s.items: it.on = true
	if OS.has_environment("ONLY"): cases = cases.filter(func(k): return k[0].left(1) in OS.get_environment("ONLY"))
	for k in cases:
		s.players[1].hp = 100.0; s.players[77].hp = 100.0; s.players[1].act.velocity = Vector3.ZERO
		s.players[1].act.global_position = k[1]; s.players[77].act.global_position = k[4]; s.players[77].act.yaw = 1.2
		c.bot = func(_c, x: PackedFloat32Array) -> void:
			x[3] = atan2(k[2].z - k[1].z, k[2].x - k[1].x); x[4] = k[3]; x[5] = k[2].x; x[6] = k[2].z
		RenderingServer.render_loop_enabled = false   # requiere --fixed-fps 60
		for i in 70: await get_tree().process_frame
		RenderingServer.render_loop_enabled = true
		for i in 5: await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png("%s/%s.png" % [out, k[0]])
		print(k[0], " ve al otro: ", c.bodies.has(77) and c.bodies[77].n.visible, " fps ", Engine.get_frames_per_second())
	# coste por tick de quien aloja: servidor + cliente + 512 rayos
	var t0 := Time.get_ticks_usec()
	for i in 200: c._cast_rays()
	print("rayos de visión: %.2f ms por tick" % ((Time.get_ticks_usec() - t0) / 200000.0))
	t0 = Time.get_ticks_usec()
	for i in 200: s._physics_process(1.0 / 60)
	print("servidor: %.2f ms por tick" % ((Time.get_ticks_usec() - t0) / 200000.0))
	if OS.has_environment("ONLY"): get_tree().quit(); return
	main._to_menu("")
	await get_tree().create_timer(0.4).timeout
	get_viewport().get_texture().get_image().save_png(out + "/0_menu.png")
	main._ear_test(); await get_tree().create_timer(1.0).timeout; main.ear.answer(3)
	await get_tree().create_timer(0.2).timeout
	get_viewport().get_texture().get_image().save_png(out + "/9_oido.png")
	get_tree().quit()
