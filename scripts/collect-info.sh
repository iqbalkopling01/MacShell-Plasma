#!/usr/bin/env bash
# MacShell Plasma: collect diagnostic information without installing anything.
# Run from Konsole in the Plasma Wayland session that will run MacShell.
# The only persistent change is one new, private text report in your home folder.
# References: https://community.kde.org/KWin/Debugging

if ! command -v python3 >/dev/null 2>&1
then
    printf '%s\n' 'python3 belum tersedia. Kirim pesan ini ke chat.'
    exit 1
fi

exec python3 - <<'PY'
import datetime
import importlib
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import subprocess
import tempfile

if os.geteuid() == 0:
    raise SystemExit('Jalankan sebagai pengguna biasa dari Konsole, tanpa sudo.')

home = Path.home()
lines = ['MacShell Plasma: laptop diagnostics v1.1',
         'Generated: ' + datetime.datetime.now().astimezone().isoformat(),
         'Scope: local system queries. No installation or configuration changes.']
env = os.environ.copy()
env.update(LC_ALL='C.UTF-8', LANG='C.UTF-8', PAGER='cat', SYSTEMD_PAGER='cat', NO_COLOR='1')

def clean(text):
    text = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', str(text))
    text = text.replace(str(home), '~')
    return ''.join(ch for ch in text if ch in '\n\t' or ord(ch) >= 32).strip()

def section(title):
    lines.extend(['', '[' + title + ']'])
    print('Mengecek ' + title.lower() + '...', flush=True)

def record(text):
    value = clean(text)
    lines.append(value if value else '(tidak ada output)')

def call(argv, timeout=12):
    try:
        result = subprocess.run(argv, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, errors='replace', env=env,
                                timeout=timeout, check=False)
        return result.returncode, result.stdout
    except FileNotFoundError:
        return 127, 'BELUM TERSEDIA: ' + argv[0]
    except subprocess.TimeoutExpired:
        return 124, 'TIMEOUT: ' + shlex.join(argv)
    except OSError as error:
        return 126, str(error)

def run(argv, timeout=12, transform=None):
    record('$ ' + shlex.join(argv))
    code, output = call(argv, timeout)
    if code == 0 and transform:
        try:
            record(transform(output))
        except (ValueError, KeyError, IndexError, TypeError) as error:
            record('Format output tidak dikenali: ' + str(error))
            record(output)
    else:
        record(output)
    if code:
        record('exit_code=' + str(code))
    return code, output

def read_file(path):
    try:
        return Path(path).read_text(errors='replace').strip()
    except OSError as error:
        return '(tidak tersedia: ' + error.__class__.__name__ + ')'

def first_tool(candidates):
    for candidate in candidates:
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    return None

section('Sistem, CPU, RAM')
for line in read_file('/etc/os-release').splitlines():
    if line.split('=', 1)[0] in {'NAME', 'PRETTY_NAME', 'ID', 'VERSION_ID', 'BUILD_ID'}:
        record(line)
record('kernel=' + platform.release())
record('architecture=' + platform.machine())
record('logical_cpus=' + str(os.cpu_count()))
for line in read_file('/proc/cpuinfo').splitlines():
    if line.startswith('model name'):
        record(line)
        break
for line in read_file('/proc/meminfo').splitlines():
    if line.startswith('MemTotal:'):
        record(line)
for key in ('sys_vendor', 'product_name'):
    record(key + '=' + read_file('/sys/class/dmi/id/' + key))

section('Sesi dan opsi grafis')
for key in ('XDG_SESSION_TYPE', 'XDG_CURRENT_DESKTOP', 'KDE_SESSION_VERSION',
            'WAYLAND_DISPLAY', 'DISPLAY', 'QT_QPA_PLATFORM', 'QT_QPA_PLATFORMTHEME',
            'QT_STYLE_OVERRIDE', 'QT_SCALE_FACTOR', 'QT_SCREEN_SCALE_FACTORS',
            'QSG_RHI_BACKEND', 'QSG_RENDER_LOOP', 'QSG_RENDERER_BACKEND',
            'KWIN_DRM_DEVICES', 'GBM_BACKEND', '__NV_PRIME_RENDER_OFFLOAD',
            '__GLX_VENDOR_LIBRARY_NAME', '__VK_LAYER_NV_optimus'):
    record(key + '=' + os.environ.get(key, '(tidak disetel)'))
