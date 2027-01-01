extends Node
## Arranque: menú, partida o servidor sin pantalla.

const CFG := "user://claudiowars.cfg"
var cfg := ConfigFile.new()
var ui: CanvasLayer
var world: Node3D
var client: GameClient
var ear: EarTest
var status: Label
var list: VBoxContainer
var pause: Control
var ip_box: LineEdit
var name_box: LineEdit
var duel_box: CheckBox
var ai_box: CheckBox

func _ready() -> void:
	cfg.load(CFG)
	AudioServer.set_bus_volume_db(0, linear_to_db(cfg.get_value("o", "vol", 0.8)))
	Net.joined.connect(func(): _start_client())
	Net.failed.connect(func(w): _to_menu(w))
	Net.games_changed.connect(_refresh_games)
	var args := OS.get_cmdline_user_args()
	for s in args:
		if s.begins_with("--test=") and ResourceLoader.exists("res://tests/%s.gd" % s.trim_prefix("--test=")):
			var tn := Node.new(); tn.set_script(load("res://tests/%s.gd" % s.trim_prefix("--test="))); add_child(tn); return
	if "--server" in args: _dedicated(args); return
	_menu("")
	var go := OS.get_environment("CLAUDIO_GO")               # lo que pide el lanzador de Claudio Party
	if go == "host": _host(true)
	elif go.begins_with("join "): ip_box.text = go.trim_prefix("join "); _join_text()

func _dedicated(args: PackedStringArray) -> void:
	var port := Net.PORT
	for s in args: if s.begins_with("--port="): port = int(s.trim_prefix("--port="))
	Net.dedicated = true; Net.game_name = "Servidor"
	Engine.max_fps = 60
	var e := start_server({"duel": "--duelo" in args, "ai": not "--sin-campanero" in args}, port, true)
	if e != OK: printerr("No se pudo abrir el puerto %d (%s)" % [port, error_string(e)]); get_tree().quit(1); return
	print("Servidor de ClaudioWars %s en el puerto %d" % [Net.VERSION, Net.port])

func start_server(opts: Dictionary, port: int, online: bool) -> int:
	if online:
		var e := Net.host(port)
		if e != OK: return e
	world = Node3D.new(); add_child(world)
	var lv := Level.new(not Net.dedicated); world.add_child(lv)
	var s := GameServer.new(lv, opts); world.add_child(s)
	Net.server = s
	return OK

func _host(online: bool) -> void:
	_save()
	Net.game_name = name_box.text if name_box.text.strip_edges() != "" else "Partida"
	Net.listen_lan(false)
	var e := start_server({"duel": duel_box.button_pressed and online, "ai": ai_box.button_pressed}, Net.PORT, online)
	if e != OK: _menu("No se pudo abrir el puerto %d en este PC." % Net.PORT); return
	_start_client()

func _start_client() -> void:
	_clear_ui(); Net.listen_lan(false)
	if world == null: world = Node3D.new(); add_child(world); world.add_child(Level.new())
	client = GameClient.new(world.get_child(0)); world.add_child(client)
	client.show_arcs = cfg.get_value("o", "arcs", false)
	client.voice.mic = cfg.get_value("o", "mic", true); client.voice.sound = cfg.get_value("o", "voices", true)
	if Net.server: Net.server.add_player(1)
	if Net.server and multiplayer.multiplayer_peer is ENetMultiplayerPeer: _waiting()

## Mientras no entra nadie, la dirección se ve arriba.
func _waiting() -> void:
	var cl := CanvasLayer.new(); cl.layer = 4; client.add_child(cl)
	var pc := PanelContainer.new(); pc.set_anchors_and_offsets_preset(Control.PRESET_CENTER_TOP); pc.grow_horizontal = Control.GROW_DIRECTION_BOTH; pc.offset_top = 14; pc.mouse_filter = Control.MOUSE_FILTER_IGNORE; cl.add_child(pc)
	var m := MarginContainer.new(); for k in ["left", "right", "top", "bottom"]: m.add_theme_constant_override("margin_" + k, 12)
	pc.add_child(m)
	var v := VBoxContainer.new(); m.add_child(v)
	_label(v, "Esperando a otra persona. Solo necesita tu dirección:", 16, 0.8).autowrap_mode = TextServer.AUTOWRAP_OFF
	var where := _label(v, "", 24); where.autowrap_mode = TextServer.AUTOWRAP_OFF
	_label(v, "Esc para copiarla", 14, 0.6).autowrap_mode = TextServer.AUTOWRAP_OFF
	while is_instance_valid(cl) and Net.server:
		cl.visible = Net.server.players.size() < 2 and not pause
		where.text = _addresses()
		await get_tree().create_timer(0.3).timeout

func _addresses() -> String:
	var out := []
	match Net.router.state:
		"open": out.append("Por internet:  " + Net.router.address)
		"asking": out.append("Por internet:  preguntando al router…")
	for ip in Net.own_addresses().slice(0, 2): out.append("En la misma red:  " + Net.shown(ip, Net.port))
	return "\n".join(out)

