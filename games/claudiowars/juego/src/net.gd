extends Node
## Transporte. El servidor y el cliente hablan siempre por aquí, estén en el mismo proceso o no.
## Conectarse es igual que en los demás juegos de Claudio Party, ver common/net.py: el anfitrión abre PORT (aquí UDP para
## jugar, y TCP para decir qué juego es), y los amigos solo escriben su dirección. Dentro de la red se encuentran por SEARCH.

signal message(what: String, args: Array)
signal joined
signal failed(why: String)
signal games_changed

const PORT := 47800
const SEARCH := 47801
const QUESTION := "ClaudioParty?"
const GROUP := "239.255.77.55"
const VERSION := "0.4"

var server: GameServer
var client_only := false
var games := {}                  # id -> {ip, name, port, players, duel, version, t}
var router := Router.new()
var _answer: PacketPeerUDP        # contesta a quien busca partidas en la red
var _info: TCPServer              # contesta a quien pregunta qué juego hay en esta dirección
var _asking: Array = []           # [conexión, hasta cuándo]
var _seek: Array = []             # un socket por red, para buscar partidas: [socket, a quién preguntar]
var _next := 0.0
var _id := ""
var tally := {}                   # lo último que dijo el servidor de la partida: {match, cards}
var port := PORT
var game_name := "Partida"
var dedicated := false
var _accepted := {}
var _pending := {}               # quien ha conectado pero aún no ha dicho su versión

func _ready() -> void:
	process_physics_priority = -10
	multiplayer.peer_connected.connect(func(id): if server: _pending[id] = Time.get_ticks_msec())
	multiplayer.peer_disconnected.connect(func(id): _pending.erase(id); _accepted.erase(id); if server: server.remove_player(id))
	multiplayer.connected_to_server.connect(func(): _hello.rpc_id(1, VERSION, Profile.card()))
	multiplayer.connection_failed.connect(func(): stop(); failed.emit("No se pudo conectar. Revisa la dirección y el cortafuegos del otro PC."))
	multiplayer.server_disconnected.connect(func(): stop(); failed.emit("Se perdió la conexión con el servidor."))

func host(p: int) -> int:
	var e := ERR_CANT_CREATE
	for q in range(p, p + 5):                    # si otro juego de este PC ya tiene el puerto, el siguiente
		var info := TCPServer.new()
		if info.listen(q) != OK: continue
		var peer := ENetMultiplayerPeer.new()
		e = peer.create_server(q, 4)
		if e == OK:
			multiplayer.multiplayer_peer = peer; port = q; _info = info; _open_door(); router.open(q)
			break
		info.stop()
	return e

func join(ip: String, p: int) -> int:
	var peer := ENetMultiplayerPeer.new()
	var e := peer.create_client(ip, p)
	if e == OK: multiplayer.multiplayer_peer = peer; client_only = true
	return e

func stop() -> void:
	if server: server.end_match()
	elif tally.size(): Profile.keep(tally.match, tally.cards)
	tally = {}
	server = null; client_only = false; _pending.clear(); _accepted.clear()
	if _answer: _answer.close(); _answer = null
	if _info: _info.stop(); _info = null
	_asking.clear(); router.close()
	if multiplayer.multiplayer_peer and not multiplayer.multiplayer_peer is OfflineMultiplayerPeer: multiplayer.multiplayer_peer.close()
	multiplayer.multiplayer_peer = OfflineMultiplayerPeer.new()

func is_local(peer: int) -> bool: return peer == 1

func to_peer(peer: int, what: String, args: Array) -> void:
	if is_local(peer): message.emit(what, args)
	elif not multiplayer.get_peers().has(peer): return
	elif what == "snap": _snap.rpc_id(peer, args)
	elif what == "voice": _voice.rpc_id(peer, args)
	else: _event.rpc_id(peer, what, args)

func send_input(packs: Array) -> void:
	if server: server.recv_input(1, packs)
	elif client_only and multiplayer.multiplayer_peer.get_connection_status() == MultiplayerPeer.CONNECTION_CONNECTED: _input_rpc.rpc_id(1, packs)

func send_voice(data: PackedByteArray) -> void:
	if server: server.recv_voice(1, data)
	elif client_only and multiplayer.multiplayer_peer.get_connection_status() == MultiplayerPeer.CONNECTION_CONNECTED: _say.rpc_id(1, data)

@rpc("any_peer", "call_remote", "unreliable_ordered", 4)
func _say(data: PackedByteArray) -> void:
	if server: server.recv_voice(multiplayer.get_remote_sender_id(), data)

@rpc("authority", "call_remote", "unreliable_ordered", 5)
func _voice(args: Array) -> void: message.emit("voice", args)

