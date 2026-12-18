extends Node2D

const MODEL := "res://flag.m2d"
var player := Morph2DPlayer.new()
var parts: Array = []
var elapsed := 0.0
var canvas: Texture2D
var hierarchy := false

func _ready() -> void:
    var opened := player.open_model(MODEL)
    if not opened.is_empty() or not _verify():
        push_error("Morph2D probe failed: " + str(opened))
        get_tree().quit(1)
        return
    print("Morph2D OK: 5 poses, clamping, error recovery, close and reopen")
    if not _verify_hierarchy():
        push_error("Hierarchy verification failed")
        get_tree().quit(1)
        return
    print("Morph2D hierarchy OK: 9 poses")
    if "--hierarchy" in OS.get_cmdline_user_args():
        hierarchy = true
        get_window().content_scale_size = Vector2i(160, 144)
    elif not player.open_model(MODEL).is_empty():
        get_tree().quit(1)
        return
    if "--verify" in OS.get_cmdline_user_args():
        get_tree().quit()
    elif "--verify-pixels" in OS.get_cmdline_user_args():
        set_process(false)
        get_viewport().transparent_bg = true
        if hierarchy:
            for tilt in [-30.0, 0.0, 30.0]:
                for bend in [-1.0, 0.0, 1.0]:
                    player.set_parameter("tilt", tilt)
                    player.set_parameter("bend", bend)
                    parts = player.advance(0.0).parts
                    queue_redraw()
                    await RenderingServer.frame_post_draw
                    var rendered := get_viewport().get_texture().get_image()
                    var overlap := Vector2(56, 100) + Vector2(1, -52).rotated(deg_to_rad(tilt))
                    if rendered == null or rendered.get_size() != Vector2i(160, 144) or rendered.get_pixelv(Vector2i(overlap)).to_html() != "ed624dff":
                        push_error("Hierarchy occlusion mismatch at " + str([tilt, bend]))
                        get_tree().quit(1)
                        return
            print("Morph2D pixels OK: 9 hierarchy poses")
            get_tree().quit()
            return
        for i in range(5):
            player.set_parameter("bend", (i - 2) * 0.5)
            parts = player.advance(0.0).parts
            queue_redraw()
            await RenderingServer.frame_post_draw
            var image := get_viewport().get_texture().get_image()
            var top := 8 + i * 4
            if not _check_pixels(image, top):
                push_error("Unexpected Godot pixels at pose " + str(i))
                get_tree().quit(1)
                return
        print("Morph2D pixels OK: 5 poses")
        get_tree().quit()

func _check_pixels(image: Image, top: int) -> bool:
    if image == null or image.get_size() != Vector2i(96, 96):
        return false
    print("right edge y=", top, " red=", image.get_pixel(79, top).to_html(),
        " teal=", image.get_pixel(79, top + 31).to_html())
    return (image.get_pixel(0, 0).a == 0 and image.get_pixel(79, top - 1).a == 0
        and image.get_pixel(79, top + 32).a == 0
        and image.get_pixel(13, 10).to_html() == "52617aff"
        and image.get_pixel(16, 16).to_html() == "ed624dff"
        and image.get_pixel(79, top).to_html() == "ed624dff"
        and image.get_pixel(79, top + 31).to_html() == "167e88ff")

func _verify() -> bool:
    var expected := [8, 12, 16, 20, 24]
    for i in range(5):
        var bend := (i - 2) * 0.5
        if not player.set_parameter("bend", bend).is_empty():
            return false
        var frame := player.advance(0.0)
        if frame.has("error") or frame.parts.size() != 2 or frame.value != bend:
            return false
        var pole: Dictionary = frame.parts[0]
        var cloth: Dictionary = frame.parts[1]
        var top: int = expected[i]
        if pole.id != "pole" or pole.vertices != PackedVector2Array([Vector2(12,8), Vector2(18,8), Vector2(18,88), Vector2(12,88)]):
            return false
        if cloth.id != "cloth" or cloth.vertices != PackedVector2Array([Vector2(16,16), Vector2(80,top), Vector2(80,top+32), Vector2(16,48)]):
            return false
        if cloth.texture.get_size() != Vector2(8,4) or cloth.indices != PackedInt32Array([0,1,2,0,2,3]):
            return false
        if cloth.uv != PackedVector2Array([Vector2.ZERO, Vector2.RIGHT, Vector2.ONE, Vector2.DOWN]):
            return false
    if player.set_parameter("bend", -2.0).get("warning", {}).get("code") != "clamped":
        return false
    if player.set_parameter("missing", 0.0).get("error", {}).get("code") != "unknown_parameter":
        return false
    if not player.open_model("res://project.godot").has("error") or player.advance(0.0).value != -1.0:
        return false
    player.close_model()
    if not player.advance(0.0).has("error"):
        return false
    return player.open_model(MODEL).is_empty() and player.advance(0.0).value == 0.0

func _verify_hierarchy() -> bool:
    if not player.open_model("res://hierarchy.m2d").is_empty():
        return false
    for tilt in [-30.0, 0.0, 30.0]:
        for bend in [-1.0, 0.0, 1.0]:
            if not player.set_parameter("tilt", tilt).is_empty() or not player.set_parameter("bend", bend).is_empty():
                return false
            var frame := player.advance(0.0)
            var pole: PackedVector2Array = frame.parts[0].vertices
            var cloth: PackedVector2Array = frame.parts[1].vertices
            if pole[4] != cloth[0] or pole[7] != cloth[5]:
                return false
            var tip := Vector2(56, 100) + Vector2(64, -56 + 14*bend).rotated(deg_to_rad(tilt))
            if not cloth[4].is_equal_approx(tip):
                return false
    return true

func _process(delta: float) -> void:
    elapsed += delta
    player.set_parameter("bend", sin(elapsed * 2.0))
    if hierarchy:
        player.set_parameter("tilt", 30.0 * sin(elapsed))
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
            part.vertices, PackedColorArray([Color(1, 1, 1, part.opacity)]), part.uv, PackedInt32Array(),
            PackedFloat32Array(), part.texture.get_rid())

func _exit_tree() -> void:
    canvas = null
    parts.clear()
    player.close_model()
