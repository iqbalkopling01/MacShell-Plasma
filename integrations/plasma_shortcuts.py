#!/usr/bin/env python3
"""Native KDE shortcut configuration, conflict checks and reversible ownership."""
from __future__ import annotations
import argparse, fcntl, json, os, sys
from pathlib import Path
from PyQt6.QtGui import QKeySequence

DEFAULTS = {"primary": "Meta", "alternate": "Meta+Space", "capture": "Meta+Shift+5"}
ACTIONS = {
    "primary": ["kwin", "macshell-spotlight-primary", "KWin", "MacShell Spotlight (primary)"],
    "alternate": ["kwin", "macshell-spotlight-alternate", "KWin", "MacShell Spotlight (alternate)"],
    "capture": ["kwin", "macshell-capture-hud", "KWin", "MacShell Capture & Recording HUD"],
}
LEGACY = ["plasmashell", "activate application launcher", "plasmashell", "Activate Application Launcher"]
META = 16777250


def encode(value):
    value = value.strip()
    if not value or value.lower() == "none": return []
    sequence = QKeySequence.fromString(value, QKeySequence.SequenceFormat.PortableText)
    if sequence.count() != 1 or not sequence[0].toCombined():
        raise ValueError("Use one valid key combination, for example Meta or Meta+Space")
    code = sequence[0].toCombined()
    if code < 0x01000000 or (code & 0x01ffffff) == 0x01ffffff:
        raise ValueError("Use a valid special key or a modified key combination")
    return [code]


def decode(keys):
    return QKeySequence(keys[0]).toString(QKeySequence.SequenceFormat.PortableText) if keys else ""


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".new")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.chmod(0o600)
    temporary.replace(path)


def kde_session_active():
    if os.environ.get("MACSHELL_NESTED_REFRACTION") == "1" or os.environ.get("WAYLAND_DISPLAY") == "macshell-refraction-nested":
        return False
    return "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper().split(":")


class NativeAPI:
    def __init__(self):
        import dbus
        self.dbus = dbus
        self.bus = dbus.SessionBus()
        if not self.bus.name_has_owner("org.kde.kglobalaccel"):
            raise RuntimeError("KDE global shortcuts service (org.kde.kglobalaccel) is not active")
        self.api = dbus.Interface(self.bus.get_object("org.kde.kglobalaccel", "/kglobalaccel"), "org.kde.KGlobalAccel")
    def get(self, action): return [int(x) for x in self.api.shortcut(action) if int(x)]
    def owner(self, key): return [str(x) for x in self.api.action(key)]
    def put(self, action, keys):
        self.api.setForeignShortcut(action, self.dbus.Array(keys, signature="i"))
        if self.get(action) != keys: raise RuntimeError("KDE did not accept shortcut for " + action[1])
    def registered(self):
        existing = [list(x)[:2] for x in self.api.allActionsForComponent(["kwin", "", "", ""])]
        return all(action[:2] in existing for action in ACTIONS.values())
    def unregister(self, action): self.api.unregister(*action[:2])


