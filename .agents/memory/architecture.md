# Architecture (durable facts)

- Presentation: Quickshell 0.3.2 / Qt 6.12 QML. `MacShell/MacBar.qml`
  (menu bar, Spotlight, Control Center, popovers, OSD HUD), `MacShell/MacDock.qml`
  (Dock + grouped PipeWire previews), `shell.qml` entry.
- KDE adapters in `MacShell/Plasma/`: `PlasmaBackend` (bridge client),
  `PlasmaVisuals` (renderer state + glass region registry), `PlasmaWindow`,
  `PlasmaAppMenu` (DBusMenu), `PlasmaAppearance`, Milou runner, `DockIdentity.js`.
- Window identity/actions: `kwin/main.js` scripting bridge, stable UUIDs,
  desktop-entry identity; stale/ambiguous targets rejected.
- Backend: Python D-Bus bridge (`backend/macshell-plasma-bridge`,
  `bridge_core.py`, `appmenu.py`); glass controller `backend/glass.py`
  (preferences, surface registry, effect acknowledgement, fallback).
- Integrations (`integrations/`): KDE-guarded reversible adapters — appearance,
  CSD/GTK traffic lights, OSD policy (reference lease/CAS pattern), plasma
  services (search-folders, wallpaper), shortcuts.
- Installer (`packaging/`): transactional, backs up managed destinations,
  preserves later edits on uninstall, no system packages, no effect activation.
- Native services own auth/notifications/clipboard/recording/appearance.
  No second shell or daemon; previews stream only while visible.
- Branches: `main` = 0.2.0 stable (+ GitHub-template cleanup commit);
  development on `feat/0.3.0-tahoe-parity`. Divergence is intentional; do not
  merge/rebase/reset without explicit instruction.
