"""Background service that starts macros from their triggers (types come from DLCs)."""
import logging
import threading
import time

from .registry import registry

log = logging.getLogger("wma")


class TriggerService:
    def __init__(self, load_all, fire, interval=1.0):
        self.load_all = load_all      # () -> list of macro dicts
        self.fire = fire              # (macro, trigger) -> None
        self.interval = interval
        self.state = {}               # (macro id, trigger index) -> dict
        self.paused = False
        self._macros = []
        self._dirty = True
        threading.Thread(target=self._loop, daemon=True).start()

    def reload(self):
        self._dirty = True

    def tick(self, now=None):
        now = now or time.time()
        if self._dirty:
            self._macros = [m for m in self.load_all() if m.get("triggers")]
            self._dirty = False
        for m in self._macros:
            for i, trig in enumerate(m["triggers"]):
                t = registry.triggers.get(trig.get("type"))
                if not t or trig.get("enabled") is False:
                    continue
                st = self.state.setdefault((m["id"], i, trig.get("type")), {})
                try:
                    if t.check(trig, st, now):
                        log.info(f"trigger {trig['type']} fired macro {m['name']!r}")
                        v = st.pop("vars", None)   # values the trigger hands the macro ({title}, {item_link}...)
                        self.fire(m, {**trig, "_vars": v} if v else trig)
                except Exception:
                    log.exception(f"trigger {trig.get('type')} failed")

    def _loop(self):
        while True:
            time.sleep(self.interval)
            if not self.paused and registry.triggers:
                self.tick()
