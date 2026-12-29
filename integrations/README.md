# Integrasi layanan Plasma

`scripts/plasma-service` menjalankan `integrations/plasma_services.py`. Helper memakai Python standar, program KDE, dan D-Bus sesi pengguna. Helper tidak menjalankan `sudo`, mengganti display manager, memasang paket, atau mengubah sesi login.

Lokasi instalasi mengikuti `MACSHELL_PLASMA_DATA_DIR`. Tanpa variabel tersebut, wrapper mencari helper relatif terhadap direktori source. QML memanggil `PlasmaBackend.service([...])` untuk aksi terpisah. Gunakan `Process` dan `StdioCollector` bila hasil JSON perlu dibaca.

## Kontrak CLI

Semua aksi mengeluarkan satu objek JSON pada stdout. Exit `0` menandakan permintaan berhasil. Exit `1` mengeluarkan `{ "ok": false, "action": "...", "error": "..." }`. Argumen tidak valid mengikuti exit `2` dari `argparse`. `--help` menampilkan bantuan biasa.

| Perintah | Perilaku |
| --- | --- |
| `screenshot region` | Buka pemilih area Spectacle. |
| `screenshot screen` | Ambil seluruh desktop. |
| `screenshot current` | Ambil monitor saat ini. |
| `screenshot window` | Ambil jendela aktif. Pemanggil perlu menutup popup terlebih dahulu. |
| `recording screen` | Buka perekaman Spectacle untuk layar. Mode `region` dan `window` juga tersedia. |
| `wallpaper /path/image.png` | Terapkan gambar melalui konfigurasi Plasma pada activity aktif. |
| `wallpaper --query --monitor DP-1` | Baca wallpaper per konektor layar. `--monitor` dapat diulang. |
| `nightlight state` | Baca status KWin yang sebenarnya. |
| `nightlight on`, `off`, `toggle` | Atur `NightColor/Active`, lalu minta KWin memuat ulang konfigurasi. |
| `nightlight preview --temperature 4500` | Tampilkan pratinjau suhu selama 15 detik melalui API KWin. |
| `keyboard state` | Baca daftar layout dan layout aktif. |
| `keyboard next`, `previous`, `set 0` | Ganti layout melalui KWin. Indeks mulai dari nol. |
| `colorpick` | Jalankan pemilih warna KWin. Salin hasil `#RRGGBB` ke clipboard. |
| `clipboard` | Buka riwayat clipboard Klipper. |
| `notifications` | Buka pengaturan notifikasi KDE. |
| `lock` | Minta pengunci layar native KDE. |
| `session logout`, `reboot`, `shutdown` | Buka dialog konfirmasi sesi KDE. |
| `session suspend` | Minta penguncian native, lalu suspend melalui systemd. |
| `settings SECTION` | Buka modul pengaturan KDE. |

Pilihan `SECTION`: `system`, `display`, `nightlight`, `keyboard`, `bluetooth`, `network`, `notifications`, `wallpaper`, `lock`, `shortcuts`, `sound`, `mouse`, `touchpad`, `users`.

Screenshot menerima `--directory PATH`, `--desktop`, `--clipboard`, `--no-save`, dan `--no-notify`. Default menyimpan ke direktori Pictures pengguna, subdirektori Screenshots. Nama berkas unik dan pembuatan berkas eksklusif mencegah penimpaan. Kombinasi `--no-save --clipboard` hanya menyalin gambar. Jika penyalinan gagal setelah gambar berhasil diambil, helper menyimpan gambar agar hasil tidak hilang. Hasil pembatalan memiliki `cancelled: true`.

Spectacle dijalankan dengan `--new-instance --background --nonotify --delay 250`. Opsi `--delay` memakai milidetik menurut definisi CLI resmi Spectacle. Jeda 250 ms memberi waktu popup MacShell menyelesaikan animasi penutupannya sebelum capture. Jeda juga berlaku sebelum gambar latar pemilih region dibekukan. Instance terpisah membuat helper menunggu penyelesaian capture. Tanpa `--new-instance`, Spectacle dapat meneruskan permintaan ke instance yang sudah terbuka, lalu proses launcher keluar sebelum PNG selesai. Hasil clipboard dibaca dari PNG yang sama dengan hasil penyimpanan.

Perekaman dikelola oleh UI Spectacle, termasuk penghentian dan penyimpanan. Helper mengembalikan `opened: "spectacle"`, bukan status `recording: true`. Helper tidak mencari atau menghentikan proses recorder lain.

## Bentuk hasil untuk QML

Wallpaper:

```json
{
  "ok": true,
  "action": "wallpaper",
  "wallpapers": [
    {
      "monitor": "DP-1",
      "screen": 0,
      "plugin": "org.kde.image",
      "url": "file:///home/user/Pictures/Wallpaper.png",
      "path": "/home/user/Pictures/Wallpaper.png",
      "geometry": { "x": 0, "y": 0, "width": 1920, "height": 1080 }
    }
  ],
  "map": { "DP-1": "/home/user/Pictures/Wallpaper.png" },
  "path": "/home/user/Pictures/Wallpaper.png"
}
```

