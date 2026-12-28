# MacShell Plasma changelog

## 0.3.0-rc (draft — unreleased, pending main-desktop acceptance)

> **Release Gate Notice:** This is a local release-candidate draft on `feat/0.3.0-tahoe-parity`. `PORT-VERSION` is **not** bumped and no tag or push has been published. **Main-desktop acceptance for P0.1–P2.4 remains `NOT TESTED`** and is the mandatory gate before cutting `0.3.0`.

### Summary of P0.1–P2.4 with Evidence Levels

- **P0.1 — Reversible Plasma OSD suppression & Tahoe adaptive HUD (`1659ef4`):** KDE-guarded CAS lease (`integrations/osd_policy.py`) suppressing duplicate Plasma OSD while MacShell runs, restoring original `[OSD] Enabled` on uninstall/stop, Niri/Hyprland no-op, and adaptive Light/Dark top-right HUD. *Evidence:* unit + mocked service + synthetic install/uninstall PASS; **main-desktop acceptance: NOT TESTED**.
- **P0.2 — Borderless Tahoe Menu Bar + Clear/Tinted Liquid Glass modes (`1659ef4`):** Borderless transparent Menu Bar by default (frosted when maximized window abuts) and Clear vs Tinted glass variants synchronized across bar, popovers, and Control Center with `Ctrl+Alt+Shift+G` Native Blur fallback intact. *Evidence:* unit/contract + Qt 6.12 compile PASS; **main-desktop acceptance: NOT TESTED**.
- **P0.3 — `subRects` Liquid Morphing, translucent Dock previews & damped springs (`9e47cdf`, `1f1a843`):** Unified analytical SDF morphing for Spotlight pill↔results and MacBar active dropdowns, translucent `GroupedWindowPreview.qml` cards with rounded capture mask + close (`×`) pill, and zero-FBO damped `Spring` popovers. *Evidence:* unit/contract + synthetic `RunSelfTest()` + nested KWin 6.8.3 PASS; **main-desktop acceptance: NOT TESTED**.
- **P0.4 — Fractional HiDPI scale support in `refraction.cpp` (`1f1a843`):** Exact logical-to-device mapping and clipping at `1.0x`, `1.25x`, `1.5x`, and `2.0x` output scales inside `effects/macshell-refraction/refraction.cpp`. *Evidence:* synthetic `RunSelfTest()` + nested KWin 6.8.3 (`1.0x–2.0x`, `P95 = 16.67 ms`, `0` frames > 20 ms) PASS; **main-desktop acceptance: NOT TESTED** (main compositor binary remains locked at `0.2.0` until approved staging + fresh login).
- **P1.1 — Spotlight overhaul (`5db963d`):** Inline Klipper Clipboard tab + retention selector, `Alt+1..4` mode switching, Baloo-independent `search-local` (folders, PDFs, images, archives), always-on calculator/unit conversions (SI + IEC), Quick Actions, and stale-query guards. *Evidence:* unit/contract + Qt 6.12 compile + nested KWin 6.8.3 (`0` QML errors) PASS; **main-desktop acceptance: NOT TESTED**.
- **P1.2 — Control Center overhaul (`1890096`):** Interactive MPRIS media scrubber + player switcher, timed Focus presets (`NotificationManager`), Sound & Display subpages (Night Shift `2500K–6500K` + Dark Mode), CC Edit Mode Pin-to-Menu-Bar, and vertical category dots rail. *Evidence:* unit/contract + Qt 6.12 compile + nested KWin 6.8.3 PASS; **main-desktop acceptance: NOT TESTED**.
- **P1.3 — Tahoe Floating Capture & Recording HUD (`26bcf01`):** `Meta+Shift+5` bottom-center glass HUD pill (`5` capture/record modes, Options popover with timer/pointer/destination, red Stop + elapsed Menu Bar pill via native Spectacle SNI without auto-activation, lock-screen & countdown guards). *Evidence:* unit/contract + Qt 6.12 compile + nested KWin 6.8.3 (`0` QML errors, `513` samples `P95 = 16 ms`, `0` > 20 ms) PASS; **main-desktop acceptance: NOT TESTED**.
- **P1.4 — KDE Connect Continuity & Menu Bar Live Activities (`5f79f23`):** Clean-room `integrations/kdeconnect.py` zero-activation D-Bus client (`status`/`send-file`/`push-clipboard`/`ring`, XDG portal picker), Continuity CC card/subpage, Battery Popover phone battery, and zero-FBO `Spring` Menu Bar Live Activities capsule + popover. *Evidence:* unit/mocked D-Bus + Qt 6.12 compile + nested KWin 6.8.3 (`0` QML errors, `438` samples `P95 = 16 ms`, `0` > 20 ms) PASS; **main-desktop acceptance: NOT TESTED**.
- **P1.5 — MIT Tahoe Day/Night Dynamic Wallpaper Pair & Atomic Monitor Sync (`a2edb7c`):** Clean-room MIT vector SVGs (`tahoe-day.svg` / `tahoe-night.svg`), unconfigured auto-populate, `PlasmaAppearance.darkMode` sync, and KDE-guarded multi-monitor atomic sync with `0600` CAS lease + uninstall restore. *Evidence:* unit/contract + `public_export.py` + nested KWin 6.8.3 (`0` QML errors) PASS; **main-desktop acceptance: NOT TESTED**.
- **P2.1 — Tahoe Window Move & Resize Glass Popover + Opt-In Stage Manager Strip (`2563c8c`):** Green traffic-light hover/click + `Window` menu + keyboard-snap Move & Resize popover (Halves, Quarters, Center, Fill with balanced margins, exact prior-geometry/state Restore, multi-monitor & fractional-scale safe) backed by KWin `tile`/`setGeometry` actions, plus opt-in `StageManagerStrip.qml` gated behind a zero-cost `Loader` (off by default, global 4-stream PipeWire hard cap, overlap & fullscreen auto-hide). *Evidence:* unit/contract + Qt 6.12 compile + nested KWin 6.8.3 (`0` QML errors, `0` frames > 20 ms) PASS; **main-desktop acceptance: NOT TESTED**.
- **P2.2 — Pure Qt 6 SDDM Tahoe Login Theme & User-Scoped Wallpaper Staging Helper (`30084a9`):** Ported `themes/sddm-macshell/Scene.qml` & `Main.qml` from `Qt5Compat.GraphicalEffects` to pure Qt 6 `MultiEffect` (zero `Qt5Compat` imports left), Tahoe typography/specular clock + adaptive Light/Dark glass login capsule, and opt-in KDE-guarded user-scoped `$XDG_DATA_HOME/macshell-plasma-sddm` CAS staging helper (`integrations/sddm_wallpaper_sync.py`); KScreenLocker/PAM/host SDDM untouched. *Evidence:* unit + Qt 6.12 `qmllint`/`qmlcachegen` + standalone Light/Dark offscreen renders (`0` QML errors) + `public_export.py` PASS; **main-desktop SDDM acceptance: NOT TESTED** (by design, no host SDDM edits).
- **P2.3 — Offline-First Desktop Widgets Graduation (`59150bd`):** Graduated **Batteries** (UPower laptop/Bluetooth + KDE Connect phone rings with honest empty-state degradation), local **Notes** (`notes.md`), and interactive **Reminders** (`reminders.md`) in `WidgetVisual.qml`/`MacWidgets.qml`/`MacDock.qml`; removed hardcoded `darkGlass: true` so desktop widgets follow Light/Dark/Clear/Tinted Tahoe glass modes with dynamic interactive hit-test regions. *Evidence:* unit/contract + Qt 6.12 compile + nested KWin 6.8.3 (`0` QML errors, `360` samples `avg = 16.68 ms`, `0` frames > 20 ms) PASS; **main-desktop acceptance: NOT TESTED**.
- **P2.4 — Native Portal Dialog & Breeze/Darkly Menu-Chrome Consistency Helper (`42e12dc`):** Opt-in KDE-guarded `GTK_USE_PORTAL=1` session drop-in (`plasma-workspace/env/macshell-portal.sh`) + reversible Breeze/Darkly (`breezerc`/`darklyrc`) popup corner-radius/margin/opacity alignment (`integrations/portal_menu_consistency.py` + `integrations/appearance.py` hooks) backed by flock-locked CAS lease, full `--uninstall` restore, and strict Niri/Hyprland no-op. *Evidence:* unit + Niri/Hyprland no-op + isolated temp-HOME install/uninstall CAS cycle PASS; **main-desktop acceptance: NOT TESTED**.

