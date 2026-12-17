# Native application menus (0.2.0)

MacBar discovers application menu endpoints through Plasma's installed public `org.kde.taskmanager.TasksModel` roles `WinIdList`, `ApplicationMenuServiceName`, and `ApplicationMenuObjectPath`. The task UUID must match the active window in the existing KWin bridge. KWin scripting itself does not expose those C++ endpoint properties on the supported system.

The existing same-user Unix socket accepts only bounded `appmenu` requests; no new daemon or registrar is installed. Only an explicitly opted-in shell snapshot stream (`stream --appmenus`) holds the marker; ordinary status/diagnostic subscribers do not. Peer disconnect releases it immediately through a GLib socket watch. Disabling the bar/application-menu widget restarts the existing stream without that capability. The existing bridge queues ownership of KDE’s `org.kde.kappmenuview` marker without replacing an existing Plasma owner; KDED then activates its native canonical registrar. `backend/appmenu.py` independently implements the canonical DBusMenu protocol. It pins the exporting unique D-Bus owner and window, issues asynchronous calls with two-second method timeouts and a six-second dispatch deadline, and validates active window and native screen lock before dispatch and on returned layouts. Exporter strings are plain text, not executable markup. Each layout is limited to 256 nodes and depth two, each session to 2048 cached nodes, labels to 512 characters; menus show sixteen rows per page with Back/Previous/More navigation.

`AboutToShow` precedes each root/submenu `GetLayout`; submenus load lazily. `LayoutUpdated` and `ItemsPropertiesUpdated` invalidate the displayed menu through the existing snapshot stream. Visible/enabled/toggle/separator state is retained. A click refreshes enabled/visible properties before issuing `Event(clicked)` and never retries an action. Active-window changes invalidate UI tokens. Unsupported applications show an explicit unavailable message under the application name; fabricated File/Edit/View titles are no longer displayed. Shell controls stay under the Apple/application menus.

Endpoint requests are accepted from the existing authenticated same-UID local transport, using native TasksModel discovery in the shell. The endpoint is not independently rediscovered by Python; this is a trusted same-user shell boundary, not an authorization channel for other users. Only the fixed DBusMenu interface and methods are invoked. No candidate GPL implementation was copied.

GTK support depends on an application exporting a usable native menu endpoint;
it is not implied by the KDE registrar being available. Plasma 6.8.3's separate
`gmenudbusmenuproxy` watches that registrar: activation adds `appmenu-gtk-module`
and `gtk-shell-shows-menubar=1` to GTK3 settings; registrar disappearance and
normal proxy teardown remove them. Its startup also clears them when no
registrar exists. These are native Plasma writes, not MacShell configuration
ownership. The audited host has no `appmenu-gtk-module` installed, but native
GTK GMenu exports can still be translated through X11 properties. This proxy
uses XCB; it does not establish equivalent support for native Wayland GTK
windows. Persisted `gtk-shell-shows-menubar=1` suppresses local GTK3 GMenu bars,
so cross-desktop isolation depends on native teardown; abrupt termination can
leave stale settings until native recovery. MacShell does not add a competing
GTK settings writer. Unsupported applications use the unavailable fallback.
The real-application menu gate below covers Dolphin, not all GTK apps.

The optional official Arch `appmenu-gtk-module`26.11.1-1 provides a separate
KWin Wayland backend and GMenuModel-to-DBusMenu translator. Its signed package
was extracted privately and tested without installing it. An owned GTK3 Wayland
GtkApplication GMenu fixture had no native endpoint without the module. With
the module, MacShell's existing TasksModel binding discovered “Fixture File”,
opened its real “Synthetic action” child and dispatched it through the existing
bridge; the application action ran. This validates a concrete missing-dependency
fix, not universal GTK support. Pointer navigation for this GTK fixture was not
tested; the separate Dolphin rendered/pointer gate remains distinct. See the
[sanitized module evidence](docs/public-validation/gtk-menu-module-020.json).

The LGPL-3.0-only package is optional and was not installed on the host during
this audit. Its normal distribution environment generator adds GTK_MODULES and
UBUNTU_MENUPROXY for future sessions; review that broader package effect before
installation. No MacShell adapter, global GTK_PATH, GTK_THEME or app wrapper is
needed. Existing GTK applications may need a user-coordinated restart to load
the module. GTK4 and applications without usable menu exports remain outside
this fixture's claim. Normal package removal and a future session restore the
package's environment contribution; native KDE still owns registrar-dependent
GTK settings, which MacShell must not overwrite.
Primary references: [official package](https://archlinux.org/packages/extra/x86_64/appmenu-gtk-module/)
and [upstream backends](https://gitlab.com/vala-panel-project/vala-panel-appmenu/-/blob/master/subprojects/appmenu-gtk-module/README.md).

Native source: [MenuProxy lifecycle and GTK writes](https://github.com/KDE/plasma-workspace/blob/v6.8.3/gmenu-dbusmenu-proxy/menuproxy.cpp).

The bridge also publishes `screenLocked` using the current owner of `org.freedesktop.ScreenSaver`. Startup, disconnection, owner loss, and query errors fail closed. A late startup query cannot override a more recent `ActiveChanged` event. Application menus and native preview users share this signal.

Validation so far: private real D-Bus exporter tests cover lazy population/click, last-moment disabled-state rejection, stale-window/lock rejection, superseded sessions, and decoder budgets. A regression covers late unlock-query races and spoofed signal senders. The isolated full shell loaded the new singleton without QML errors. Real Dolphin in a private Wayland session also passed UUID-matched endpoint discovery and rendered Edit/View menus (synthetic empty folder, `validation/appmenu-020`). An immutable-source private session then passed actual pointer navigation through View → Change View Mode → Details. Dolphin visibly switched to its Name/Size/Modified table, and the read-only row descriptor recorded native IDs 176/177 with no dispatch error. Evidence includes source hashes and synthetic-only screenshots. The final menu-view lease passed both private D-Bus/socket tests and actual Menu Bar toggle testing with the same native Dolphin process remaining open. Off released the marker, on reacquired it; terminating only the owned shell stream released the marker before normal reconnect reacquired it. `validation/appmenu-020/lifecycle-dolphin-result.json` records this final immutable-source gate. The separate application-menu widget switch uses the same capability binding but was not independently clicked in this gate.

Commands:

```
dbus-run-session -- env MACSHELL_TEST_PRIVATE_DBUS=1 python backend/tests/test_appmenu.py
dbus-run-session -- env MACSHELL_TEST_PRIVATE_DBUS=1 python backend/tests/test_screen_lock.py
python -m unittest discover -s backend/tests -p test_bridge_core.py
```

A separate no-registrar negative test loaded the same official module with
`UBUNTU_MENUPROXY=1`, no MacShell, a private bus, and a non-KDE desktop hint.
The module was verified in the fixture's process mappings; the canonical
registrar was absent. GTK reported `gtk-shell-shows-menubar=false`, and its
600×27 local GMenu bar was mapped and visibly rendered. This tests the native
fallback on owned nested KWin, not an actual Niri-session acceptance. Upstream
`support.c` watches registrar ownership and updates only process GtkSettings;
default `shell-override=true` restores local menus when the registrar disappears.
The module remains resident until the GTK process exits. Therefore package
installation intentionally affects future GTK3 processes across desktops, while
menu suppression follows registrar presence. It is not total session isolation
and adds no MacShell theme/config enforcement. GTK4 remains outside this module.