Tanpa `--monitor`, helper mengembalikan indeks layar dan geometri. Untuk pemetaan nama yang tepat, kirim nama dari `Quickshell.screens`. `desktopForScreen()` membatasi pembacaan dan penerapan ke activity saat ini. URI diubah ke path lokal tanpa pemisahan spasi atau interpolasi shell. Wallpaper berupa paket KDE memakai gambar statis dari direktori `contents/images` sebagai backdrop. Gambar ini tidak mewakili setiap frame plugin animasi atau seluruh variasi dark/light paket.

Night Light:

```json
{
  "ok": true,
  "action": "nightlight",
  "available": true,
  "enabled": true,
  "running": false,
  "inhibited": false,
  "daylight": true,
  "currentTemperature": 6500,
  "targetTemperature": 4500,
  "mode": 0
}
```

`enabled` berarti fitur diaktifkan dalam konfigurasi. `running` berarti KWin sedang menjalankannya. Jadwal dapat membuat keduanya berbeda. Helper tidak mengubah `Mode`, jadwal, atau lokasi. `on`, `off`, dan `toggle` juga mengembalikan `requestedEnabled` dan `pending`. Metode `reconfigure` memakai D-Bus NoReply. Setelah memanggilnya, helper membaca ulang `enabled` dengan maksimal 10 jeda 100 ms sampai nilainya sesuai permintaan. Waktu panggilan D-Bus menambah durasi tersebut. Jika nilainya belum sesuai, helper mengembalikan state yang benar-benar terbaca dengan `pending: true`. Poll ulang sesudahnya. Helper tidak menganggap transisi warna selesai hanya karena `enabled` berubah. Nilai `mode` diteruskan apa adanya. Maknanya berubah antar versi Plasma, jadi QML tidak boleh mengasumsikan daftar enum yang tetap. Suhu menerima 1000 sampai 6500 K. Pada Plasma 6.0, pemilih pengaturan mendeteksi nama modul lama `kcm_nightcolor`.

Keyboard:

```json
{
  "ok": true,
  "action": "keyboard",
  "current": 0,
  "label": "US",
  "layouts": [
    { "index": 0, "shortName": "us", "displayName": "US", "longName": "English (US)", "active": true }
  ]
}
```

KWin mengirim daftar layout sebagai `a(sss)`. Setiap struct berisi `shortName`, `displayName`, dan `longName` dalam urutan tersebut. `getLayout()` mengirim indeks bertipe `u`. Helper mempertahankan array dan struct saat melepas wrapper tipe JSON dari busctl. Pemilih warna memakai signature `(u)`, yaitu satu struct dengan nilai QRgb 32 bit. Helper mengambil tiga byte RGB dari format `0xAARRGGBB` dan menyalinnya sebagai teks heksadesimal.

## Batas integrasi yang sengaja terlihat pada UI

KDE tetap mengelola notifikasi dan riwayat clipboard. MacShell tidak mengambil nama D-Bus daemon notifikasi, tidak mengganti Klipper, dan tidak menyuntikkan tombol paste ke aplikasi lain. Pengguna menempelkan clipboard dengan shortcut aplikasi. Do Not Disturb dibuka melalui pengaturan KDE.

Dock memakai objek jendela dari bridge KWin. Entri jendela memakai ikon aplikasi. Menarik ikon keluar dari Dock mengaktifkan aplikasinya. Memindahkan dan mengubah ukuran jendela lain melalui pointer injection tidak diterapkan. Jendela pengaturan milik MacShell memakai operasi Qt `startSystemMove()` dan `startSystemResize()`.

Liquid Glass memakai gambar wallpaper sebagai backdrop. Capture isi jendela native Wayland tidak diterapkan. Quickshell 0.3 menyediakan `BackgroundEffect` berbasis `ext-background-effect-v1`, dan source KWin terbaru memiliki protokol tersebut. Itu tidak membuktikan dukungan pada setiap rilis Plasma 6. Port ini tidak mensyaratkan ekstensi tersebut dan tidak menganggap protokol blur legacy KDE sama dengan protokol ext. Port tidak mengaktifkan protokol blur tersebut. Mode Translucent memakai tint, sedangkan Liquid Glass memakai shader pada wallpaper.

Plugin wallpaper animasi, lock screen, login screen, dan konfigurasi input tetap memakai pengaturan native KDE. Tema login MacGreeter dan MacLock dari upstream tidak diaktifkan oleh helper ini.

## Dependensi

Python 3, `busctl`, `qdbus6` atau `/usr/lib/qt6/bin/qdbus`, `kwriteconfig6`, Spectacle, `wl-copy`, dan `kcmshell6`/`systemsettings`. `notify-send` dan `xdg-user-dir` opsional. `systemctl` digunakan saat suspend. Resolusi warna, layout keyboard, dan wallpaper memerlukan sesi Plasma Wayland aktif pada bus pengguna yang sama.

