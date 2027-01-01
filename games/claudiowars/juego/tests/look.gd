extends Node
## Retratos de cerca del personaje en varias posturas.
func _ready() -> void:
	var out := OS.get_environment("SHOTS")
	var we := WorldEnvironment.new(); var e := Environment.new(); e.background_mode = Environment.BG_COLOR; e.background_color = Color(0.3, 0.3, 0.27); e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR; e.ambient_light_color = Color(0.62, 0.68, 0.8); e.ambient_light_energy = 0.55; we.environment = e; add_child(we)
	var sun := DirectionalLight3D.new(); sun.rotation = Vector3(-1.0, 0.7, 0); sun.shadow_enabled = true; add_child(sun)
	var pm := PlaneMesh.new(); pm.size = Vector2(40, 40); var hold := Node3D.new(); add_child(hold); Figure._add(hold, pm, Vector3.ZERO, Figure.cloth(Color(0.35, 0.33, 0.28)))
	var cam := Camera3D.new(); cam.projection = Camera3D.PROJECTION_ORTHOGONAL; cam.size = 5.2; cam.position = Vector3(3.6, 20, 1.7); cam.rotation.x = -PI / 2; add_child(cam); cam.current = true
	var figs := []
	for i in 10: figs.append(Figure.new(1 if i == 9 else 0, Color(0.30, 0.34, 0.22) if i < 8 else Color(0.25, 0.36, 0.45) if i == 8 else Color(0.33, 0.3, 0.26))); add_child(figs[-1])
	var t := 0.0
	for k in 80:
		t += 1.0 / 60
		for i in 10:
			var v: float = [0.0, 2.7, 4.6, 0.0, 1.4, 0.0, 0.0, 2.7, 0.0, 1.1][i]
			var act: int = [0, 0, 0, 0, 0, 1, 2, 0, 0, 0][i]
			var base := Vector3((i % 5) * 1.8, 0, (i / 5) * 2.2 + 0.5)
			var d := Vector3(0, 0, 1) if i == 7 else Vector3(1, 0, 0)
			figs[i].pose(base + d * v * (t - 80.0 / 60), 0.0, 0.95 if i == 3 or i == 6 else (1.95 if i == 9 else 1.75), 0.0, 1.0 / 60, i in [4, 8], act)
		await get_tree().process_frame
	for i in 3: await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png(out + "/look.png")
	cam.projection = Camera3D.PROJECTION_PERSPECTIVE; cam.fov = 30; cam.look_at_from_position(Vector3(5.5, 5.5, 10), Vector3(3.6, 0.8, 1.5))
	for i in 3: await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png(out + "/look2.png"); get_tree().quit()
