class_name Profile extends RefCounted
## El perfil de Claudio Party de quien juega en este PC. Los ficheros son los de common/profile.py, que explica qué lleva
## cada uno y calcula el ELO; aquí solo se lee la ficha y se añaden partidas.

const SIDE := 48                 # la foto pequeña: SIDE x SIDE puntos de rojo, verde y azul, en base64

static func home() -> String:
	if OS.has_environment("CLAUDIO_PROFILES"): return OS.get_environment("CLAUDIO_PROFILES")
	var base := OS.get_environment("LOCALAPPDATA") if OS.has_environment("LOCALAPPDATA") else OS.get_environment("HOME").path_join(".local/share")
	return base.path_join("ClaudioParty" if OS.has_environment("LOCALAPPDATA") else "claudioparty").path_join("profiles")

static func _read(path: String) -> Dictionary:
	var j = JSON.parse_string(FileAccess.get_file_as_string(path)) if FileAccess.file_exists(path) else null
	return j if j is Dictionary else {}

static func _is_id(s) -> bool: return s is String and s.length() == 16 and s.is_valid_hex_number() and s == s.to_lower()

static func id() -> String:
	if not OS.has_environment("CLAUDIO_PROFILES"):                     # una prueba no juega en nombre de nadie
		for a in OS.get_cmdline_user_args(): if a.begins_with("--test="): return ""
	var who = OS.get_environment("CLAUDIO_PROFILE") if OS.has_environment("CLAUDIO_PROFILE") else _read(home().path_join("current.json")).get("id", "")
	return who if _is_id(who) and FileAccess.file_exists(home().path_join(who).path_join("profile.json")) else ""

static func clean_name(s) -> String:
	var out := ""
	for c in str(s): if c.unicode_at(0) >= 32 and c.unicode_at(0) != 127: out += c
	return out.strip_edges().left(12).strip_edges()

## Lo que los demás llegan a saber. Sin perfil, solo un nombre.
static func card(fallback := "") -> Dictionary:
	var who := id()
	if who == "": return {"id": "", "name": clean_name(fallback), "elo": null, "rated": 0, "face": ""}
	var p := _read(home().path_join(who).path_join("profile.json"))
	var all = p.get("elo", {})
	var e = all.get("claudiowars", {}) if all is Dictionary else {}
	return clean({"id": who, "name": p.get("name", "?"), "elo": e.get("elo", 1000.0), "rated": e.get("rated", 0), "face": p.get("face", "")})

## La ficha que manda otro PC. Lo que no tiene sentido se quita.
static func clean(raw) -> Dictionary:
	var c: Dictionary = raw if raw is Dictionary else {}
	var who: String = c.get("id") if _is_id(c.get("id")) else ""
	var face = c.get("face", "")
	if not face is String or face.length() != SIDE * SIDE * 4 or Marshalls.base64_to_raw(face).size() != 3 * SIDE * SIDE: face = ""
	var e = c.get("elo")
	return {"id": who, "name": clean_name(c.get("name", "")), "elo": clampf(e, 0, 5000) if who != "" and (e is float or e is int) else null, "rated": int(c.get("rated", 0)) if c.get("rated") is float or c.get("rated") is int else 0, "face": face}

static func new_id() -> String: return Crypto.new().generate_random_bytes(8).hex_encode()

## Añade una partida al perfil de este PC, si ha jugado en ella. Solo una vez.
static func keep(game: Dictionary, cards: Array) -> void:
	var who := id(); var me := -1
	if who == "" or game.is_empty(): return
	for i in game.players.size(): if game.players[i].id == who: me = i
	if me < 0: return
	var folder := home().path_join(who)
	var path := folder.path_join("matches.jsonl")
	if FileAccess.file_exists(path) and FileAccess.get_file_as_string(path).contains('"id":"%s"' % game.id): return
	var line := game.duplicate(); line["me"] = me
	var f := FileAccess.open(path, FileAccess.READ_WRITE if FileAccess.file_exists(path) else FileAccess.WRITE)
	if f == null: return
	f.seek_end(); f.store_string(("\n" if f.get_length() > 0 and not _ends_line(path) else "") + JSON.stringify(line, "", false) + "\n"); f.close()
	var people := _read(folder.path_join("people.json")); var news := false
	for c in cards:
		if c.id != "" and c.id != who: people[c.id] = {"name": c.name, "face": c.face if c.face != "" else people.get(c.id, {}).get("face", "")}; news = true
	if news:
		f = FileAccess.open(folder.path_join("people.json"), FileAccess.WRITE)
		if f: f.store_string(JSON.stringify(people, "", false)); f.close()

static func _ends_line(path: String) -> bool:
	var f := FileAccess.open(path, FileAccess.READ); f.seek(f.get_length() - 1)
	return f.get_8() == 10
