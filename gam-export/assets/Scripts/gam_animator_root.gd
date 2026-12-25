@tool
extends Node2D

## Keep the original playback API on the scene root. Only the child stores state.
signal animation_changed
signal animation_finished
signal animation_looped
signal frame_changed
signal sprite_frames_changed
signal audio_triggered(frame_index: int, stream: AudioStream)

const PREVIEW_PROPERTIES = [
	&"preview_animation", &"preview_frame", &"playback_fps", &"preview_playing", &"animation_configs"
]
const SPRITE_PROPERTIES = [
	&"sprite_frames", &"animation", &"autoplay", &"frame", &"frame_progress", &"speed_scale",
	&"centered", &"offset", &"flip_h", &"flip_v"
]


func _ready() -> void:
	var sprite = $AnimatedSprite2D
	sprite.animation_changed.connect(animation_changed.emit)
	sprite.animation_finished.connect(animation_finished.emit)
	sprite.animation_looped.connect(animation_looped.emit)
	sprite.frame_changed.connect(frame_changed.emit)
	sprite.sprite_frames_changed.connect(sprite_frames_changed.emit)
	if sprite.has_signal(&"audio_triggered"):
		sprite.audio_triggered.connect(audio_triggered.emit)
	if Engine.is_editor_hint():
		sprite.property_list_changed.connect(notify_property_list_changed)
		notify_property_list_changed()


# Mirror the child's Inspector controls without saving duplicate values on the root.
func _get_property_list() -> Array[Dictionary]:
	var controls: Array[Dictionary] = []
	var sprite := get_node_or_null("AnimatedSprite2D")
	if Engine.is_editor_hint() and sprite:
		for prop in sprite.get_property_list():
			if prop.name in PREVIEW_PROPERTIES:
				prop.usage = PROPERTY_USAGE_EDITOR
				controls.append(prop)
	return controls


func _get(property: StringName) -> Variant:
	if property in SPRITE_PROPERTIES or property in PREVIEW_PROPERTIES:
		var sprite := get_node_or_null("AnimatedSprite2D")
		if sprite:
			return sprite.get(property)
	return null


func _set(property: StringName, value: Variant) -> bool:
	if property in SPRITE_PROPERTIES or property in PREVIEW_PROPERTIES:
		var sprite := get_node_or_null("AnimatedSprite2D")
		if sprite:
			sprite.set(property, value)
			return true
	return false


func play_with_offset(anim_name: StringName = &"", custom_speed: float = 1.0, from_end: bool = false) -> void:
	$AnimatedSprite2D.play_with_offset(anim_name, custom_speed, from_end)


func play_backwards_with_offset(anim_name: StringName = &"") -> void:
	$AnimatedSprite2D.play_backwards_with_offset(anim_name)


func stop_with_offset() -> void:
	$AnimatedSprite2D.stop_with_offset()


func pause_with_audio() -> void:
	$AnimatedSprite2D.pause_with_audio()


func play(anim_name: StringName = &"", custom_speed: float = 1.0, from_end: bool = false) -> void:
	$AnimatedSprite2D.play(anim_name, custom_speed, from_end)


func play_backwards(anim_name: StringName = &"") -> void:
	$AnimatedSprite2D.play_backwards(anim_name)


func pause() -> void:
	$AnimatedSprite2D.pause()


func stop() -> void:
	$AnimatedSprite2D.stop()


func is_playing() -> bool:
	return $AnimatedSprite2D.is_playing()


func get_playing_speed() -> float:
	return $AnimatedSprite2D.get_playing_speed()


func set_frame_and_progress(frame: int, progress: float) -> void:
	$AnimatedSprite2D.set_frame_and_progress(frame, progress)


func play_pause() -> void:
	$AnimatedSprite2D.play_pause()


func next_frame() -> void:
	$AnimatedSprite2D.next_frame()


func previous_frame() -> void:
	$AnimatedSprite2D.previous_frame()