## 0.2.0 — public source release, 2026-12-11

- Add clean-room MIT **True Liquid Glass** (`materialStyle=1`) and **`dual-kawase-v2`** multi-pass Dual-Kawase frosted blur pyramid + coherent full-surface backdrop damage expansion in `effects/macshell-refraction/refraction.cpp`, supporting both `"quickshell quickshell"` and staged `"qs qs"` window classes, automatic active-fullscreen suspension, user-scoped KDE-only `QT_PLUGIN_PATH` loading (no `sudo` required), and `Ctrl+Alt+Shift+G` instant Native Blur fallback (`Balanced` remains the conservative default).
- Add Baloo-independent bounded local folder search (`plasma_services.py search-folders`) merged into Spotlight (`MacBar.qml`) so local user folders appear and activate via `open-location` even when KDE Baloo indexing is disabled.
- Add dedicated top-bar **Battery & Power Popover** (`MacBar.qml`, `plasma_services.py`) separated from Control Center, exposing `UPower` percentage/state/source/ETA/Wattage/health, interactive Power Mode switching (`power-saver`, `balanced`, `performance`), and `Battery Settings…` (`kcm_powerdevilprofilesconfig`).
- Harden GTK3/GTK4 traffic-light persistence (`integrations/csd.py` `sync_session`, `appearance_watch.py`) across `kde-gtk-config` / `dconf` writes, Dark ↔ Light cycles, and KDE logout/login while keeping `$XDG_CURRENT_DESKTOP` KDE isolation and full `--uninstall` cleanup.
- Replace Apple trademark SVGs and unverified third-party rasters with original MIT vector SVGs (`macshell-mark-*.svg`, `macshell-logo.svg`, `assets/credits/*.svg`), blocked by `packaging/public_export.py`.
- Restore and focus the resolved native file-manager window, including minimized and other-desktop cases, instead of treating successful process launch as visible success. Preserve the user's default and reject unrelated FileManager1 owners.
- Add interactive grouped Dock previews with stable window identities, a pointer bridge, minimized-window cards and at most four native streams. Keep Dock input passive so preview clicks do not steal focus or break icon minimize. Main tests include two separate Chrome profiles.
- Remove repeated launcher verification from native Super dispatch by reusing the startup-verified runtime. Keep the search model idle while closed, reuse an empty background search surface while unlocked and defer hidden app cards. Main physical typing is confirmed; cold-login and fullscreen lifecycle checks remain open.

