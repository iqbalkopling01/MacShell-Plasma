"""Optional real Qt6 test for the window model in isolation.

Requires PySide6 in the test environment, not in the installed bridge runtime.
Quickshell, a Wayland compositor, and a desktop session are not required here.
"""
import os
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import QObject, QUrl, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine, QQmlComponent, QQmlExpression


class Backend(QObject):
    def __init__(self):
        super().__init__()
        self.received = []

    @Slot("QVariantMap")
    def action(self, command):
        self.received.append(command)


app = QGuiApplication([])
engine = QQmlEngine()
component = QQmlComponent(engine)
source = Path(__file__).resolve().parents[2] / "MacShell" / "Plasma" / "PlasmaWindow.qml"
# Keep the original source unchanged, but avoid the source directory's qmldir
# implicitly resolving the separate Quickshell-dependent backend singleton.
component.setData(source.read_bytes(), QUrl("file:///tmp/PlasmaWindowIsolatedTest.qml"))
if component.isError():
    raise RuntimeError("\n".join(error.toString() for error in component.errors()))
window = component.create()
assert window is not None
backend = Backend()
window.setProperty("backend", backend)
window.setProperty("state", {"id": "{test-uuid}", "title": "A Qt window", "canFullscreen": True, "canClose": True})
assert window.property("windowId") == "{test-uuid}"
assert window.property("canFullscreen") is True
for command in ("activate()", "setFullscreen(true)", "close()"):
    expression = QQmlExpression(engine.rootContext(), window, command)
    expression.evaluate()
    assert not expression.hasError(), expression.error().toString()
assert [item["action"] for item in backend.received] == ["focus", "fullscreen", "close"]
assert all(item["windowId"] == "{test-uuid}" for item in backend.received)
print("PlasmaWindow.qml passed isolated Qt6 offscreen properties and action dispatch.")
window.deleteLater()