@rpc("any_peer", "call_remote", "reliable")
func _hello(ver: String, card: Dictionary = {}) -> void:
	if not server: return
	var id := multiplayer.get_remote_sender_id()
	if not _pending.has(id) or _accepted.has(id): return
	_pending.erase(id)
	if ver != VERSION: _refuse.rpc_id(id, "El servidor usa la versión %s y tú la %s." % [VERSION, ver])
	elif server.players.size() >= GameServer.MAX_PLAYERS: _refuse.rpc_id(id, "La partida está llena.")
	else: _accept.rpc_id(id); _pending[id] = Time.get_ticks_msec(); _accepted[id] = Profile.clean(card)

@rpc("authority", "call_remote", "reliable")
func _accept() -> void:
	joined.emit()                # crea el mundo antes de pedir datos
	_entered.rpc_id(1)

## El cliente ya puede recibir mensajes. Sin este paso, con pérdidas de red, la bienvenida
## podía llegar antes de que existiera la partida y el jugador se quedaba bloqueado.
@rpc("any_peer", "call_remote", "reliable")
func _entered() -> void:
	var id := multiplayer.get_remote_sender_id()
	if not server or not _accepted.has(id): return
	var card: Dictionary = _accepted[id]
	_accepted.erase(id); _pending.erase(id)
	if server.players.size() >= GameServer.MAX_PLAYERS: _refuse.rpc_id(id, "La partida está llena.")
	else: server.add_player(id, card)

@rpc("authority", "call_remote", "reliable")
func _refuse(why: String) -> void: stop.call_deferred(); failed.emit(why)

@rpc("any_peer", "call_remote", "unreliable_ordered", 1)
func _input_rpc(packs: Array) -> void:
	if server and packs.size() <= 4: server.recv_input(multiplayer.get_remote_sender_id(), packs)

@rpc("authority", "call_remote", "unreliable_ordered", 2)
func _snap(args: Array) -> void: message.emit("snap", args)

@rpc("authority", "call_remote", "reliable", 3)
func _event(what: String, args: Array) -> void:
	if what == "tally":
		if args.size() == 2 and args[0] is Dictionary and args[0].get("players") is Array and args[1] is Array: tally = {"match": args[0], "cards": args[1]}
	else: message.emit(what, args)

# ---------------------------------------------------------------- qué partida hay aquí, y cuáles hay en la red
func about() -> Dictionary:
	return {"game": "claudiowars", "version": VERSION, "name": game_name, "players": server.players.size() if server else 0, "most": GameServer.MAX_PLAYERS, "port": port, "duel": server.duel if server else false, "id": _id}

static func own_addresses() -> Array:
	var out := []
	for ip in IP.get_local_addresses():
		if ip.count(".") == 3 and not ip.begins_with("127.") and not ip.begins_with("169.254."): out.append(ip)
	return out

static func shown(ip: String, p: int) -> String: return ip if p == PORT else "%s:%d" % [ip, p]

func _open_door() -> void:
	_id = Profile.new_id().left(12)
	_answer = PacketPeerUDP.new()
	if _answer.bind(SEARCH) != OK: _answer = null; return
	for i in IP.get_local_interfaces(): _answer.join_multicast_group(GROUP, i.name)

func listen_lan(on: bool) -> void:
	for s in _seek: s[0].close()
	_seek.clear(); games.clear(); _next = 0.0
	if not on: return
	for ip in ["127.0.0.1"] + own_addresses():
		var u := PacketPeerUDP.new()
		if u.bind(0, ip) != OK: continue
		u.set_broadcast_enabled(true)
		_seek.append([u, ["127.0.0.1"] if ip == "127.0.0.1" else ["255.255.255.255", ip.left(ip.rfind(".")) + ".255", GROUP]])

func _process(dt: float) -> void:
	if _answer:
		while _answer.get_available_packet_count() > 0:
			if _answer.get_packet().get_string_from_utf8() != QUESTION: continue
			_answer.set_dest_address(_answer.get_packet_ip(), _answer.get_packet_port())
			_answer.put_packet(JSON.stringify(about()).to_utf8_buffer())
	if _info:
		while _info.is_connection_available() and _asking.size() < 20: _asking.append([_info.take_connection(), Time.get_ticks_msec() + 4000])
		for a in _asking.duplicate():
			a[0].poll()
			if a[0].get_available_bytes() >= QUESTION.length():
				if a[0].get_utf8_string(QUESTION.length()) == QUESTION: a[0].put_data((JSON.stringify(about()) + "\n").to_utf8_buffer())
				_asking.erase(a); _late(a[0])
			elif Time.get_ticks_msec() > a[1] or a[0].get_status() != StreamPeerTCP.STATUS_CONNECTED: a[0].disconnect_from_host(); _asking.erase(a)
	if _seek.size(): _search(dt)
	for id in _pending.keys():
		if Time.get_ticks_msec() - _pending[id] > 5000: _pending.erase(id); multiplayer.multiplayer_peer.disconnect_peer(id)