- Preserve the MacShell presentation layer and pinned upstream identity; use native KDE menus, KRunner search, KWin window identity and scoped live window previews.
- Verify Dock launch/focus/minimize/restore, grouping, previews, pinning, reorder and hide behavior through actual private pointer interactions. Verify Spotlight, Launchpad and native shortcuts through the genuine launcher with a matching Qt build.
- Preserve inherited Darkly and GTK traffic lights. Add explicit conflict handling and bounded session-profile restoration with per-key ownership and exact writer receipts; keep browser data and unrelated desktop settings shared.
- Report actual native service state and failures in Control Center, including rejected power-profile changes. Native Do Not Disturb now changes Plasma’s manual setting, observes the real effective inhibition state and distinguishes application-owned pauses. Verify native clipboard, Spectacle recording, MPRIS controls and existing widget persistence using owned private fixtures.
- Correct Advanced material clipping in transformed KWin render targets and require acknowledged active regions before reporting refraction. Verify actual backdrop displacement, dynamic geometry, hover animation, fullscreen and recovery privately. Grouped approval and exact system installation are complete; activation and main visual acceptance await a coordinated fresh compositor.
- Add reversible scoped Quickshell runtime selection, conservative renderer ABI/readiness checks, source-only export, license notices and isolated installer/recovery checks.
- Complete all seven mandatory main-desktop acceptance gates on KDE Plasma Wayland 6.8.3 (Dock hover/previews, Spotlight Baloo-independent folder search, Dark ↔ Light ↔ Dark + Chrome/Helium GTK traffic lights, `dual-kawase-v2` True Liquid Glass + `Ctrl+Alt+Shift+G` fallback, fullscreen video/real game auto-suspend, authenticated password lock/unlock & physical suspend/resume, and Plasma ↔ Niri ↔ Hyprland multi-DE isolation). See VALIDATION.md and RELEASE_CHECKLIST.md for verified scope and documented 100%-scale ABI boundaries.