func _join(ip: String, port: int) -> void:
	_save()
	cfg.set_value("o", "ip", Net.shown(ip, port)); cfg.save(CFG)
	if Net.join(ip, port) != OK: status.text = "Esa dirección no es válida."; return
	status.text = "Conectando con %s…" % ip

func _join_text() -> void:
	var s := ip_box.text.strip_edges()
	var port := Net.PORT
	if s.count(":") == 1: port = int(s.get_slice(":", 1)); s = s.get_slice(":", 0)
	if s == "" or port < 1 or port > 65535: status.text = "Escribe la dirección del anfitrión, por ejemplo 83.45.1.2."; return
	_join(s, port)

func _to_menu(why := "") -> void:
	if client: client = null
	if world: world.queue_free(); world = null
	if ear: ear.queue_free(); ear = null
	pause = null
	Net.stop(); _menu(why)

func _save() -> void:
	cfg.set_value("o", "name", name_box.text); cfg.set_value("o", "duel", duel_box.button_pressed); cfg.set_value("o", "ai", ai_box.button_pressed); cfg.save(CFG)

func _clear_ui() -> void:
	if ui: ui.queue_free(); ui = null
	list = null; status = null

# ---------------------------------------------------------------- menú
func _menu(note: String) -> void:
	_clear_ui()
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	ui = CanvasLayer.new(); add_child(ui)
	var bg := ColorRect.new(); bg.color = Color(0.045, 0.05, 0.055); bg.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT); ui.add_child(bg)
	var mg := MarginContainer.new(); mg.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	for m in ["left", "right"]: mg.add_theme_constant_override("margin_" + m, 70)
	for m in ["top", "bottom"]: mg.add_theme_constant_override("margin_" + m, 36)
	ui.add_child(mg)
	var v := VBoxContainer.new(); v.add_theme_constant_override("separation", 14); mg.add_child(v)
	var me := Profile.card()
	_label(v, "ClaudioWars", 44); _label(v, "Prototipo %s · juega con auriculares%s" % [Net.VERSION, "" if me.id == "" else " · entras como %s, ELO %d" % [me.name, roundi(me.elo)]], 16, 0.6)
	status = _label(v, note, 17); status.add_theme_color_override("font_color", Color(1, 0.75, 0.45))
	var cols := HBoxContainer.new(); cols.add_theme_constant_override("separation", 60); cols.size_flags_vertical = Control.SIZE_EXPAND_FILL; v.add_child(cols)
	var l := _col(cols); var r := _col(cols)
	_button(l, "Jugar solo", func(): _host(false))
	_button(l, "Prueba de oído (10 rondas)", _ear_test)
	_label(l, "Crear partida", 19); _label(l, "Tus amigos solo necesitan tu dirección. La verás al empezar.", 15, 0.6)
	name_box = LineEdit.new(); name_box.text = Profile.card(cfg.get_value("o", "name", "Mi partida")).name; name_box.max_length = 24; l.add_child(name_box)
	duel_box = CheckBox.new(); duel_box.text = "Duelo: os podéis herir entre vosotros"; duel_box.button_pressed = cfg.get_value("o", "duel", false); l.add_child(duel_box)
	ai_box = CheckBox.new(); ai_box.text = "Con el Campanero suelto"; ai_box.button_pressed = cfg.get_value("o", "ai", true); l.add_child(ai_box)
	_button(l, "Crear partida para 2", func(): _host(true))
	_label(r, "Partidas en tu red", 19)
	list = VBoxContainer.new(); list.custom_minimum_size.y = 80; r.add_child(list)
	_label(r, "Entrar en una partida", 19); _label(r, "Dirección del anfitrión", 15, 0.6)
	var h := HBoxContainer.new(); r.add_child(h)
	ip_box = LineEdit.new(); ip_box.placeholder_text = "83.45.1.2"; ip_box.text = cfg.get_value("o", "ip", ""); ip_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL; ip_box.text_submitted.connect(func(_t): _join_text()); h.add_child(ip_box)
	_button(h, "Entrar", _join_text)
	_options(r)
	_label(v, "WASD moverse · Ratón mirar · Clic derecho apuntar · Clic izquierdo disparar · Mayús correr · Ctrl agacharse · Q/E inclinarse\nF puertas y coger suministros · H curarte con una venda · R recargar · T mirar el cargador · B automático o tiro a tiro · F4 micrófono · F5 voces · Esc pausa", 15, 0.65)
	Net.listen_lan(true); _refresh_games()