## La respuesta tiene que salir antes de cortar.
func _late(c: StreamPeerTCP) -> void:
	await get_tree().create_timer(0.5).timeout
	c.disconnect_from_host()

func _search(dt: float) -> void:
	_next -= dt
	if _next <= 0:
		_next = 1.0
		for s in _seek:
			for to in s[1]:
				s[0].set_dest_address(to, SEARCH); s[0].put_packet(QUESTION.to_utf8_buffer())
	for s in _seek:
		while s[0].get_available_packet_count() > 0:
			var raw: PackedByteArray = s[0].get_packet()
			var ip: String = s[0].get_packet_ip()
			if raw.size() > 1000: continue
			var j = JSON.parse_string(raw.get_string_from_utf8())
			if not (j is Dictionary and j.get("game") == "claudiowars" and j.get("port") is float): continue
			var id := str(j.get("id", ip)).left(40)
			if games.has(id) and not games[id].ip.begins_with("127."): ip = games[id].ip       # una partida contesta por varias redes
			games[id] = {"ip": ip, "name": str(j.get("name", "")).left(24), "port": int(j.port), "players": int(j.get("players", 0)), "duel": bool(j.get("duel", false)), "version": str(j.get("version")), "t": Time.get_ticks_msec()}
			games_changed.emit()
	for id in games.keys():
		if Time.get_ticks_msec() - games[id].t > 4000: games.erase(id); games_changed.emit()

func _exit_tree() -> void:         # al cerrar la ventana también se guarda la partida y se cierra el puerto
	stop(); router.finish()

# ---------------------------------------------------------------- la entrada desde internet
## Pide al router que deje pasar a los amigos (UPnP), y lo deshace al final. Tarda unos segundos, así que va aparte.
class Router:
	var state := "idle"            # idle, asking, open (address dice qué escribir), shared (el operador comparte la IP), no
	var address := ""
	var _upnp: UPNP
	var _thread: Thread
	var _port := 0                 # aquí
	var _out := 0                  # en el router

	func open(p: int) -> void:
		finish()
		state = "asking"; address = ""; _port = p
		UPNPDevice.new()                                                 # Godot quiere ver las dos clases antes en el hilo principal
		_thread = Thread.new(); _thread.start(_ask.bind(UPNP.new()))

	func _ask(u: UPNP) -> void:
		if u.discover(2500, 2, "InternetGatewayDevice") != UPNP.UPNP_RESULT_SUCCESS or u.get_gateway() == null or not u.get_gateway().is_valid_gateway(): state = "no"; return
		var ip := u.query_external_address()
		if not is_public(ip): state = "shared" if ip.count(".") == 3 else "no"; return
		for q in range(_port, _port + 5):                                # si otro PC de la casa ya tiene el puerto, el siguiente
			if not _map(u, q, "UDP"): continue
			_map(u, q, "TCP")                                            # para que el lanzador sepa qué juego es
			_upnp = u; _out = q; address = Net.shown(ip, q); state = "open"; return
		state = "no"

	## Seis horas, por si no da tiempo a cerrarlo. Algunos routers solo saben abrirlo para siempre.
	func _map(u: UPNP, q: int, what: String) -> bool:
		for time in [21600, 0]: if u.add_port_mapping(q, _port, "Claudio Party", what, time) == UPNP.UPNP_RESULT_SUCCESS: return true
		return false

	static func is_public(ip: String) -> bool:
		var n := ip.split(".")
		if n.size() != 4: return false
		var a := int(n[0]); var b := int(n[1])
		return not (a in [0, 10, 127] or a >= 224 or (a == 192 and b == 168) or (a == 172 and b >= 16 and b < 32) or (a == 100 and b >= 64 and b < 128) or (a == 169 and b == 254))

	func close() -> void:
		if _thread == null: return
		var before := _thread
		_thread = Thread.new()
		_thread.start(func():
			before.wait_to_finish()
			if _upnp: _upnp.delete_port_mapping(_out, "UDP"); _upnp.delete_port_mapping(_out, "TCP"); _upnp = null
			state = "idle")

	## Espera a que termine lo que esté en marcha.
	func finish() -> void:
		if _thread: _thread.wait_to_finish(); _thread = null