## 0.1.4.3 — 2026-12-02

- Koreksi partial redraw KWin: pertahankan backdrop bersih, salin hanya piksel damage, gunakan BackgroundEffectItem native dan pemetaan clip device. Temuan pengguna setelah login mengungkap bahwa status Advanced aktif tidak membuktikan hasil visual benar; acceptance toolbar utama tetap terbuka sampai diuji pada proses KWin baru.

- Selesaikan diagnosis Chrome 148 GTK4 di lingkungan desktop utama: `--ui-toolkit=gtk` menyatukan penyedia mode warna dengan caption GTK. Pengguna mengonfirmasi Chrome gelap dengan traffic lights setelah restart. Helium tidak membutuhkan flag tambahan pada pengujian versi terpasang.
- Perbaiki penghentian Advanced akibat jendela fullscreen tidak aktif yang tertutup jendela lain. Uji nested covered→active fullscreen→regular membuktikan refraction berjalan, berhenti, lalu pulih. Binary terpasang; penerapannya pada proses KWin baru memerlukan login ulang.
- Audit port terhadap upstream yang dipatok dan hapus tombol Send Test Notification dari UI pengguna. Pertahankan shader, animasi, fitur dan perbaikan kompatibilitas yang sudah berfungsi; tidak menambah daemon atau halaman baru.

- Pulihkan Appearance desktop melalui palet WhiteSurDark/WhiteSur dan dekorasi Aurorae McSur-dark/WhiteSur yang benar-benar terpasang. Tombol close/minimize/maximize native berada di kiri; tidak menerapkan ulang Global Theme atau layout panel.
- Tambahkan sinkronisasi Appearance KDE dua arah, Auto yang mengikuti sistem, penyimpanan atomik dan rollback per-key. Hapus scheduler tema MacShell yang bersaing. Audit menemukan override tema/dekorasi hilang serta CSS GTK3 iNiR statis; tidak menyimpulkan autentikasi sendiri mengubah tema.
- Terapkan recovery GTK3 hanya untuk prefix generator yang cocok penuh, dengan backup hash dan pelestarian custom CSS. GTK4 X11 dan preferensi aplikasi memiliki batas yang dicatat, bukan klaim sinkronisasi universal.
- Perbaiki palet GTK4/X11 melalui warna eksplisit per keluarga; GTK3/4 Wayland/X11 lulus Light/Dark pada aplikasi terbuka dan baru, dengan CSS pengguna tetap utuh.
- Tambahkan keluarga caption native `macshell-gtk`/`macshell-gtk-dark` untuk Helium/Chrome. Uji browser menggunakan profil sementara/nested; keluarga tema sudah aktif pada sesi utama, tetapi mekanisme cache Light telah direproduksi terisolasi dan helper reload satu kali sudah terpasang; Chrome utama sudah dikonfirmasi; Helium utama masih menunggu konfirmasi title bar. Hapus hanya policy Chrome BrowserThemeColor setelah izin administratif, dengan rollback scoped; kebijakan keamanan dan update tidak diubah.
- Kembangkan PoC 0.1.4.2 menjadi Advanced Liquid Glass dengan backdrop GPU aktual, registrasi region MacShell eksplisit, geometry dinamis, scale, rounded clipping, texture reuse, pengawasan kegagalan dan fallback Native Blur. Tidak memakai screenshot loop atau capture framebuffer ke CPU.
- Integrasikan pilihan Translucent/Native Blur/Advanced dan kontrol material yang sesuai kemampuan, preview, reset, persistence serta tiga profil fungsional. Ultra meminta renderer Advanced; Gaming menonaktifkan blur/refraction/magnification.
- Validasi actual MacShell dalam KWin nested mencakup displacement, komponen dark/light, Settings movement/resize, Dock magnification, scaling, popup cycles, fallback dan unload/reload. Tambahkan video native 10 detik dengan konten sintetis serta benchmark tiga profil; GPU elapsed draw dipisahkan dari CPU submit dan interval presentasi.
- Sediakan source/binary tepat KWin 6.8.3, fingerprint library, installer terpisah, emergency disable TTY dan rollback scoped. Metadata plugin nonaktif secara default. **Setelah persetujuan eksplisit, plugin telah dipasang dan diaktifkan pada compositor utama.** Switching Translucent/Native/Advanced, Gaming, unload→Native Blur dan reload→Advanced lulus. Restart MacShell pukul 16:41 mempertahankan Advanced/Ultra, Dark dan sinkronisasi CSD.
- Pemulihan Appearance/dekorasi utama telah diuji; pengujian input Wayland/XWayland akhir lulus 26 klik Dock dan semua gate Spotlight. Percobaan awal tetap disimpan, termasuk gangguan fokus nested yang terdiagnosis sebagai aksi focus KWin yang benar. Lock/unlock, suspend/resume, login ulang dan reboot baru belum dilakukan. Acceptance keseluruhan belum dinyatakan selesai.
- Pertahankan riwayat di docs/0.1.4.2. Audit hash membuktikan kebijakan lock, aturan window, shortcut dan layout panel tidak berubah dari snapshot awal pekerjaan. Tidak ada perubahan driver, kernel, PRIME, bootloader atau PAM.