func _options(p: Node) -> void:
	_label(p, "Volumen", 15, 0.7)
	var s := HSlider.new(); s.max_value = 1.0; s.step = 0.05; s.value = cfg.get_value("o", "vol", 0.8)
	s.value_changed.connect(func(x): AudioServer.set_bus_volume_db(0, linear_to_db(maxf(x, 0.001))); cfg.set_value("o", "vol", x); cfg.save(CFG)); p.add_child(s)
	var c := CheckBox.new(); c.text = "Dibujar de dónde vienen los sonidos"; c.button_pressed = cfg.get_value("o", "arcs", false)
	c.toggled.connect(func(on): cfg.set_value("o", "arcs", on); cfg.save(CFG); if client: client.show_arcs = on); p.add_child(c)

func _col(p: Node) -> VBoxContainer:
	var c := VBoxContainer.new(); c.size_flags_horizontal = Control.SIZE_EXPAND_FILL; c.add_theme_constant_override("separation", 10); p.add_child(c); return c

func _label(p: Node, t: String, sz: int, alpha := 1.0) -> Label:
	var x := Label.new(); x.text = t; x.add_theme_font_size_override("font_size", sz); x.modulate.a = alpha; x.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART; p.add_child(x); return x

func _button(p: Node, t: String, f: Callable) -> Button:
	var b := Button.new(); b.text = t; b.custom_minimum_size = Vector2(110, 42); b.pressed.connect(f); p.add_child(b); return b

func _refresh_games() -> void:
	if not is_instance_valid(list): return
	for c in list.get_children(): c.queue_free()
	if Net.games.is_empty(): _label(list, "Buscando… Si no aparece, escribe la dirección.", 15, 0.6)
	for id in Net.games:
		var g: Dictionary = Net.games[id]
		if g.version != Net.VERSION: _label(list, "%s tiene la versión %s, y tú la %s" % [g.name, g.version, Net.VERSION], 15, 0.6); continue
		_button(list, "%s · %s · %d/2 · %s" % [g.name, "duelo" if g.duel else "cooperativo", g.players, g.ip], func(): _join(g.ip, g.port))

func _ear_test() -> void:
	_clear_ui(); Net.listen_lan(false)
	ui = CanvasLayer.new(); add_child(ui)
	ear = EarTest.new(); ui.add_child(ear); ear.closed.connect(func(): ear = null; _menu(""))

func _unhandled_key_input(e: InputEvent) -> void:
	if e.is_pressed() and not e.is_echo() and e.physical_keycode == KEY_ESCAPE and client: _toggle_pause()
	elif e.is_pressed() and not e.is_echo() and client and e.physical_keycode in [KEY_F4, KEY_F5]:
		var v := client.voice
		if e.physical_keycode == KEY_F4: v.mic = not v.mic
		else: v.sound = not v.sound
		cfg.set_value("o", "mic", v.mic); cfg.set_value("o", "voices", v.sound); cfg.save(CFG)

func _copy(p: Node, where: String, address: String) -> void:
	var h := HBoxContainer.new(); p.add_child(h)
	_label(h, "%s:  %s" % [where, address], 18).size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var b: Button = _button(h, "Copiar", func(): pass)
	b.pressed.connect(func(): DisplayServer.clipboard_set(address); b.text = "Copiada")

func _toggle_pause() -> void:
	if pause: pause.queue_free(); pause = null; client.menu_open = false; Input.mouse_mode = Input.MOUSE_MODE_HIDDEN; return
	client.menu_open = true; Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	var cl := CanvasLayer.new(); cl.layer = 5; client.add_child(cl)
	var pc := PanelContainer.new(); pc.set_anchors_and_offsets_preset(Control.PRESET_CENTER); pc.grow_horizontal = Control.GROW_DIRECTION_BOTH; pc.grow_vertical = Control.GROW_DIRECTION_BOTH; pc.custom_minimum_size = Vector2(420, 0); cl.add_child(pc)
	var m := MarginContainer.new(); for k in ["left", "right", "top", "bottom"]: m.add_theme_constant_override("margin_" + k, 22)
	pc.add_child(m)
	var v := VBoxContainer.new(); v.add_theme_constant_override("separation", 12); m.add_child(v); pause = pc
	_label(v, "Pausa", 26)
	if Net.server and multiplayer.multiplayer_peer is ENetMultiplayerPeer:
		_label(v, "Tu dirección, para que entre otra persona", 15, 0.8)
		if Net.router.state == "open": _copy(v, "Por internet", Net.router.address)
		for ip in Net.own_addresses().slice(0, 2): _copy(v, "En la misma red", Net.shown(ip, Net.port))
		if Net.router.state == "no": _label(v, "El router no abre el puerto solo. Para jugar por internet, abre en él a mano el puerto %d (TCP y UDP). Es el mismo para todos los juegos." % Net.port, 14, 0.6)
		if Net.router.state == "shared": _label(v, "Tu operador comparte tu dirección con otras casas y nadie puede entrar desde fuera. Usad Tailscale.", 14, 0.6)
	_options(v)
	_button(v, "Seguir jugando", _toggle_pause); _button(v, "Salir al menú", func(): _to_menu())