class Manager:
    def __init__(self, api, config, state): self.api, self.config, self.state = api, config, state
    def preferences(self):
        if not self.config.exists(): return dict(DEFAULTS)
        data = json.loads(self.config.read_text())
        return {k: str(data.get(k, v)) for k, v in DEFAULTS.items()}
    def lease(self): return json.loads(self.state.read_text()) if self.state.exists() else None
    def status(self):
        prefs = self.preferences(); active = self.lease() is not None and self.api.registered()
        actual = {k: decode(self.api.get(a)) for k, a in ACTIONS.items()} if active else prefs
        audit = {key: self.api.owner(encode(key)[0]) for key in ["Meta", "Meta+Space", "Meta+Shift+5", "Meta+V", "Meta+L"]}
        return {"ok": True, "active": active, "shortcuts": actual, "defaults": DEFAULTS, "audit": audit}
    def apply(self, prefs=None):
        if not self.api.registered(): raise RuntimeError("Start MacShell before configuring its shortcuts")
        effective = self.preferences()
        if prefs is not None:
            effective.update(prefs)
        keys = {k: encode(effective[k]) for k in DEFAULTS}
        flat = [key for values in keys.values() for key in values]
        if len(flat) != len(set(flat)): raise ValueError("Configured shortcuts must differ")
        for key in flat:
            owner = self.api.owner(key)
            if owner and owner[:2] not in [a[:2] for a in ACTIONS.values()] and not (key == META and owner[:2] == LEGACY[:2]):
                raise ValueError("Shortcut already belongs to " + (owner[3] if len(owner) > 3 else owner[1]))
        old = self.lease(); legacy_now = self.api.get(LEGACY)
        original = old["legacy_original"] if old and legacy_now == old["legacy_applied"] else legacy_now
        if META in flat:
            legacy_next = [k for k in legacy_now if k != META]
        elif old and legacy_now == old["legacy_applied"]:
            legacy_next = original
        else: legacy_next = legacy_now
        lease = {"legacy_original": original, "legacy_applied": legacy_next, "owned": keys}
        # Journal before changing KDE; restore() also handles interrupted startup.
        atomic_json(self.state, lease)
        before = [(action, self.api.get(action)) for action in ACTIONS.values()] + [(LEGACY, legacy_now)]
        try:
            for action in ACTIONS.values(): self.api.put(action, [])
            self.api.put(LEGACY, legacy_next)
            for name, action in ACTIONS.items(): self.api.put(action, keys[name])
            atomic_json(self.config, {k: decode(v) for k, v in keys.items()})
        except Exception:
            for action in ACTIONS.values(): self.api.put(action, [])
            for action, values in reversed(before): self.api.put(action, values)
            if old: atomic_json(self.state, old)
            else: self.state.unlink(missing_ok=True)
            raise
        return self.status()
    def restore(self):
        lease = self.lease()
        if lease:
            # Preserve edits made through KDE's native Shortcuts page too.
            if self.api.registered():
                current = {k: self.api.get(a) for k, a in ACTIONS.items()}
                if current != lease["owned"]:
                    atomic_json(self.config, {k: decode(v) for k, v in current.items()})
            for action in ACTIONS.values(): self.api.put(action, [])
            if self.api.get(LEGACY) == lease["legacy_applied"]:
                self.api.put(LEGACY, lease["legacy_original"])
            self.state.unlink(missing_ok=True)
        for action in ACTIONS.values(): self.api.unregister(action)
        try: self.api.unregister(["kwin", "macshell-glass-fallback", "KWin", "MacShell Instant Native Blur Fallback"])
        except Exception: pass
        try: self.api.unregister(["kwin", "macshell-tile-popover", "KWin", "MacShell Window Move & Resize"])
        except Exception: pass
        return {"ok": True, "restored": bool(lease)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["status", "activate", "restore", "set", "reset"])
    p.add_argument("name", nargs="?", choices=list(DEFAULTS)); p.add_argument("value", nargs="?", default="")
    a = p.parse_args(argv)
    config = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home()/".config")))/"macshell-plasma/shortcuts.json"
    state = Path(os.environ.get("XDG_STATE_HOME", str(Path.home()/".local/state")))/"macshell-plasma-shortcuts/lease.json"
    if not kde_session_active():
        if a.mode == "restore":
            result = {"ok": True, "restored": False}
        elif a.mode == "status":
            result = {"ok": True, "active": False, "shortcuts": Manager(None, config, state).preferences(), "defaults": DEFAULTS, "audit": {}}
        else:
            raise RuntimeError("KDE global shortcuts require an active KDE session")
        print(json.dumps(result, ensure_ascii=False)); return 0
    state.parent.mkdir(parents=True, exist_ok=True)
    with (state.parent/"lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if a.mode == "restore":
            try:
                api = NativeAPI()
            except Exception:
                result = {"ok": True, "restored": False}
            else:
                result = Manager(api, config, state).restore()
        else:
            manager = Manager(NativeAPI(), config, state)
            if a.mode == "status": result = manager.status()
            else:
                prefs = dict(DEFAULTS) if a.mode == "reset" else manager.preferences()
                if a.mode == "set":
                    if a.name is None: p.error("set requires primary, alternate, or capture")
                    prefs[a.name] = a.value
                result = manager.apply(prefs)
    print(json.dumps(result, ensure_ascii=False)); return 0

if __name__ == "__main__":
    try: raise SystemExit(main())
    except Exception as error:
        print(json.dumps({"ok": False, "error": str(error)})); raise SystemExit(1)
