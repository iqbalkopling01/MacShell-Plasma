pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

Singleton {
    id: root
    property var state: ({mode:"dark", effectiveMode:"dark", sync:true, macosButtons:true})
    readonly property string mode: state.mode || "dark"
    readonly property bool darkMode: state.effectiveMode !== "light"
    readonly property bool syncSystem: state.sync !== false
    readonly property bool macosButtons: state.macosButtons !== false
    readonly property bool csdEnabled: state.csdEnabled === true
    readonly property bool csdInstalled: state.csdInstalled === true
    readonly property string csdStatus: state.csdStatus || "GTK caption integration status is not yet available."
    readonly property bool chromeThemePolicyBlocked: state.chromeThemePolicyBlocked === true
    readonly property string chromeStatus: state.chromeStatus || "Browser theme policy status is not yet available."
    readonly property var appearanceConflicts: state.appearanceConflicts || []
    readonly property bool hasConflicts: appearanceConflicts.length > 0
    readonly property bool sessionOwned: state.sessionOwned === true
    readonly property bool profileEnabled: state.profileEnabled === true
    function keepCurrentAppearance() { send({op:"apply",conflictChoice:"keep"}); }
    function applyMacShellAppearance() { send({op:"apply",mode:state.requestedMode || mode,sync:true,conflictChoice:"apply"}); }
    function setProfileEnabled(value) { send({op:"profile",enabled:!!value}); }
    readonly property bool busy: state.busy === true
    readonly property string error: state.error || ""
    readonly property string statusText: syncSystem ? "KDE: " + (state.colorScheme || "System palette") : "MacShell appearance only"
    property bool shuttingDown: false
    function send(message) {
        if (!watcher.running) return;
        watcher.write(JSON.stringify(message) + "\n");
    }
    function setMode(value) { if (["light","dark","auto"].indexOf(value) >= 0) send({op:"apply",mode:value}); }
    function setSyncSystem(value) { send({op:"apply",sync:!!value}); }
    function setMacosButtons(value) { send({op:"apply",macosButtons:!!value}); }
    function setCsdEnabled(value) { send({op:"csd",enabled:!!value}); }
    Process {
        id: watcher
        command: [Quickshell.env("MACSHELL_PLASMA_PYTHON") || "python3", PlasmaBackend.dataRoot + "/integrations/appearance_watch.py", "stream"]
        running: true
        stdinEnabled: true
        stdout: SplitParser {
            onRead: line => {
                try { root.state = JSON.parse(line); }
                catch (e) { console.warn("Appearance state:", e); }
            }
        }
        stderr: SplitParser { onRead: line => console.warn("Appearance:",line) }
        onExited: { if (!root.shuttingDown) retry.restart(); }
    }
    Timer { id: retry; interval: 3000; onTriggered: watcher.running = true }
    Component.onDestruction: { shuttingDown = true; retry.stop(); }
}
