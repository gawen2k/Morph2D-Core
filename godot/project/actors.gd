extends Node2D

var player := Morph2DPlayer.new()
var elapsed := 0.0
var dialogue := false
var parts: Array = []
var canvas: Texture2D
var heading := 45.0
var aim := 90.0
var locked := true
var armor := false

func load_actor(talking: bool) -> bool:
    player.close_model()
    parts.clear()
    canvas = null
    elapsed = 0
    dialogue = talking
    var path := "res://portrait.m2d" if talking else "res://knight.m2d"
    return player.open_model(path).is_empty()

func _ready() -> void:
    if not verify_flag() or not verify() or not load_actor(false):
        push_error("Morph2D actor comparison failed")
        set_process(false)
        get_tree().quit(1)
        return
    print("Morph2D actors OK: 256 run poses, 16 dialogue poses, reopen")
    if "--verify" in OS.get_cmdline_user_args():
        get_tree().quit()

func verify_flag() -> bool:
    if not player.open_model("res://flag.m2d").is_empty():
        return false
    for i in range(5):
        if not player.set_parameter("bend", (i-2)*0.5).is_empty():
            return false
        var pose := player.advance(0.0)
        if pose.parts[1].vertices[1] != Vector2(80, 8+4*i):
            return false
    print("Morph2D flag OK: 5 poses")
    return true

func verify() -> bool:
    var records = JSON.parse_string(FileAccess.get_file_as_string("res://reference.json"))
    if not records is Array or records.size() != 272:
        return false
    var start := Time.get_ticks_usec()
    for i in range(records.size()):
        if (i == 0 or i == 256) and not load_actor(i == 256):
            return false
        var ref: Dictionary = records[i]
        if not player.example_pose(dialogue, float(ref.time), float(ref.heading), float(ref.aim), float(ref.attack), 0.0).is_empty():
            return false
        var frame := player.advance(0.0)
        if frame.has("error"):
            return false
        if dialogue:
            if frame.canvas.get_image().get_data().hex_encode().sha256_text() != ref.hash:
                return false
            continue
        var capture := player.capture()
        if capture.has("error") or capture.rgba.hex_encode().sha256_text() != ref.hash:
            push_error("SDK image mismatch at frame " + str(i))
            return false
        if frame.parts.size() != ref.parts.size():
            return false
        for j in range(frame.parts.size()):
            var got: Dictionary = frame.parts[j]
            var expected: Dictionary = ref.parts[j]
            if got.id != expected.id or got.vertices.size() != expected.vertices.size():
                return false
            for k in range(got.vertices.size()):
                var pt: Array = expected.vertices[k]
                if got.vertices[k].distance_to(Vector2(pt[0],pt[1])) > 0.0001:
                    return false
    print("Morph2D reference check us=", Time.get_ticks_usec()-start)
    if not load_actor(true) or not player.example_pose(true, 0.0, 0.0, 0.0, 0.0, 0.0).is_empty():
        return false
    return player.advance(0.0).canvas.get_image().get_data().hex_encode().sha256_text() == records[256].hash

func _unhandled_key_input(event: InputEvent) -> void:
    if not event.pressed or event.echo:
        return
    match event.keycode:
        KEY_SPACE: load_actor(not dialogue)
        KEY_A: armor = not armor
        KEY_F: locked = not locked
        KEY_LEFT: heading -= 11.25
        KEY_RIGHT: heading += 11.25
        KEY_UP: aim += 11.25
        KEY_DOWN: aim -= 11.25

func _process(delta: float) -> void:
    elapsed += delta
    var angle := heading if locked else fmod(heading + elapsed*45, 360.0)
    var target := aim if locked else angle + aim - heading
    var t := fmod(elapsed, 2.0 if dialogue else 1.0)
    if not player.example_pose(dialogue, t, angle, target, sin(t*TAU), float(armor)).is_empty():
        return
    var frame := player.advance(delta)
    canvas = frame.get("canvas")
    parts = frame.parts
    queue_redraw()

func _draw() -> void:
    if canvas:
        draw_texture(canvas, Vector2.ZERO)
        return
    for part in parts:
        RenderingServer.canvas_item_add_triangle_array(get_canvas_item(), part.indices,
            part.vertices, PackedColorArray([Color.WHITE]), part.uv, PackedInt32Array(),
            PackedFloat32Array(), part.texture.get_rid())

func _exit_tree() -> void:
    player.close_model()