runtime = os.environ.get('XDG_RUNTIME_DIR')
display = os.environ.get('WAYLAND_DISPLAY')
if runtime:
    try:
        record('runtime_permissions=' + oct(Path(runtime).stat().st_mode & 0o777))
    except OSError as error:
        record('runtime_error=' + str(error))
if display:
    display_path = Path(display) if display.startswith('/') else Path(runtime or '/nonexistent') / display
    record('wayland_socket_exists=' + str(display_path.is_socket()))

section('Versi dan paket terkait')
run(['plasmashell', '--version'])
run(['kwin_wayland', '--version'])
qs = first_tool(('qs', 'quickshell'))
if qs:
    run([qs, '--version'])
else:
    record('Quickshell: BELUM TERSEDIA')
package_pattern = re.compile(
    r'^(plasma|kwin|libkscreen|kwayland|qt6-|quickshell|noctalia-qs|'
    r'python(?:$|-dbus$|-gobject$)|pyside6$|shiboken6$|mesa(?:$|-)|lib32-mesa|'
    r'libglvnd|nvidia|lib32-nvidia|vulkan|xdg-desktop-portal|spectacle$|'
    r'kde-cli-tools$|kdialog$|konsole$|dolphin$|kpipewire$|kscreenlocker$|'
    r'pipewire|wireplumber$|wl-clipboard$|networkmanager$|bluez|brightnessctl$|'
    r'polkit|jq$|inotify-tools$|ffmpeg$|imagemagick$|libnotify$|'
    r'xdg-utils$|xdg-user-dirs$|fontconfig$|ttf-.*(?:noto|nerd|awesome)|noto-fonts)')
def packages(output):
    return '\n'.join(line for line in output.splitlines()
                     if line.split() and package_pattern.search(line.split()[0]))
run(['pacman', '-Q'], transform=packages)

section('GPU dan driver')
def gpu_blocks(output):
    selected = []
    active = False
    for line in output.splitlines():
        if line and not line[0].isspace():
            active = bool(re.search(r'VGA compatible controller|3D controller|Display controller', line))
        if active:
            selected.append(line)
    return '\n'.join(selected)
run(['lspci', '-nnk'], transform=gpu_blocks)
if shutil.which('nvidia-smi'):
    run(['nvidia-smi', '--query-gpu=name,driver_version', '--format=csv,noheader'], timeout=10)
if Path('/sys/module/nvidia_drm/parameters/modeset').exists():
    record('nvidia_drm.modeset=' + read_file('/sys/module/nvidia_drm/parameters/modeset'))

section('Layar, resolusi, refresh rate, scaling')
def display_info(output):
    result = []
    for line in clean(output).splitlines():
        if line.lstrip().startswith('Output:'):
            line = ' '.join(line.split()[:3])
        result.append(line)
    return '\n'.join(result)
run(['kscreen-doctor', '-o'], transform=display_info)

section('Layanan desktop yang sedang aktif')
bus_code, bus_output = call(['busctl', '--user', '--no-pager', '--no-legend', 'list', '--acquired'])
active_services = set()
if bus_code == 0:
    active_services = {line.split()[0] for line in bus_output.splitlines() if line.split()}
    for service in ('org.kde.KWin', 'org.kde.plasmashell', 'org.kde.klipper',
                    'org.kde.kglobalaccel', 'org.freedesktop.Notifications',
                    'org.freedesktop.ScreenSaver', 'org.freedesktop.portal.Desktop',
                    'org.freedesktop.impl.portal.desktop.kde', 'io.github.macshell.Plasma'):
        record(service + ': ' + ('aktif' if service in active_services else 'tidak aktif'))