## Verifikasi

Jalankan dari root proyek:

```sh
python3 -m unittest discover -s integrations -p 'test_*.py' -v
python3 -m py_compile integrations/plasma_services.py
sh -n scripts/plasma-service
```

Tes transport mencakup argumen filename/monitor yang berisi quote dan newline, hasil D-Bus bertipe, validasi indeks layout, konfigurasi Night Light yang mempertahankan jadwal, pembatalan color picker, kegagalan lock sebelum suspend, pembatalan screenshot, dan penyimpanan screenshot saat clipboard gagal. Tes memakai transport tiruan. Lingkungan pengerjaan tidak menyediakan KWin/Spectacle. Pembuatan private D-Bus session juga ditolak oleh lingkungan. Hasil pengujian ini tidak menggantikan smoke test pada sesi Plasma pengguna.

Smoke test target: ambil screenshot tiap mode dan batalkan region, salin lalu paste PNG, pilih warna lalu batalkan, ganti layout lalu kembali, ubah wallpaper pada dua monitor, baca status Night Light saat siang dan malam, buka KCM native, serta cek lock/suspend setelah pekerjaan pengguna disimpan. Verifikasi perekaman, fractional scaling, multi-monitor, panel eksklusif, dan tema shader pada sesi nyata.

## Sumber API resmi

- [Spectacle CLI](https://github.com/KDE/spectacle/blob/master/src/CommandLineOptions.h) dan [alur new-instance](https://github.com/KDE/spectacle/blob/master/src/Main.cpp).
- [API Night Light Plasma 6.0](https://github.com/KDE/kwin/blob/v6.0.0/src/plugins/nightcolor/nightcolordbusinterface.h), [API Plasma 6.3](https://github.com/KDE/kwin/blob/v6.3.0/src/plugins/nightlight/nightlightdbusinterface.h), dan [implementasi D-Bus](https://github.com/KDE/kwin/blob/master/src/plugins/nightlight/nightlightdbusinterface.cpp).
- [Keyboard layout KWin](https://github.com/KDE/kwin/blob/master/src/keyboard_layout.cpp) dan [tipe nama layout](https://github.com/KDE/kwin/blob/master/src/keyboard_layout.h).
- [Color picker KWin](https://github.com/KDE/kwin/blob/master/src/plugins/colorpicker/colorpicker.cpp).
- [Plasma scripting](https://develop.kde.org/docs/plasma/scripting/), [screenForConnector dan desktopForScreen](https://github.com/KDE/plasma-workspace/blob/master/shell/scripting/scriptengine_v1.cpp), serta [CLI wallpaper resmi](https://github.com/KDE/plasma-workspace/blob/master/wallpapers/image/plasma-apply-wallpaperimage.cpp).
- [Klipper](https://github.com/KDE/plasma-workspace/blob/master/klipper/klipper.cpp), [ScreenSaver D-Bus](https://github.com/KDE/kscreenlocker/blob/master/dbus/org.freedesktop.ScreenSaver.xml), [LogoutPrompt](https://github.com/KDE/plasma-workspace/blob/master/logout-greeter/org.kde.LogoutPrompt.xml).
- [busctl JSON](https://www.freedesktop.org/software/systemd/man/latest/busctl.html).
- [Quickshell BackgroundEffect](https://quickshell.org/docs/v0.3.0/types/Quickshell.Wayland/BackgroundEffect/) dan [protokol KWin](https://github.com/KDE/kwin/blob/master/src/wayland/backgroundeffect_v1.cpp).

## Portal & Context-Menu Consistency Helper (`portal_menu_consistency.py`, Opt-In)

Both features are strictly **opt-in**, **KDE-guarded** (no-op on Niri/Hyprland), and backed by a compare-and-swap (CAS) lease at `$XDG_STATE_HOME/macshell-plasma/portal-menu-lease.json`:

1. **Native KDE file pickers (`GTK_USE_PORTAL=1`)**: writes a KDE-guarded Plasma session drop-in at `$XDG_CONFIG_HOME/plasma-workspace/env/macshell-portal.sh` so Chrome/Helium/Electron/GTK apps use `xdg-desktop-portal-kde` on next KDE login.
2. **Breeze / Darkly popup menu chrome alignment**: aligns `breezerc` (`MenuOpacity`, `MenuItemDrawStrongFocus`) and `darklyrc` (`CornerRadius`, `MenuMargin`, `MenuOpacity`, `MenuItemDrawStrongFocus`) with MacShell's menu chrome; also accessible via `integrations/appearance.py` (`menu-chrome-enable` / `menu-chrome-restore` / `portal-enable` / `portal-restore` / `consistency-status`).

```sh
python3 integrations/portal_menu_consistency.py status
python3 integrations/portal_menu_consistency.py enable-portal
python3 integrations/portal_menu_consistency.py enable-menu-chrome
python3 integrations/portal_menu_consistency.py restore
```

Uninstall (`packaging/install.py --uninstall`) automatically restores lease-owned entries while preserving any external user edits.