## 0.1.4.2 — 2026-12-01

- Perbaiki hasil Lock: periksa RequirePassword, reload kebijakan KDE, dan tunggu dua status aktif berurutan. Kegagalan D-Bus/timeout/password disabled dilaporkan; suspend gagal aman.
- Tambahkan Lock Screen pada Control Center dan Lock Now pada Settings. Migrasi satu kunci RequirePassword memiliki jurnal dan rollback sendiri; PAM tidak diubah.
- Tema SDDM MacShell memakai autentikasi native dan memilih Plasma Wayland. Installer sistem terpisah, backup dan rollback TTY; tidak restart display manager. Preview MacLock dipisahkan dari penguncian KDE.
- Perbarui kemampuan native blur melalui pemeriksaan kesehatan bridge sehingga pulih saat efek KWin berubah. Callback action tidak lagi dihapus ketika snapshot normal tiba.
- Implementasikan shader refraction backdrop GPU untuk satu Dock sintetis dalam KWin nested yang terisolasi; tidak dimasukkan installer atau sesi utama.
- Pertahankan click-to-minimize, Spotlight native, preferensi tema, driver, kernel, PRIME dan gaming. Bukti terbaru serta batas pengujian ada di VALIDATION.md.

## 0.1.4.1 — 2026-12-01

- Klik kiri Dock memakai keputusan atomik KWin: launch bila tidak ada window, focus/raise bila tidak aktif, minimize window aktif, restore window minimized, dan pindah desktop bila perlu.
- Urutan ikon unpinned tetap stabil saat stacking KWin berubah, sehingga klik ulang tidak berpindah aplikasi.
- Grup multiwindow memilih window aktif atau window terakhir yang relevan. Hanya satu window diminimize; startup guard mencegah launch ganda sebelum window pertama terdaftar.
- Tambahkan pilihan default aktif **Minimize active window on Dock click** di Desktop & Dock. Klik kanan, klik tengah, grouping dan renderer dipertahankan.
- Daftarkan Meta dan Meta+Space melalui KWin/KGlobalAccel native. Modifier-only Meta mengikuti pelepasan tombol; Meta+V/Meta+L tetap milik KDE dan konflik binding lain ditolak.
- Spotlight menerima fokus input ketika dibuka, Arrow Up/Down mengubah pilihan, Enter menjalankan pilihan, Escape menutup dan memulihkan fokus window sebelumnya.
- Model hasil beranda terpisah dari daftar Apps agar perpindahan mode tidak membuat label undefined atau ikon dianggap sebagai path file.
- Tambahkan Keyboard Shortcuts untuk melihat, mengubah, menonaktifkan dan mengembalikan default. Konfigurasi menyimpan preferensi; jurnal pemilikan memulihkan binding Plasma ketika stop/uninstall/rollback.
- Tambahkan regression test Dock, callback bridge, parsing/conflict/rollback shortcut, fail-closed lock guard, dan lifecycle supervisor. Validasi input native menggunakan aplikasi tes sementara; tidak memasang remapper atau pembaca /dev/input.
- Baseline 0.1.4 commit `333bbbb` dan snapshot penuh dipertahankan. Hasil serta batas pengujian terdapat di VALIDATION.md.