else:
    record(bus_output)
    record('exit_code=' + str(bus_code))

section('KWin renderer, efek, dan API')
qdbus = first_tool(('qdbus6', '/usr/lib/qt6/bin/qdbus', 'qdbus-qt6', 'qdbus'))
if 'org.kde.KWin' in active_services:
    if qdbus:
        run([qdbus, 'org.kde.KWin', '/KWin', 'org.kde.KWin.supportInformation'])
    else:
        def dbus_string(output):
            return json.loads(output)['data'][0]
        run(['busctl', '--user', '--json=short', 'call', 'org.kde.KWin',
             '/KWin', 'org.kde.KWin', 'supportInformation'], transform=dbus_string)
    run(['busctl', '--user', '--no-pager', 'introspect', 'org.kde.KWin', '/Scripting'])
else:
    record('Dilewati: layanan KWin aktif belum terdeteksi di sesi ini.')

section('Dependensi Python dan perintah pendukung')
record('python=' + platform.python_version())
for module in ('dbus', 'gi', 'gi.repository.GLib'):
    try:
        imported = importlib.import_module(module)
        record(module + ': OK ' + str(getattr(imported, '__version__', '')))
    except Exception as error:
        record(module + ': GAGAL ' + str(error))
for tool in ('spectacle', 'wl-copy', 'kwriteconfig6', 'kreadconfig6', 'kcmshell6',
             'wpctl', 'pw-play', 'jq', 'inotifywait', 'nmcli', 'bluetoothctl',
             'brightnessctl', 'curl', 'systemd-inhibit', 'kdialog', 'notify-send',
             'xdg-open', 'xdg-user-dir', 'ffmpeg', 'magick', 'convert', 'fc-match'):
    record(tool + ': ' + (shutil.which(tool) or 'BELUM TERSEDIA'))
record('qdbus: ' + (qdbus or 'BELUM TERSEDIA'))
record('qsb: ' + (first_tool(('qsb6', '/usr/lib/qt6/bin/qsb', 'qsb')) or 'BELUM TERSEDIA'))

section('Tema dan font aktif')
if shutil.which('kreadconfig6'):
    for config, group, key in (('kdeglobals', 'KDE', 'LookAndFeelPackage'),
                                ('kdeglobals', 'Icons', 'Theme'),
                                ('kdeglobals', 'General', 'ColorScheme'),
                                ('kdeglobals', 'General', 'font'),
                                ('kwinrc', 'org.kde.kdecoration2', 'library'),
                                ('kwinrc', 'org.kde.kdecoration2', 'theme')):
        run(['kreadconfig6', '--file', config, '--group', group, '--key', key])
else:
    record('kreadconfig6: BELUM TERSEDIA')
if shutil.which('fc-match'):
    for family in ('sans-serif', 'monospace', 'Noto Color Emoji'):
        run(['fc-match', '-f', '%{family}\n', family])

section('Pemeriksaan port jika sudah terpasang')
launcher = first_tool(('macshell-plasma', str(home / '.local/bin/macshell-plasma')))
if launcher:
    run([launcher, 'doctor', '--json'], timeout=30)
else:
    record('MacShell Plasma belum terdeteksi. Data sistem tetap bisa dipakai.')

output_dir = Path(os.environ.get('MACSHELL_DIAG_OUTPUT_DIR', str(home))).expanduser()
stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
try:
    fd, filename = tempfile.mkstemp(prefix='macshell-info-' + stamp + '-', suffix='.txt', dir=output_dir)
    with os.fdopen(fd, 'w', encoding='utf-8') as report:
        report.write('\n'.join(lines) + '\n')
except OSError as error:
    print('\nLaporan gagal disimpan: ' + str(error))
    print('\n'.join(lines))
    raise SystemExit(1)
print('\nSelesai. Kirim file ini ke chat:\n' + filename)
PY
