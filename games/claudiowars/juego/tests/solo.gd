extends Node
## Lo que hace el botón "Jugar solo", desde el menú, y volver.
func _ready() -> void:
	var main := get_parent(); main._menu("")
	await get_tree().process_frame
	for i in 3:
		print("empieza ", i); var t0 := Time.get_ticks_msec(); main._host(false); print("creada en ", Time.get_ticks_msec() - t0, " ms")
		for k in 120: await get_tree().physics_frame
		print("tick ", Net.server.tick, " snaps ", main.client.snaps.size(), " ms ", Time.get_ticks_msec() - t0)
		main._toggle_pause(); await get_tree().process_frame; main._to_menu(""); await get_tree().process_frame
	get_tree().quit()