## 0.1.4 — 2026-12-01

- Hilangkan ikon preview duplikat ketika tidak tersedia live capture; window minimized tetap berada di grup aplikasi.
- Resolusi identitas memakai desktop ID, unique case-fold, StartupWMClass, resourceClass/resourceName dan desktopFileName. Ikon/nama tampilan tidak dipakai untuk menggabungkan aplikasi.
- Material native bersama untuk panel, Dock, popup dan widget; tint bertingkat, rim, inner edge dan bayangan statis. Control Center lebih terbaca; label utama utuh pada font/skala yang diuji.
- Perbaiki region blur yang sebelumnya tertinggal saat transform/animasi induk berubah. Probe Qt mencakup translasi, scale, Transform dan visibility.
- Settings berpindah ke Quickshell FloatingWindow agar sidebar memperoleh native blur. Perbaiki handler visibility yang sempat membatalkan maximize/fullscreen pada pengujian pengembangan.
- Gaming mematikan blur/magnification/bounce dan membatasi animasi; Ultra tetap renderer native yang sama dengan tambahan rim statis.
- Suspend menunggu konfirmasi lock KDE sebelum mengirim permintaan tidur; gagal aman bila lock tidak aktif.
- Tambahkan pengujian identitas/reorder, pengelompokan dua window, gallery dark/light, uji scaling, API/link probe KWin 6.8.3, feature parity dan bukti visual tanpa data pribadi.
- Snapshot sebelum perubahan dan rollback 0.1.3 tersedia; autostart idempotent tetap aktif.
- Uji lock/unlock dan satu siklus suspend/resume native lulus setelah izin pengguna, tanpa restart shell.
- Hilangkan binding loop constraint lebar About yang ditemukan setelah perubahan output; label versi About diperbarui. Warning placeholder output sementara tetap didokumentasikan.

# MacShell Plasma 0.1.3 — 2026-12-01

- Melanjutkan source 0.1.2, mempertahankan font Open Runde, logo Apple, layout, animasi, ikon, dan shader upstream.
- Mengganti backdrop wallpaper pada MacBar, MacDock, Control Center, kalender, Spotlight, dan popup dengan blur native KWin melalui `ext-background-effect-v1`.
- Menambahkan region blur per komponen, termasuk sudut membulat dan tooltip dock. Region input tidak digunakan sebagai region blur.
- Refraction jendela dan live window preview tetap tidak tersedia; tidak ada continuous capture, KWin effect kustom, atau plugin biner baru.
- Menambahkan profil Gaming/Balanced/Ultra. Gaming menonaktifkan blur dan magnification serta mengurangi transisi Spotlight; tidak mengganti power profile, GPU, driver, atau kernel.
- Migrasi panel atas menjadi tray KDE di kanan dengan auto-hide; melepas dock Plasma. Notifikasi, clipboard, dan layanan Plasma dipertahankan.
- Menambahkan pembukaan riwayat notifikasi KDE dari MacShell, melalui applet native pada tray pendukung dan Meta+N.
- Menambahkan avatar bawaan ketika ~/.face tidak tersedia dan fallback ikon printer dari entri Humanity yang rusak.
- Menghasilkan cache PNG lokal untuk tiga SVG WhiteSur yang menggunakan clipPath; berkas tema aslinya tidak diubah.
- Menambahkan verifikasi backup, rollback penuh, pemulihan panel secara langsung, benchmark /proc, dan tes integrasi pada jendela buatan.
- Autostart menggunakan launcher yang memeriksa kesiapan QML dan bridge; lihat VALIDATION.md untuk hasil uji dan batasannya.
