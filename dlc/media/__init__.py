"""Media DLC: the keyboard's media keys as steps (Spotify, browsers, anything that listens to them)."""
from core import inputs as IN
from core.inputs import sleep
from core.registry import ActionType

KEYS = {"play / pause": "media_play_pause", "next track": "media_next", "previous track": "media_previous",
        "volume up": "media_volume_up", "volume down": "media_volume_down", "mute / unmute": "media_volume_mute"}


def run_media(step, ctx):
    for _ in range(max(1, int(step.get("times", 1)))):
        IN.tap(KEYS[step.get("do", "play / pause")], 0.02)
        if not sleep(0.03, ctx.stop):
            return


def run_volume(step, ctx):
    """Windows moves 2% per volume key: all the way down, then up to the level."""
    level = max(0, min(100, int(float(ctx.expand(str(step.get("level", 30)))))))
    for name, n in (("media_volume_down", 50), ("media_volume_up", round(level / 2))):
        for _ in range(n):
            if ctx.stop.is_set():
                return
            IN.tap(name)


def register(registry):
    G = "Media"
    registry.add(ActionType("m_key", "Media control", "music", G, run_media, [
        {"key": "do", "label": "Do", "type": "select", "default": "play / pause", "options": list(KEYS)},
        {"key": "times", "label": "Times", "type": "number", "default": 1, "min": 1}], "{do}"))
    registry.add(ActionType("m_volume", "Set volume", "volume", G, run_volume, [
        {"key": "level", "label": "Volume % (steps of 2)", "type": "number", "default": 30, "min": 0}], "{level}%"))
