import base64
import ctypes
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

from PySide6.QtCore import (
    QEasingCurve,
    QPropertyAnimation,
    QPointF,
    QRectF,
    Qt,
    QThread,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
    QConicalGradient,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

APP_NAME = "Оникс"
INSTALL_FOLDER_NAME = "OnyxAI"
TARGET_EXE_NAME = "Onyx.exe"
VERSION_TEXT = "v4.0"

# ==== GitHub-источник ====
# Замени на свой реальный репозиторий: "ник/имя_репо"
GITHUB_REPO = "errorxclient-bit/OnyxAI"
GITHUB_LATEST_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"

BLACK = "#000000"
WHITE = "#FFFFFF"
GRAY_1 = "#F5F5F5"
GRAY_2 = "#C9C9C9"
GRAY_3 = "#8A8A8A"
GRAY_4 = "#4D4D4D"
GRAY_5 = "#2A2A2A"
LINE = "#303030"


def resource_path(relative_path: str) -> str:
    try:
        base_path = sys._MEIPASS  # type: ignore[attr-defined]
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


def is_admin() -> bool:
    if sys.platform != "win32":
        return True
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin() -> bool:
    if sys.platform != "win32":
        return False
    try:
        if getattr(sys, "frozen", False):
            exe = sys.executable
            params = " ".join(f'"{a}"' for a in sys.argv[1:])
        else:
            exe = sys.executable
            script = os.path.abspath(sys.argv[0])
            params = " ".join(f'"{a}"' for a in [script, *sys.argv[1:]])
        ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1)
        return ret > 32
    except Exception:
        return False


def get_windows_special_folder(csidl: int, fallback: str) -> str:
    if sys.platform != "win32":
        return fallback
    try:
        buf = ctypes.create_unicode_buffer(260)
        res = ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf)
        if res == 0 and buf.value:
            return buf.value
    except Exception:
        pass
    return fallback


def get_default_install_dir() -> str:
    if sys.platform == "win32":
        prog = os.environ.get("ProgramFiles") or r"C:\Program Files"
        return os.path.join(prog, INSTALL_FOLDER_NAME)
    return os.path.join(os.path.expanduser("~"), INSTALL_FOLDER_NAME)


def get_desktop_dir() -> str:
    return get_windows_special_folder(0x0010, os.path.join(os.path.expanduser("~"), "Desktop"))


def get_start_menu_programs_dir() -> str:
    if is_admin():
        p = get_windows_special_folder(0x0017, "")
        if p:
            return p
    return get_windows_special_folder(
        0x0002,
        os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")),
                     "Microsoft", "Windows", "Start Menu", "Programs"),
    )


def find_source_exe() -> str | None:
    own_dir = ""
    try:
        own_dir = os.path.dirname(os.path.abspath(sys.executable))
    except Exception:
        pass

    candidates = [
        resource_path(TARGET_EXE_NAME),
        resource_path(os.path.join("dist", TARGET_EXE_NAME)),
        os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), TARGET_EXE_NAME),
        os.path.join(os.getcwd(), TARGET_EXE_NAME),
        os.path.join(os.getcwd(), "dist", TARGET_EXE_NAME),
        os.path.join(own_dir, TARGET_EXE_NAME) if own_dir else "",
        os.path.join(own_dir, "dist", TARGET_EXE_NAME) if own_dir else "",
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def find_source_icon() -> str | None:
    candidates = [
        resource_path(os.path.join("assets", "icon.ico")),
        resource_path("icon.ico"),
        os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "assets", "icon.ico"),
        os.path.join(os.getcwd(), "assets", "icon.ico"),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def get_latest_release_asset(asset_name: str) -> str | None:
    """Возвращает ссылку на скачивание файла из последнего релиза GitHub."""
    try:
        req = urllib.request.Request(
            GITHUB_LATEST_API,
            headers={
                "User-Agent": "OnyxInstaller/4.0",
                "Accept": "application/vnd.github+json",
            },
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.loads(r.read().decode("utf-8"))
        assets = data.get("assets", [])
        for a in assets:
            if a.get("name", "").lower() == asset_name.lower():
                return a["browser_download_url"]
        for a in assets:  # запасной вариант: первый попавшийся .exe
            if a.get("name", "").lower().endswith(".exe"):
                return a["browser_download_url"]
    except Exception:
        return None
    return None


def download_file(url: str, dest_path: str, progress_cb=None, should_cancel=None) -> str:
    """Скачивает файл по URL с колбэком прогресса и поддержкой отмены."""
    req = urllib.request.Request(url, headers={"User-Agent": "OnyxInstaller/4.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        total = int(r.headers.get("Content-Length") or 0)
        with open(dest_path, "wb") as f:
            downloaded = 0
            while True:
                if should_cancel and should_cancel():
                    raise RuntimeError("Загрузка отменена")
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                downloaded += len(chunk)
                if progress_cb:
                    progress_cb(downloaded, total)
    return dest_path


def is_process_running(exe_name: str) -> bool:
    if sys.platform != "win32":
        return False
    try:
        out = subprocess.check_output(
            ["tasklist", "/FI", f"IMAGENAME eq {exe_name}"],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            text=True,
            encoding="cp866",
            errors="ignore",
        )
        return exe_name.lower() in out.lower()
    except Exception:
        return False


def kill_process(exe_name: str) -> bool:
    if sys.platform != "win32":
        return False
    try:
        subprocess.run(
            ["taskkill", "/F", "/IM", exe_name],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(0.6)
    except Exception:
        pass
    return not is_process_running(exe_name)


def create_windows_shortcut(
    lnk_path: str,
    target_path: str,
    working_dir: str,
    icon_location: str,
    description: str = "Оникс — персональный ИИ-помощник",
) -> None:
    if sys.platform != "win32":
        return

    os.makedirs(os.path.dirname(lnk_path), exist_ok=True)

    def _ps_esc(s: str) -> str:
        return s.replace("'", "''")

    ps_script = (
        "$WshShell = New-Object -ComObject WScript.Shell\n"
        f"$Shortcut = $WshShell.CreateShortcut('{_ps_esc(lnk_path)}')\n"
        f"$Shortcut.TargetPath = '{_ps_esc(target_path)}'\n"
        f"$Shortcut.WorkingDirectory = '{_ps_esc(working_dir)}'\n"
        f"$Shortcut.IconLocation = '{_ps_esc(icon_location)}'\n"
        f"$Shortcut.Description = '{_ps_esc(description)}'\n"
        "$Shortcut.Save()\n"
    )
    encoded = base64.b64encode(ps_script.encode("utf-16-le")).decode("ascii")
    res = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        capture_output=True,
        text=True,
    )
    if res.returncode == 0 and os.path.exists(lnk_path):
        return

    def _vbs_esc(s: str) -> str:
        return s.replace('"', '""')

    vbs = (
        'Set oWS = CreateObject("WScript.Shell")\n'
        f'Set oLink = oWS.CreateShortcut("{_vbs_esc(lnk_path)}")\n'
        f'oLink.TargetPath = "{_vbs_esc(target_path)}"\n'
        f'oLink.WorkingDirectory = "{_vbs_esc(working_dir)}"\n'
        f'oLink.IconLocation = "{_vbs_esc(icon_location)}"\n'
        f'oLink.Description = "{_vbs_esc(description)}"\n'
        "oLink.Save\n"
    )
    with tempfile.TemporaryDirectory() as tmp:
        vbs_file = os.path.join(tmp, "make_shortcut.vbs")
        with open(vbs_file, "w", encoding="utf-16") as f:
            f.write(vbs)
        res2 = subprocess.run(
            ["cscript", "//Nologo", vbs_file],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            capture_output=True,
        )
        if res2.returncode != 0 or not os.path.exists(lnk_path):
            raise RuntimeError(res.stderr.strip() or "Не удалось создать ярлык.")


# ==============================================================================
# LIQUID GLASS: АВРОРА-ФОН И СТЕКЛЯННЫЕ ПАНЕЛИ
# ==============================================================================
class AuroraCanvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._t = random.uniform(0, 100)
        self.blobs = [
            {"fx": 0.22, "fy": 0.18, "r": 0.55, "amp": 0.10, "speed": 0.055, "phase": 0.0, "alpha": 16},
            {"fx": 0.75, "fy": 0.35, "r": 0.65, "amp": 0.08, "speed": 0.040, "phase": 2.1, "alpha": 11},
            {"fx": 0.50, "fy": 0.90, "r": 0.70, "amp": 0.09, "speed": 0.032, "phase": 4.4, "alpha": 9},
            {"fx": 0.85, "fy": 0.85, "r": 0.45, "amp": 0.12, "speed": 0.065, "phase": 1.2, "alpha": 10},
        ]
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def _tick(self):
        self._t += 1.0
        self.update()

    def showEvent(self, event):
        self._timer.start(40)
        super().showEvent(event)

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(BLACK))

        w, h = self.width(), self.height()
        for b in self.blobs:
            px = w * (b["fx"] + b["amp"] * math.sin(self._t * b["speed"] + b["phase"]))
            py = h * (b["fy"] + b["amp"] * math.cos(self._t * b["speed"] * 0.8 + b["phase"]))
            r = w * b["r"]
            grad = QRadialGradient(QPointF(px, py), r)
            grad.setColorAt(0.0, QColor(255, 255, 255, b["alpha"]))
            grad.setColorAt(0.55, QColor(255, 255, 255, b["alpha"] // 3))
            grad.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(grad))
            p.drawEllipse(QPointF(px, py), r, r)

        p.setPen(QPen(QColor(255, 255, 255, 5), 1))
        step = 56
        for x in range(0, w, step):
            p.drawLine(x, 0, x, h)
        for y in range(0, h, step):
            p.drawLine(0, y, w, y)
        p.end()


class GlassPanel(QWidget):
    def __init__(self, radius: int = 24, fill_alpha: int = 16, parent=None):
        super().__init__(parent)
        self._radius = radius
        self._fill_alpha = fill_alpha
        self.setAttribute(Qt.WA_StyledBackground, False)

    def glass_path(self) -> QPainterPath:
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        path = QPainterPath()
        path.addRoundedRect(r, self._radius, self._radius)
        return path

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = self.glass_path()

        p.fillPath(path, QColor(255, 255, 255, self._fill_alpha))

        wedge = QLinearGradient(0, 0, 0, self.height() * 0.5)
        wedge.setColorAt(0.0, QColor(255, 255, 255, 20))
        wedge.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillPath(path, wedge)

        rim = QLinearGradient(0, 0, self.width(), self.height())
        rim.setColorAt(0.0, QColor(255, 255, 255, 95))
        rim.setColorAt(0.45, QColor(255, 255, 255, 30))
        rim.setColorAt(0.75, QColor(255, 255, 255, 70))
        rim.setColorAt(1.0, QColor(255, 255, 255, 40))
        p.setPen(QPen(QBrush(rim), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.end()


class GlassCard(QFrame):
    def __init__(self, radius: int = 18, fill_alpha: int = 12, parent=None):
        super().__init__(parent)
        self._radius = radius
        self._fill_alpha = fill_alpha

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        path = QPainterPath()
        path.addRoundedRect(r, self._radius, self._radius)
        p.fillPath(path, QColor(255, 255, 255, self._fill_alpha))

        wedge = QLinearGradient(0, 0, 0, self.height() * 0.6)
        wedge.setColorAt(0.0, QColor(255, 255, 255, 16))
        wedge.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillPath(path, wedge)

        rim = QLinearGradient(0, 0, self.width(), self.height())
        rim.setColorAt(0.0, QColor(255, 255, 255, 80))
        rim.setColorAt(0.5, QColor(255, 255, 255, 24))
        rim.setColorAt(1.0, QColor(255, 255, 255, 55))
        p.setPen(QPen(QBrush(rim), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.end()


class FeatureIcon(QWidget):
    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setFixedSize(46, 46)
        self.setAttribute(Qt.WA_TranslucentBackground)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        path = QPainterPath()
        path.addRoundedRect(r, 14, 14)
        p.fillPath(path, QColor(255, 255, 255, 14))

        wedge = QLinearGradient(0, 0, 0, self.height() * 0.7)
        wedge.setColorAt(0.0, QColor(255, 255, 255, 26))
        wedge.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillPath(path, wedge)

        rim = QLinearGradient(0, 0, self.width(), self.height())
        rim.setColorAt(0.0, QColor(255, 255, 255, 100))
        rim.setColorAt(1.0, QColor(255, 255, 255, 45))
        p.setPen(QPen(QBrush(rim), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

        cx, cy = self.width() / 2, self.height() / 2
        p.setPen(QPen(QColor(WHITE), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)

        if self.kind == "voice":
            for dx, h in [(-9, 7), (-4.5, 14), (0, 20), (4.5, 13), (9, 8)]:
                p.drawLine(QPointF(cx + dx, cy - h / 2), QPointF(cx + dx, cy + h / 2))
        elif self.kind == "pc":
            p.drawRoundedRect(QRectF(cx - 11, cy - 8, 22, 14), 3, 3)
            p.drawLine(QPointF(cx - 5, cy + 10), QPointF(cx + 5, cy + 10))
            p.drawLine(QPointF(cx, cy + 6), QPointF(cx, cy + 10))
        elif self.kind == "web":
            p.drawEllipse(QPointF(cx, cy), 10, 10)
            p.drawEllipse(QPointF(cx, cy), 4.5, 10)
            p.drawLine(QPointF(cx - 10, cy), QPointF(cx + 10, cy))
        elif self.kind == "glass":
            path2 = QPainterPath()
            path2.moveTo(cx, cy - 11)
            path2.lineTo(cx + 9, cy)
            path2.lineTo(cx, cy + 11)
            path2.lineTo(cx - 9, cy)
            path2.closeSubpath()
            p.drawPath(path2)
        p.end()


# ==============================================================================
# СФЕРА ОНИКСА
# ==============================================================================
class SphereWidget(QWidget):
    def __init__(self, parent=None, size: int = 300, theme: dict | None = None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.angle_x = 0.0
        self.angle_y = 0.0
        self.state = "idle"
        self.audio_level = 0.0
        self._target_level = 0.0
        self.points = []
        self.particles = []

        self.colors = {
            "idle": QColor(190, 190, 190),
            "listen": QColor(235, 235, 235),
            "think": QColor(255, 255, 255),
            "speak": QColor(255, 255, 255),
        }
        if theme:
            self.set_theme(theme)
        self._cur_color = QColor(self.colors["idle"])
        self._cur_glow = 45.0

        self._generate_sphere(size)
        self._init_particles()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_anim)

    def set_theme(self, theme):
        if not theme:
            return
        self.colors["idle"] = QColor(theme.get("sphere_idle", "#BEBEBE"))
        self.colors["listen"] = QColor(theme.get("sphere_listen", "#EBEBEB"))
        self.colors["think"] = QColor(theme.get("sphere_think", "#FFFFFF"))
        self.colors["speak"] = QColor(theme.get("sphere_speak", "#FFFFFF"))

    def set_audio_level(self, level):
        self._target_level = max(0.0, min(1.0, float(level)))

    def set_state(self, state):
        if state in self.colors:
            self.state = state

    def _generate_sphere(self, size):
        steps = 18
        radius = size * 0.30
        for i in range(steps + 1):
            lat = math.pi * i / steps
            for j in range(steps * 2):
                lon = math.pi * j / steps
                x = radius * math.sin(lat) * math.cos(lon)
                y = radius * math.sin(lat) * math.sin(lon)
                z = radius * math.cos(lat)
                self.points.append((x, y, z))

    def _init_particles(self):
        for _ in range(60):
            self.particles.append({
                "angle": random.uniform(0, 2 * math.pi),
                "radius": random.uniform(1.05, 1.65),
                "speed": random.uniform(0.006, 0.024),
                "size": random.uniform(1.0, 2.8),
                "phase": random.uniform(0, 2 * math.pi),
                "tilt": random.uniform(0.35, 1.0),
            })

    def showEvent(self, event):
        self.timer.start(30)
        super().showEvent(event)

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def update_anim(self):
        speeds = {"idle": (0.15, 0.25), "listen": (0.4, 0.6), "think": (3.0, 2.0), "speak": (0.9, 1.3)}
        sx, sy = speeds.get(self.state, (0.2, 0.3))
        boost = 1 + self.audio_level * 1.5
        self.angle_x = (self.angle_x + sx * boost) % 360
        self.angle_y = (self.angle_y + sy * boost) % 360
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cx, cy = self.width() / 2, self.height() / 2
        now = time.time()

        self.audio_level += (self._target_level - self.audio_level) * 0.15
        target = self.colors.get(self.state, QColor(WHITE))
        self._cur_color = QColor(
            max(0, min(255, int(self._cur_color.red() + (target.red() - self._cur_color.red()) * 0.1))),
            max(0, min(255, int(self._cur_color.green() + (target.green() - self._cur_color.green()) * 0.1))),
            max(0, min(255, int(self._cur_color.blue() + (target.blue() - self._cur_color.blue()) * 0.1))),
        )
        target_glow = {"idle": 40.0, "listen": 70.0, "think": 90.0, "speak": 80.0}.get(self.state, 45.0)
        self._cur_glow += (target_glow - self._cur_glow) * 0.08

        breathe = 1.0
        if self.state == "idle":
            breathe = 1.0 + 0.025 * math.sin(now * 1.3)
        scale_amp = breathe * (1 + self.audio_level * 0.20)

        base_r = self.width() * 0.42
        halo_r = base_r * (1.02 + self.audio_level * 0.10)
        halo = QRadialGradient(QPointF(cx, cy), halo_r)
        halo.setColorAt(0.0, QColor(255, 255, 255, 0))
        halo.setColorAt(0.82, QColor(255, 255, 255, 26))
        halo.setColorAt(0.97, QColor(255, 255, 255, 70))
        halo.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(halo))
        p.drawEllipse(QPointF(cx, cy), halo_r, halo_r)

        if self.state in ("speak", "listen"):
            strength = self.audio_level if self.state == "speak" else 0.35
            for i in range(3):
                phase = ((now * 0.55) + i / 3.0) % 1.0
                rr = base_r * (0.55 + phase * 0.75)
                a = int((1.0 - phase) * (30 + 150 * strength))
                if a > 2:
                    p.setPen(QPen(QColor(255, 255, 255, a), 1.2))
                    p.setBrush(Qt.NoBrush)
                    p.drawEllipse(QPointF(cx, cy), rr, rr)

        glow_r = (self.width() / 2) * (0.62 + self.audio_level * 0.40)
        grad = QRadialGradient(QPointF(cx, cy), glow_r)
        gc1 = QColor(self._cur_color)
        gc1.setAlpha(max(0, min(255, int(self._cur_glow + self.audio_level * 110))))
        gc2 = QColor(self._cur_color)
        gc2.setAlpha(0)
        grad.setColorAt(0, gc1)
        grad.setColorAt(1, gc2)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(grad))
        p.drawEllipse(QPointF(cx, cy), glow_r, glow_r)

        rx = math.radians(self.angle_x)
        ry = math.radians(self.angle_y)
        crx, srx = math.cos(rx), math.sin(rx)
        cry, sry = math.cos(ry), math.sin(ry)
        projected = []
        for x, y, z in self.points:
            x *= scale_amp
            y *= scale_amp
            z *= scale_amp
            y1 = y * crx - z * srx
            z1 = y * srx + z * crx
            x2 = x * cry + z1 * sry
            z2 = -x * sry + z1 * cry
            z_dist = 500.0
            denom = max(50.0, z_dist + z2)
            s = z_dist / denom
            projected.append((cx + x2 * s, cy + y1 * s, z2))
        projected.sort(key=lambda q: q[2], reverse=True)

        for px, py, z in projected:
            alpha = max(0.08, min(1.0, (500 - z) / 500))
            size = max(1.0, (2.4 + self.audio_level * 4.0) * alpha)
            c = QColor(self._cur_color)
            c.setAlpha(max(0, min(255, int(255 * alpha))))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(c))
            p.drawEllipse(QPointF(px, py), size, size)

        for q in self.particles:
            q["angle"] += q["speed"] * (1 + self.audio_level * 4)
            r = self.width() * 0.30 * q["radius"] * (1 + self.audio_level * 0.2)
            px = cx + r * math.cos(q["angle"])
            py = cy + r * math.sin(q["angle"]) * q["tilt"]
            s = q["size"] * (1 + self.audio_level * 2)
            pulse = 0.5 + 0.5 * math.sin(now * 2.5 + q["phase"])
            c = QColor(self._cur_color)
            c.setAlpha(max(0, min(255, int(40 + 110 * pulse + 90 * self.audio_level))))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(c))
            p.drawEllipse(QPointF(px, py), s / 2, s / 2)
        p.end()


class StepItem(QWidget):
    def __init__(self, number: str, title: str, is_last: bool = False, parent=None):
        super().__init__(parent)
        self.number = number
        self.title = title
        self.is_last = is_last
        self.state = "idle"
        self.setFixedHeight(62)
        self._pulse_timer = QTimer(self)
        self._pulse_timer.timeout.connect(self.update)

    def set_state(self, state: str):
        if state == self.state:
            return
        self.state = state
        if state == "active":
            self._pulse_timer.start(60)
        else:
            self._pulse_timer.stop()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.state == "active"
        done = self.state == "done"

        d = 9
        ix, iy = 8, self.height() / 2 - 6

        if not self.is_last:
            line_color = QColor(255, 255, 255, 90) if done else QColor(255, 255, 255, 28)
            p.setPen(QPen(line_color, 1))
            p.drawLine(int(ix), int(iy + d / 2 + 3), int(ix), self.height())

        if active or done:
            if active:
                pulse = 0.5 + 0.5 * math.sin(time.time() * 3.0)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, int(28 + 26 * pulse)))
                p.drawEllipse(QPointF(ix, iy), d / 2 + 7, d / 2 + 7)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(WHITE))
            p.drawEllipse(QPointF(ix, iy), d / 2, d / 2)
        else:
            p.setPen(QPen(QColor(GRAY_4), 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(ix, iy), d / 2, d / 2)

        p.setPen(QColor(WHITE if active else (GRAY_2 if done else GRAY_3)))
        f = QFont("Segoe UI")
        f.setPixelSize(16)
        f.setBold(active)
        p.setFont(f)
        p.drawText(QRectF(30, 0, self.width() - 66, self.height() - 12), Qt.AlignVCenter, self.title)

        status = "Сейчас" if active else ("Готово" if done else "Ожидание")
        p.setPen(QColor(GRAY_2 if active else GRAY_4))
        f2 = QFont("Segoe UI")
        f2.setPixelSize(10)
        p.setFont(f2)
        p.drawText(QRectF(30, self.height() - 20, self.width() - 66, 16), Qt.AlignVCenter, status)

        p.setPen(QColor(WHITE if active else GRAY_4))
        f3 = QFont("Segoe UI")
        f3.setPixelSize(12)
        f3.setBold(active)
        p.setFont(f3)
        p.drawText(QRectF(self.width() - 44, 0, 32, self.height() - 12),
                   Qt.AlignVCenter | Qt.AlignRight, self.number)
        p.end()


# ==============================================================================
# СПЛЭШ-ЭКРАН (КИНО-ВЕРСИЯ)
# ==============================================================================
class SplashGlass(GlassPanel):
    """
    Плотное стекло сплэша: звёздное поле, вращающийся луч-прожектор,
    парящая пыль, диагональный блик и двойная световая окантовка.
    """

    def __init__(self, radius: int = 40, parent=None):
        super().__init__(radius=radius, fill_alpha=255, parent=parent)
        self._t = random.uniform(0, 100)

        # Звёзды: статичные точки, мерцают по синусу
        self._stars = []
        for _ in range(80):
            self._stars.append({
                "fx": random.uniform(0.03, 0.97),
                "fy": random.uniform(0.03, 0.97),
                "r": random.uniform(0.5, 1.6),
                "phase": random.uniform(0, 2 * math.pi),
                "spd": random.uniform(0.05, 0.16),
                "alpha": random.randint(30, 120),
            })

        # Пыль: медленно дрейфует вверх
        self._dust = []
        for _ in range(30):
            self._dust.append({
                "fx": random.uniform(0.05, 0.95),
                "fy": random.uniform(0.05, 0.95),
                "r": random.uniform(0.9, 2.4),
                "vy": random.uniform(0.06, 0.22),
                "vx": random.uniform(-0.05, 0.05),
                "phase": random.uniform(0, 2 * math.pi),
                "alpha": random.randint(45, 130),
            })

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def _tick(self):
        self._t += 1.0
        self.update()

    def showEvent(self, event):
        self._timer.start(50)
        super().showEvent(event)

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = self.glass_path()
        p.setClipPath(path)
        w, h = self.width(), self.height()

        # Плотное тёмное тело стекла
        body = QLinearGradient(0, 0, 0, h)
        body.setColorAt(0.0, QColor("#15161C"))
        body.setColorAt(0.5, QColor("#0C0D12"))
        body.setColorAt(1.0, QColor("#07070A"))
        p.fillPath(path, body)

        # Вращающийся луч-прожектор (очень тихий)
        aur = QConicalGradient(QPointF(w * 0.5, h * 0.42), self._t * 0.12)
        aur.setColorAt(0.00, QColor(255, 255, 255, 0))
        aur.setColorAt(0.07, QColor(255, 255, 255, 8))
        aur.setColorAt(0.14, QColor(255, 255, 255, 0))
        aur.setColorAt(0.55, QColor(255, 255, 255, 0))
        aur.setColorAt(0.62, QColor(255, 255, 255, 5))
        aur.setColorAt(0.70, QColor(255, 255, 255, 0))
        aur.setColorAt(1.00, QColor(255, 255, 255, 0))
        p.fillPath(path, aur)

        # Верхнее свечение
        top_glow = QRadialGradient(QPointF(w * 0.5, -h * 0.1), w * 0.9)
        top_glow.setColorAt(0.0, QColor(255, 255, 255, 30))
        top_glow.setColorAt(0.5, QColor(255, 255, 255, 10))
        top_glow.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillPath(path, top_glow)

        # Нижнее эхо света
        bot_glow = QRadialGradient(QPointF(w * 0.5, h * 1.15), w * 0.8)
        bot_glow.setColorAt(0.0, QColor(255, 255, 255, 14))
        bot_glow.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillPath(path, bot_glow)

        # Звёзды
        for s in self._stars:
            tw = 0.5 + 0.5 * math.sin(self._t * s["spd"] + s["phase"])
            c = QColor(255, 255, 255, int(s["alpha"] * (0.25 + 0.75 * tw)))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(c))
            p.drawEllipse(QPointF(s["fx"] * w, s["fy"] * h), s["r"], s["r"])

        # Виньетка
        vig = QRadialGradient(QPointF(w * 0.5, h * 0.45), max(w, h) * 0.85)
        vig.setColorAt(0.0, QColor(0, 0, 0, 0))
        vig.setColorAt(0.75, QColor(0, 0, 0, 40))
        vig.setColorAt(1.0, QColor(0, 0, 0, 90))
        p.fillPath(path, vig)

        # Пыль поверх виньетки
        for d in self._dust:
            x = (d["fx"] + d["vx"] * self._t / 100.0) % 1.1 - 0.05
            y = (d["fy"] - d["vy"] * self._t / 100.0) % 1.1
            px, py = x * w, (1.0 - y) * h
            tw = 0.5 + 0.5 * math.sin(self._t * 0.12 + d["phase"])
            c = QColor(255, 255, 255, int(d["alpha"] * (0.35 + 0.65 * tw)))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(c))
            p.drawEllipse(QPointF(px, py), d["r"], d["r"])

        # Диагональный блик
        cycle = (self._t % 400) / 400.0
        bx = -0.3 + cycle * 1.6
        sweep = QLinearGradient(bx * w - w * 0.25, 0, bx * w + w * 0.25, h)
        sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
        sweep.setColorAt(0.5, QColor(255, 255, 255, 26))
        sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillPath(path, sweep)

        # Внешняя окантовка
        rim = QLinearGradient(0, 0, w, h)
        rim.setColorAt(0.0, QColor(255, 255, 255, 150))
        rim.setColorAt(0.45, QColor(255, 255, 255, 55))
        rim.setColorAt(0.75, QColor(255, 255, 255, 110))
        rim.setColorAt(1.0, QColor(255, 255, 255, 70))
        p.setPen(QPen(QBrush(rim), 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

        # Внутренняя кромка
        inner = QRectF(6.5, 6.5, w - 13, h - 13)
        inner_path = QPainterPath()
        inner_path.addRoundedRect(inner, self._radius - 6, self._radius - 6)
        rim2 = QLinearGradient(0, h, w, 0)
        rim2.setColorAt(0.0, QColor(255, 255, 255, 45))
        rim2.setColorAt(0.6, QColor(255, 255, 255, 8))
        rim2.setColorAt(1.0, QColor(255, 255, 255, 28))
        p.setPen(QPen(QBrush(rim2), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(inner_path)

        # Угловые метки
        m, arm = 26, 14
        p.setPen(QPen(QColor(255, 255, 255, 110), 1.4))
        corners = [
            ((m, m + arm), (m, m), (m + arm, m)),
            ((w - m - arm, m), (w - m, m), (w - m, m + arm)),
            ((m, h - m - arm), (m, h - m), (m + arm, h - m)),
            ((w - m - arm, h - m), (w - m, h - m), (w - m, h - m - arm)),
        ]
        for p1, p2, p3 in corners:
            p.drawLine(p1[0], p1[1], p2[0], p2[1])
            p.drawLine(p2[0], p2[1], p3[0], p3[1])
        p.end()


class SplashStage(QWidget):
    """
    Сцена сферы: орбитальные дуги, насечки, кометы,
    кольцо прогресса 0-360° со светящейся головкой
    и финальная световая волна.
    """

    def __init__(self, sphere: SphereWidget, parent=None):
        super().__init__(parent)
        self.setFixedSize(400, 400)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self._t = 0.0
        self._progress = 0.0
        self._flash_t = -1.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

        self.sphere = sphere
        self.sphere.setParent(self)
        self.sphere.setGeometry((400 - sphere.width()) // 2, (400 - sphere.height()) // 2,
                                sphere.width(), sphere.height())
        self.sphere.raise_()

    def set_progress(self, v: float):
        self._progress = max(0.0, min(1.0, v))

    def flash(self):
        self._flash_t = 0.0

    def _tick(self):
        self._t += 0.8
        if self._flash_t >= 0:
            self._flash_t += 0.035
            if self._flash_t > 1.0:
                self._flash_t = -1.0
        self.update()

    def showEvent(self, event):
        self._timer.start(30)
        super().showEvent(event)

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cx, cy = self.width() / 2, self.height() / 2
        t = self._t

        # Опорные окружности
        for rr, a in [(190, 16), (166, 24)]:
            p.setPen(QPen(QColor(255, 255, 255, a), 1))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(cx, cy), rr, rr)

        # Радиальные насечки
        p.setPen(QPen(QColor(255, 255, 255, 60), 1.2))
        ticks = 72
        for i in range(ticks):
            ang = math.radians(360.0 * i / ticks + t * 0.08)
            r1, r2 = 198, (206 if i % 6 == 0 else 203)
            p.drawLine(QPointF(cx + r1 * math.cos(ang), cy + r1 * math.sin(ang)),
                       QPointF(cx + r2 * math.cos(ang), cy + r2 * math.sin(ang)))

        # Вращающиеся дуги
        arc1 = QRectF(cx - 190, cy - 190, 380, 380)
        grad1 = QConicalGradient(QPointF(cx, cy), -t * 0.7)
        grad1.setColorAt(0.0, QColor(255, 255, 255, 220))
        grad1.setColorAt(0.14, QColor(255, 255, 255, 0))
        grad1.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setPen(QPen(QBrush(grad1), 2.4, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawArc(arc1, 0, 360 * 16)

        arc2 = QRectF(cx - 166, cy - 166, 332, 332)
        grad2 = QConicalGradient(QPointF(cx, cy), t * 0.45 + 120)
        grad2.setColorAt(0.0, QColor(255, 255, 255, 150))
        grad2.setColorAt(0.22, QColor(255, 255, 255, 0))
        grad2.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setPen(QPen(QBrush(grad2), 1.6, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(arc2, 0, 360 * 16)

        # Кометы
        for i, (rr, speed, base_a) in enumerate([(190, 0.7, 230), (166, -0.5, 160)]):
            ang = math.radians(t * speed + i * 2.1)
            px = cx + rr * math.cos(ang)
            py = cy + rr * math.sin(ang)
            for k in range(9):
                ta = ang - k * 0.055
                fade = (1.0 - k / 9.0)
                c = QColor(255, 255, 255, int(base_a * fade * 0.45))
                s = 1.9 * fade + 0.4
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(c))
                p.drawEllipse(QPointF(cx + rr * math.cos(ta), cy + rr * math.sin(ta)), s, s)
            glow = QRadialGradient(QPointF(px, py), 14)
            glow.setColorAt(0.0, QColor(255, 255, 255, 210))
            glow.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setBrush(QBrush(glow))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(px, py), 14, 14)
            p.setBrush(QBrush(QColor(WHITE)))
            p.drawEllipse(QPointF(px, py), 2.4, 2.4)

        # Кольцо прогресса
        ring_r = 218
        if ring_r + 6 <= self.width() / 2 + 20:
            p.setPen(QPen(QColor(255, 255, 255, 28), 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(cx, cy), ring_r, ring_r)

            if self._progress > 0.003:
                span = int(-360 * 16 * self._progress)
                ring_rect = QRectF(cx - ring_r, cy - ring_r, ring_r * 2, ring_r * 2)
                p.setPen(QPen(QBrush(QColor(WHITE)), 3, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(ring_rect, 90 * 16, span)

                head_a = math.radians(90 - 360 * self._progress)
                hx = cx + ring_r * math.cos(head_a)
                hy = cy - ring_r * math.sin(head_a)
                hg = QRadialGradient(QPointF(hx, hy), 11)
                hg.setColorAt(0.0, QColor(255, 255, 255, 230))
                hg.setColorAt(1.0, QColor(255, 255, 255, 0))
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(hg))
                p.drawEllipse(QPointF(hx, hy), 11, 11)
                p.setBrush(QBrush(QColor(WHITE)))
                p.drawEllipse(QPointF(hx, hy), 2.4, 2.4)

        # Финальная световая волна
        if self._flash_t >= 0:
            ft = self._flash_t
            rr = 130 + ft * 320
            a = int((1.0 - ft) * 190)
            if a > 2:
                p.setPen(QPen(QColor(255, 255, 255, a), 2.5))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPointF(cx, cy), rr, rr)
        p.end()


class ShimmerBar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(320, 10)
        self.value = 0.0
        self._tick_t = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def _tick(self):
        self._tick_t += 0.05
        self.update()

    def showEvent(self, event):
        self._timer.start(30)
        super().showEvent(event)

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def set_value(self, v: float):
        self.value = max(0.0, min(1.0, v))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        y = h / 2

        track = QLinearGradient(0, 0, w, 0)
        track.setColorAt(0.0, QColor(255, 255, 255, 70))
        track.setColorAt(1.0, QColor(255, 255, 255, 40))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(track))
        p.drawRoundedRect(QRectF(0, y - 2, w, 4), 2, 2)

        fill_w = w * self.value
        if fill_w > 2:
            fill = QLinearGradient(0, y - 2, 0, y + 2)
            fill.setColorAt(0.0, QColor(200, 200, 200, 255))
            fill.setColorAt(0.5, QColor(255, 255, 255, 255))
            fill.setColorAt(1.0, QColor(170, 170, 170, 255))
            p.setBrush(QBrush(fill))
            p.drawRoundedRect(QRectF(0, y - 2, fill_w, 4), 2, 2)

            head = self._tick_t % 1.0
            sweep = QLinearGradient(0, 0, fill_w, 0)
            sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
            lo = max(0.001, head - 0.08)
            hi = min(0.999, head + 0.02)
            if lo < hi:
                sweep.setColorAt(lo, QColor(255, 255, 255, 0))
                sweep.setColorAt(hi, QColor(255, 255, 255, 140))
            sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setBrush(QBrush(sweep))
            p.drawRoundedRect(QRectF(0, y - 2, fill_w, 4), 2, 2)

            glow = QRadialGradient(QPointF(fill_w, y), 12)
            glow.setColorAt(0.0, QColor(255, 255, 255, 210))
            glow.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setBrush(QBrush(glow))
            p.drawEllipse(QPointF(fill_w, y), 12, 12)
            p.setBrush(QBrush(QColor(WHITE)))
            p.drawEllipse(QPointF(fill_w, y), 2.2, 2.2)
        p.end()


class Splash(QWidget):
    finished = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(560, 740)
        screen = QApplication.primaryScreen().geometry()
        self.move((screen.width() - self.width()) // 2,
                  (screen.height() - self.height()) // 2)

        self.bg = SplashGlass(radius=40)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.bg)

        bl = QVBoxLayout(self.bg)
        bl.setContentsMargins(44, 48, 44, 42)
        bl.setSpacing(0)
        bl.setAlignment(Qt.AlignHCenter)

        # --- Надзаголовок ---
        kicker = QLabel("О Н И К С   S E T U P")
        kicker.setObjectName("splashKicker")
        kicker.setAlignment(Qt.AlignCenter)
        kicker_fx = QGraphicsOpacityEffect(kicker)
        kicker_fx.setOpacity(0.0)
        kicker.setGraphicsEffect(kicker_fx)
        bl.addWidget(kicker)
        bl.addSpacing(6)

        # --- Сцена: сфера + орбиты + кольцо прогресса ---
        self.stage_sphere = SphereWidget(size=250)
        self.stage_sphere.set_state("listen")
        self.stage_sphere.set_audio_level(0.12)
        self.stage = SplashStage(self.stage_sphere)
        bl.addWidget(self.stage, alignment=Qt.AlignCenter)
        bl.addSpacing(10)

        # --- Логотип: буквы проявляются каскадом ---
        logo_row = QHBoxLayout()
        logo_row.setSpacing(16)
        logo_row.setAlignment(Qt.AlignCenter)
        self._letter_anims = []
        for ch in "ОНИКС":
            lbl = QLabel(ch)
            lbl.setObjectName("splashLetter")
            fx = QGraphicsOpacityEffect(lbl)
            fx.setOpacity(0.0)
            lbl.setGraphicsEffect(fx)
            anim = QPropertyAnimation(fx, b"opacity", self)
            anim.setDuration(520)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            QTimer.singleShot(300 + len(self._letter_anims) * 140, anim.start)
            self._letter_anims.append(anim)
            logo_row.addWidget(lbl)
        bl.addLayout(logo_row)
        bl.addSpacing(14)

        # --- Подчёркивание «прочерчивается» слева направо ---
        self.underline = QWidget()
        self.underline.setFixedHeight(2)
        self.underline.setMaximumWidth(0)
        self.underline.setObjectName("splashUnderline")
        self.underline.setAttribute(Qt.WA_StyledBackground, True)
        bl.addWidget(self.underline, alignment=Qt.AlignHCenter)
        bl.addSpacing(10)

        self.tagline = QLabel("P E R S O N A L   A I")
        self.tagline.setObjectName("splashTagline")
        self.tagline.setAlignment(Qt.AlignCenter)
        self.tagline_fx = QGraphicsOpacityEffect(self.tagline)
        self.tagline_fx.setOpacity(0.0)
        self.tagline.setGraphicsEffect(self.tagline_fx)
        bl.addWidget(self.tagline)

        bl.addSpacing(46)

        # --- Нижний блок: полоса, процент, статус (появляется позже) ---
        lower = QWidget()
        lower.setAttribute(Qt.WA_TranslucentBackground)
        lo = QVBoxLayout(lower)
        lo.setContentsMargins(0, 0, 0, 0)
        lo.setSpacing(0)

        self.progress = ShimmerBar()
        lo.addWidget(self.progress, alignment=Qt.AlignCenter)
        lo.addSpacing(10)

        self.pct_lbl = QLabel("0%")
        self.pct_lbl.setObjectName("splashPct")
        self.pct_lbl.setAlignment(Qt.AlignCenter)
        lo.addWidget(self.pct_lbl)
        lo.addSpacing(16)

        self.status_lbl = QLabel("")
        self.status_lbl.setObjectName("splashStatus")
        self.status_lbl.setAlignment(Qt.AlignCenter)
        lo.addWidget(self.status_lbl)

        self._lower_fx = QGraphicsOpacityEffect(lower)
        self._lower_fx.setOpacity(0.0)
        lower.setGraphicsEffect(self._lower_fx)
        bl.addWidget(lower)
        bl.addSpacing(26)

        ver = QLabel(f"ONYX · {VERSION_TEXT}")
        ver.setObjectName("splashVersion")
        ver.setAlignment(Qt.AlignCenter)
        bl.addWidget(ver)

        # --- Хореография появления ---
        self.setWindowOpacity(0.0)
        self.fade_in = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade_in.setDuration(500)
        self.fade_in.setStartValue(0.0)
        self.fade_in.setEndValue(1.0)
        self.fade_in.start()

        kick_anim = QPropertyAnimation(kicker_fx, b"opacity", self)
        kick_anim.setDuration(500)
        kick_anim.setStartValue(0.0)
        kick_anim.setEndValue(1.0)
        QTimer.singleShot(120, kick_anim.start)
        self._kick_anim = kick_anim

        tag_anim = QPropertyAnimation(self.tagline_fx, b"opacity", self)
        tag_anim.setDuration(700)
        tag_anim.setStartValue(0.0)
        tag_anim.setEndValue(1.0)
        QTimer.singleShot(1000, tag_anim.start)
        self._tag_anim = tag_anim

        under_anim = QPropertyAnimation(self.underline, b"maximumWidth", self)
        under_anim.setDuration(900)
        under_anim.setStartValue(0)
        under_anim.setEndValue(240)
        under_anim.setEasingCurve(QEasingCurve.OutCubic)
        QTimer.singleShot(1150, under_anim.start)
        self._under_anim = under_anim

        lower_anim = QPropertyAnimation(self._lower_fx, b"opacity", self)
        lower_anim.setDuration(600)
        lower_anim.setStartValue(0.0)
        lower_anim.setEndValue(1.0)
        QTimer.singleShot(1350, lower_anim.start)
        self._lower_anim = lower_anim

        # --- Печатающийся статус ---
        self._type_text = ""
        self._type_pos = 0
        self._type_timer = QTimer(self)
        self._type_timer.timeout.connect(self._type_tick)

        # --- Таймер загрузки ---
        self.counter = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_progress)
        QTimer.singleShot(600, lambda: self.timer.start(28))

        self.fade_out: QPropertyAnimation | None = None

    def update_progress(self):
        self.counter += 1
        frac = self.counter / 100.0
        self.progress.set_value(frac)
        self.pct_lbl.setText(f"{self.counter}%")
        self.stage.set_progress(frac)

        # Сфера тихо «дышит»
        lvl = 0.10 + 0.10 * (0.5 + 0.5 * math.sin(time.time() * 0.9))
        self.stage_sphere.set_audio_level(lvl)

        if self.counter == 8:
            self._set_status("ИНИЦИАЛИЗАЦИЯ")
        elif self.counter == 30:
            self._set_status("ПРОВЕРКА СИСТЕМЫ")
        elif self.counter == 60:
            self._set_status("ПОДГОТОВКА ФАЙЛОВ")
        elif self.counter == 90:
            self._set_status("ПОЧТИ ГОТОВО")
        if self.counter >= 100:
            self.timer.stop()
            self._set_status("ГОТОВО")
            self.stage.flash()
            self.stage_sphere.set_audio_level(0.8)
            QTimer.singleShot(420, self._begin_fade)

    def _type_tick(self):
        self._type_pos += 1
        if self._type_pos >= len(self._type_text):
            self.status_lbl.setText(self._type_text)
            self._type_timer.stop()
        else:
            self.status_lbl.setText(self._type_text[:self._type_pos] + "_")

    def _set_status(self, text: str):
        self._type_text = text
        self._type_pos = 0
        self._type_timer.start(24)

    def _begin_fade(self):
        self.fade_out = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade_out.setDuration(450)
        self.fade_out.setStartValue(1.0)
        self.fade_out.setEndValue(0.0)
        self.fade_out.finished.connect(self._emit_finished)
        self.fade_out.start()

    def _emit_finished(self):
        self.finished.emit()
        self.close()

    def closeEvent(self, event):
        self.timer.stop()
        self._type_timer.stop()
        try:
            self.stage_sphere.timer.stop()
        except Exception:
            pass
        super().closeEvent(event)


# ==============================================================================
# ФОНОВЫЙ ПОТОК УСТАНОВКИ
# ==============================================================================
class InstallWorker(QThread):
    progress = Signal(int, str)
    log_msg = Signal(str)
    finished_ok = Signal(str, str)
    failed = Signal(str, bool)

    def __init__(self, source_exe, source_icon, install_dir, create_desktop_lnk, create_start_lnk,
                 download_url=None):
        super().__init__()
        self.source_exe = source_exe
        self.source_icon = source_icon
        self.install_dir = install_dir
        self.create_desktop_lnk = create_desktop_lnk
        self.create_start_lnk = create_start_lnk
        self.download_url = download_url
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def _check_cancelled(self) -> bool:
        if self._cancelled:
            self.log_msg.emit("Установка отменена пользователем.")
            return True
        return False

    def run(self):
        try:
            self.progress.emit(10, "Подготовка каталога установки…")
            self.log_msg.emit(f"Целевая папка: {self.install_dir}")

            if is_process_running(TARGET_EXE_NAME):
                self.log_msg.emit(f"Найден запущенный {TARGET_EXE_NAME} — завершаем процесс…")
                kill_process(TARGET_EXE_NAME)
                if is_process_running(TARGET_EXE_NAME):
                    self.failed.emit(
                        f"Не удалось завершить запущенный {TARGET_EXE_NAME}.\n"
                        "Закройте приложение вручную или перезапустите установщик "
                        "от имени администратора.",
                        True,
                    )
                    return

            if self._check_cancelled():
                return

            os.makedirs(self.install_dir, exist_ok=True)
            probe = os.path.join(self.install_dir, ".onyx_write_test")
            with open(probe, "w", encoding="utf-8") as f:
                f.write("ok")
            os.remove(probe)

            if self._check_cancelled():
                return

            # --- Загрузка Onyx.exe с GitHub, если локального файла нет ---
            tmp_dir = ""
            source_exe = self.source_exe
            if not (source_exe and os.path.isfile(source_exe)):
                if not self.download_url:
                    self.failed.emit(
                        "Onyx.exe не найден локально, а ссылка на GitHub недоступна.\n"
                        "Проверьте интернет и имя репозитория (GITHUB_REPO),\n"
                        "либо выберите файл вручную.",
                        False,
                    )
                    return
                self.progress.emit(18, "Загрузка Onyx.exe с GitHub…")
                self.log_msg.emit(f"Загрузка: {self.download_url}")
                try:
                    tmp_dir = tempfile.mkdtemp(prefix="onyx_setup_")
                    tmp_exe = os.path.join(tmp_dir, TARGET_EXE_NAME)

                    def _dl(done: int, total: int):
                        if total:
                            pct = 18 + int(34 * min(1.0, done / total))
                            self.progress.emit(
                                min(pct, 52),
                                f"Загрузка… {done / (1024 * 1024):.1f} из "
                                f"{total / (1024 * 1024):.1f} МБ",
                            )

                    download_file(
                        self.download_url,
                        tmp_exe,
                        progress_cb=_dl,
                        should_cancel=lambda: self._cancelled,
                    )
                    source_exe = tmp_exe
                    self.log_msg.emit("Загрузка завершена.")
                except Exception as e:
                    self.failed.emit(
                        f"Не удалось скачать Onyx.exe с GitHub:\n{e}\n\n"
                        "Проверьте интернет и GITHUB_REPO, либо выберите файл вручную.",
                        False,
                    )
                    return

            self.progress.emit(55, f"Копирование {TARGET_EXE_NAME}…")
            dst_exe = os.path.join(self.install_dir, TARGET_EXE_NAME)
            same_file = False
            try:
                same_file = os.path.samefile(source_exe, dst_exe)
            except OSError:
                same_file = os.path.abspath(source_exe) == os.path.abspath(dst_exe)
            if same_file:
                self.log_msg.emit("Onyx.exe уже находится в папке установки — копирование пропущено.")
            else:
                self.log_msg.emit(f"Копирование {os.path.basename(source_exe)} → {dst_exe}")
                shutil.copy2(source_exe, dst_exe)

            icon_for_shortcut = f"{dst_exe},0"
            if self.source_icon and os.path.isfile(self.source_icon):
                self.progress.emit(58, "Копирование иконки приложения…")
                assets_dir = os.path.join(self.install_dir, "assets")
                os.makedirs(assets_dir, exist_ok=True)
                dst_icon = os.path.join(assets_dir, "icon.ico")
                dst_icon_same = False
                try:
                    dst_icon_same = os.path.samefile(self.source_icon, dst_icon)
                except OSError:
                    dst_icon_same = os.path.abspath(self.source_icon) == os.path.abspath(dst_icon)
                if not dst_icon_same:
                    shutil.copy2(self.source_icon, dst_icon)
                icon_for_shortcut = f"{dst_icon},0"
                self.log_msg.emit(f"Иконка сохранена: {dst_icon}")

            desktop_lnk = ""
            if self.create_desktop_lnk:
                if self._check_cancelled():
                    return
                self.progress.emit(76, "Создание ярлыка на Рабочем столе…")
                desktop_dir = get_desktop_dir()
                desktop_lnk = os.path.join(desktop_dir, f"{APP_NAME}.lnk")
                create_windows_shortcut(desktop_lnk, dst_exe, self.install_dir, icon_for_shortcut)
                self.log_msg.emit(f"Ярлык на Рабочем столе: {desktop_lnk}")

            if self.create_start_lnk:
                if self._check_cancelled():
                    return
                self.progress.emit(90, "Добавление в меню «Пуск»…")
                sm_dir = os.path.join(get_start_menu_programs_dir(), INSTALL_FOLDER_NAME)
                sm_lnk = os.path.join(sm_dir, f"{APP_NAME}.lnk")
                create_windows_shortcut(sm_lnk, dst_exe, self.install_dir, icon_for_shortcut)
                self.log_msg.emit(f"Ярлык в меню Пуск: {sm_lnk}")

            self.progress.emit(100, "Установка успешно завершена!")
            self.log_msg.emit("Готово.")
            if tmp_dir:
                shutil.rmtree(tmp_dir, ignore_errors=True)
            self.finished_ok.emit(dst_exe, desktop_lnk)

        except PermissionError:
            self.failed.emit(
                f"Недостаточно прав для записи в:\n{self.install_dir}\n\n"
                "Для установки в Program Files требуются права администратора.",
                True,
            )
        except Exception as e:
            self.failed.emit(str(e), False)


# ==============================================================================
# ГЛАВНОЕ ОКНО
# ==============================================================================
class OnyxInstaller(QMainWindow):
    STEPS = ["Приветствие", "Параметры", "Установка", "Готово"]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Установка Оникс")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMinimumSize(1024, 640)

        icon_path = find_source_icon()
        if icon_path:
            self.setWindowIcon(QIcon(icon_path))

        self.source_exe = find_source_exe()
        self.download_url = get_latest_release_asset(TARGET_EXE_NAME)
        self.source_icon = icon_path
        self.installed_exe_path = ""
        self.worker: InstallWorker | None = None
        self._fade_anim: QPropertyAnimation | None = None

        self._build_ui()
        self._apply_styles()
        self._update_welcome_btn()
        self._go_step(0, animate=False)

    # ---------- ПОСТРОЕНИЕ ----------
    def _build_ui(self):
        self.root = AuroraCanvas()
        self.setCentralWidget(self.root)

        root_lay = QHBoxLayout(self.root)
        root_lay.setContentsMargins(24, 20, 24, 20)
        root_lay.setSpacing(20)

        self.side = GlassPanel(radius=28, fill_alpha=13)
        self.side.setFixedWidth(330)
        side_lay = QVBoxLayout(self.side)
        side_lay.setContentsMargins(30, 22, 24, 24)
        side_lay.setSpacing(0)

        topbar = QWidget()
        topbar.setFixedHeight(40)
        topbar.mousePressEvent = self._drag_press
        topbar.mouseDoubleClickEvent = self._toggle_fullscreen
        tbl = QHBoxLayout(topbar)
        tbl.setContentsMargins(0, 0, 0, 0)

        brand = QLabel("ONYX")
        brand.setObjectName("brandBig")
        version = QLabel(VERSION_TEXT)
        version.setObjectName("brandVersion")

        btn_min = QPushButton("—")
        btn_min.setObjectName("winBtn")
        btn_min.setFixedSize(34, 34)
        btn_min.setCursor(Qt.PointingHandCursor)
        btn_min.clicked.connect(self.showMinimized)

        self.btn_win_close = QPushButton("×")
        self.btn_win_close.setObjectName("winCloseBtn")
        self.btn_win_close.setFixedSize(34, 34)
        self.btn_win_close.setCursor(Qt.PointingHandCursor)
        self.btn_win_close.clicked.connect(self.close)

        tbl.addWidget(brand)
        tbl.addSpacing(8)
        tbl.addWidget(version)
        tbl.addStretch()
        tbl.addWidget(btn_min)
        tbl.addWidget(self.btn_win_close)
        side_lay.addWidget(topbar)

        tagline = QLabel("Персональный ИИ-помощник")
        tagline.setObjectName("tagline")
        side_lay.addWidget(tagline)

        side_lay.addSpacing(34)
        side_lay.addWidget(self._make_side_label("ХОД УСТАНОВКИ"))

        self.step_items: list[StepItem] = []
        for i, title in enumerate(self.STEPS):
            item = StepItem(f"0{i + 1}", title, is_last=(i == len(self.STEPS) - 1))
            self.step_items.append(item)
            side_lay.addWidget(item)

        side_lay.addStretch()

        self.admin_pill = QLabel("ADMIN" if is_admin() else "USER MODE")
        self.admin_pill.setObjectName("adminPill")
        self.admin_pill.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        side_lay.addWidget(self.admin_pill)
        side_lay.addSpacing(14)

        features = [
            ("voice", "Живой голос S2", "20+ голосов, смех, шёпот и паузы"),
            ("pc", "Управление ПК", "Приложения, громкость, таймеры, погода"),
            ("web", "Интернет и знания", "Валюты, Википедия, перевод, заметки"),
            ("glass", "Liquid Glass", "Матовое стекло, 24+ темы, Zen Mode"),
        ]
        for kind, f_title, f_desc in features:
            side_lay.addWidget(self._make_feature_card(kind, f_title, f_desc))
            side_lay.addSpacing(8)

        root_lay.addWidget(self.side)

        main_container = QWidget()
        main_lay = QVBoxLayout(main_container)
        main_lay.setContentsMargins(56, 46, 56, 40)
        main_lay.setSpacing(0)
        root_lay.addWidget(main_container, 1)

        self.stack = QStackedWidget()
        self.stack.setAttribute(Qt.WA_TranslucentBackground)
        self.stack_eff = QGraphicsOpacityEffect(self.stack)
        self.stack_eff.setOpacity(1.0)
        self.stack.setGraphicsEffect(self.stack_eff)

        self.stack.addWidget(self._build_page_welcome())
        self.stack.addWidget(self._build_page_config())
        self.stack.addWidget(self._build_page_install())
        self.stack.addWidget(self._build_page_done())
        main_lay.addWidget(self.stack, 1)

    def _make_side_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("sideCaption")
        lbl.setFixedHeight(26)
        return lbl

    def _make_feature_card(self, kind: str, title_txt: str, desc_txt: str) -> GlassCard:
        card = GlassCard(radius=14, fill_alpha=10)
        hl = QHBoxLayout(card)
        hl.setContentsMargins(10, 9, 10, 9)
        hl.setSpacing(12)

        icon = FeatureIcon(kind)
        icon.setFixedSize(40, 40)
        hl.addWidget(icon)

        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        t_lbl = QLabel(title_txt)
        t_lbl.setObjectName("cardTitleSm")
        d_lbl = QLabel(desc_txt)
        d_lbl.setObjectName("cardDescSm")
        d_lbl.setWordWrap(True)
        col.addWidget(t_lbl)
        col.addWidget(d_lbl)
        hl.addLayout(col, 1)
        return card

    # ---------- СТРАНИЦА 1 ----------
    def _build_page_welcome(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(20)

        hero = QHBoxLayout()
        hero.setSpacing(36)
        text_col = QVBoxLayout()
        text_col.setSpacing(12)

        kicker = QLabel("УСТАНОВЩИК · LIQUID GLASS")
        kicker.setObjectName("kicker")
        text_col.addWidget(kicker)

        title = QLabel("Добро пожаловать\nв Оникс")
        title.setObjectName("heroTitle")
        text_col.addWidget(title)

        sub = QLabel(
            "Оникс будет установлен в Program Files\\OnyxAI — с ярлыками на "
            "Рабочем столе и в меню «Пуск». Установка начнётся только после "
            "вашего подтверждения и займёт меньше минуты."
        )
        sub.setObjectName("heroSub")
        sub.setWordWrap(True)
        sub.setMaximumWidth(560)
        text_col.addWidget(sub)
        text_col.addStretch()

        self.welcome_sphere = SphereWidget(size=260)
        self.welcome_sphere.set_state("idle")
        hero.addLayout(text_col, 1)
        hero.addWidget(self.welcome_sphere, 0, Qt.AlignVCenter)
        lay.addLayout(hero)

        lay.addStretch()

        stats_row = QHBoxLayout()
        stats_row.setSpacing(24)
        stats = [("20+", "голосов"), ("24", "темы оформления"), ("< 1 мин", "время установки")]
        for value, caption in stats:
            card = GlassCard(radius=16, fill_alpha=10)
            card.setFixedSize(180, 92)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(18, 14, 18, 14)
            cl.setSpacing(2)
            v = QLabel(value)
            v.setObjectName("statValue")
            c = QLabel(caption)
            c.setObjectName("statCaption")
            cl.addWidget(v)
            cl.addWidget(c)
            cl.addStretch()
            stats_row.addWidget(card)
        stats_row.addStretch()
        lay.addLayout(stats_row)

        lay.addSpacing(4)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 12, 0, 0)
        footer.setSpacing(14)

        self.btn_welcome_config = QPushButton("Параметры…")
        self.btn_welcome_config.setObjectName("secondaryBtn")
        self.btn_welcome_config.setFixedHeight(54)
        self.btn_welcome_config.setMinimumWidth(160)
        self.btn_welcome_config.setCursor(Qt.PointingHandCursor)
        self.btn_welcome_config.clicked.connect(lambda: self._go_step(1))
        footer.addWidget(self.btn_welcome_config)

        self.btn_welcome_install = QPushButton("Установить  →")
        self.btn_welcome_install.setObjectName("primaryBtn")
        self.btn_welcome_install.setFixedHeight(54)
        self.btn_welcome_install.setCursor(Qt.PointingHandCursor)
        self.btn_welcome_install.clicked.connect(self._on_welcome_primary)
        footer.addWidget(self.btn_welcome_install, 1)

        lay.addLayout(footer)
        return w

    def _on_welcome_primary(self):
        has_local = bool(self.source_exe and os.path.isfile(self.source_exe))
        if has_local or self.download_url:
            self._start_install()
        else:
            self._go_step(1)

    def _update_welcome_btn(self):
        has_local = bool(self.source_exe and os.path.isfile(self.source_exe))
        if has_local or self.download_url:
            self.btn_welcome_install.setText("Установить  →")
        else:
            self.btn_welcome_install.setText("Продолжить  →")
        self.btn_welcome_install.setEnabled(True)

    # ---------- СТРАНИЦА 2 ----------
    def _build_page_config(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(18)

        kicker = QLabel("ШАГ 02")
        kicker.setObjectName("kicker")
        lay.addWidget(kicker)

        title = QLabel("Параметры установки")
        title.setObjectName("heroTitle")
        sub = QLabel("Приложение будет установлено в Program Files\\OnyxAI с файлом Onyx.exe внутри.")
        sub.setObjectName("heroSub")
        sub.setWordWrap(True)
        lay.addWidget(title)
        lay.addWidget(sub)

        path_card = GlassCard(radius=18, fill_alpha=12)
        pl = QVBoxLayout(path_card)
        pl.setContentsMargins(24, 20, 24, 20)
        pl.setSpacing(10)
        pl_lbl = QLabel("ПАПКА УСТАНОВКИ")
        pl_lbl.setObjectName("fieldCaption")

        path_row = QHBoxLayout()
        path_row.setSpacing(12)
        self.path_edit = QLineEdit(get_default_install_dir())
        self.path_edit.setObjectName("pathInput")
        self.path_edit.textChanged.connect(self._update_disk_info)

        btn_browse = QPushButton("Обзор…")
        btn_browse.setObjectName("secondaryBtn")
        btn_browse.setFixedHeight(46)
        btn_browse.setCursor(Qt.PointingHandCursor)
        btn_browse.clicked.connect(self._browse_dir)
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(btn_browse)

        self.disk_info_lbl = QLabel("")
        self.disk_info_lbl.setObjectName("cardDesc")
        pl.addWidget(pl_lbl)
        pl.addLayout(path_row)
        pl.addWidget(self.disk_info_lbl)
        lay.addWidget(path_card)

        opt_card = GlassCard(radius=18, fill_alpha=12)
        ol = QVBoxLayout(opt_card)
        ol.setContentsMargins(24, 20, 24, 20)
        ol.setSpacing(12)
        ol_lbl = QLabel("ЯРЛЫКИ И ПОДТВЕРЖДЕНИЕ")
        ol_lbl.setObjectName("fieldCaption")
        ol.addWidget(ol_lbl)

        self.chk_desktop = QCheckBox("Создать ярлык «Оникс» на Рабочем столе (с иконкой Оникса)")
        self.chk_desktop.setChecked(True)
        self.chk_start = QCheckBox("Добавить ярлык в меню «Пуск»")
        self.chk_start.setChecked(True)
        self.chk_confirm = QCheckBox("Подтверждаю установку Onyx.exe на этот компьютер")
        self.chk_confirm.setChecked(True)
        self.chk_confirm.stateChanged.connect(self._sync_install_btn)

        for chk in (self.chk_desktop, self.chk_start, self.chk_confirm):
            chk.setCursor(Qt.PointingHandCursor)
            chk.setObjectName("onyxCheck")
            ol.addWidget(chk)
        lay.addWidget(opt_card)

        self.exe_status_lbl = QLabel("")
        self.exe_status_lbl.setWordWrap(True)

        self.btn_pick_exe = QPushButton("Указать Onyx.exe вручную…")
        self.btn_pick_exe.setObjectName("secondaryBtn")
        self.btn_pick_exe.setFixedHeight(42)
        self.btn_pick_exe.setCursor(Qt.PointingHandCursor)
        self.btn_pick_exe.clicked.connect(self._pick_source_exe)

        lay.addStretch(1)

        lay.addWidget(self.exe_status_lbl)
        lay.addWidget(self.btn_pick_exe)
        self.btn_pick_exe.hide()
        lay.addSpacing(4)

        self.btn_install = QPushButton("Установить  →")
        self.btn_install.setObjectName("primaryBtn")
        self.btn_install.setFixedHeight(54)
        self.btn_install.setCursor(Qt.PointingHandCursor)
        self.btn_install.clicked.connect(self._start_install)

        lay.addLayout(self._make_footer("←  Назад", "Установить  →",
                                        lambda: self._go_step(0), self._start_install,
                                        second_btn=self.btn_install))

        self._update_disk_info()
        self._refresh_source_status()
        return w

    # ---------- СТРАНИЦА 3 ----------
    def _build_page_install(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(18)

        kicker = QLabel("ШАГ 03")
        kicker.setObjectName("kicker")
        lay.addWidget(kicker)

        title = QLabel("Установка Оникса…")
        title.setObjectName("heroTitle")
        self.install_stage_lbl = QLabel("Инициализация установщика…")
        self.install_stage_lbl.setObjectName("heroSub")
        lay.addWidget(title)
        lay.addWidget(self.install_stage_lbl)

        self.install_sphere = SphereWidget(size=150)
        self.install_sphere.set_state("think")
        sphere_row = QHBoxLayout()
        sphere_row.addStretch()
        sphere_row.addWidget(self.install_sphere)
        sphere_row.addStretch()
        lay.addLayout(sphere_row)

        prog_card = GlassCard(radius=18, fill_alpha=12)
        pl = QVBoxLayout(prog_card)
        pl.setContentsMargins(24, 20, 24, 20)
        pl.setSpacing(12)

        top_p = QHBoxLayout()
        self.prog_title_lbl = QLabel("Подготовка")
        self.prog_title_lbl.setObjectName("cardTitle")
        self.prog_pct_lbl = QLabel("0%")
        self.prog_pct_lbl.setObjectName("pctLbl")
        top_p.addWidget(self.prog_title_lbl)
        top_p.addStretch()
        top_p.addWidget(self.prog_pct_lbl)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(6)
        self.progress_bar.setObjectName("onyxProgress")

        pl.addLayout(top_p)
        pl.addWidget(self.progress_bar)
        lay.addWidget(prog_card)

        self.install_log = QTextEdit()
        self.install_log.setReadOnly(True)
        self.install_log.setObjectName("logBox")
        lay.addWidget(self.install_log, 1)

        self.btn_relaunch_admin = QPushButton("Перезапустить от имени администратора")
        self.btn_relaunch_admin.setObjectName("primaryBtn")
        self.btn_relaunch_admin.setFixedHeight(48)
        self.btn_relaunch_admin.setCursor(Qt.PointingHandCursor)
        self.btn_relaunch_admin.clicked.connect(self._do_relaunch_admin)
        self.btn_relaunch_admin.hide()
        lay.addWidget(self.btn_relaunch_admin)
        return w

    # ---------- СТРАНИЦА 4 ----------
    def _build_page_done(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)

        lay.addSpacing(6)
        self.done_sphere = SphereWidget(size=210)
        self.done_sphere.set_state("speak")
        self.done_sphere.set_audio_level(0.55)
        lay.addWidget(self.done_sphere, 0, Qt.AlignHCenter)

        kicker = QLabel("УСТАНОВКА ЗАВЕРШЕНА")
        kicker.setObjectName("kicker")
        kicker.setAlignment(Qt.AlignCenter)
        lay.addWidget(kicker)

        title = QLabel("Оникс установлен")
        title.setObjectName("heroTitle")
        title.setAlignment(Qt.AlignCenter)
        sub = QLabel("Все файлы скопированы, ярлык с иконкой добавлен на Рабочий стол.")
        sub.setObjectName("heroSub")
        sub.setAlignment(Qt.AlignCenter)
        sub.setWordWrap(True)
        lay.addWidget(title)
        lay.addWidget(sub)

        summary_card = GlassCard(radius=18, fill_alpha=12)
        sl = QVBoxLayout(summary_card)
        sl.setContentsMargins(24, 20, 24, 20)
        sl.setSpacing(8)
        self.done_path_lbl = QLabel("")
        self.done_path_lbl.setObjectName("cardTitle")
        self.done_path_lbl.setWordWrap(True)
        self.done_lnk_lbl = QLabel("")
        self.done_lnk_lbl.setObjectName("cardDesc")
        self.done_lnk_lbl.setWordWrap(True)
        sl.addWidget(self.done_path_lbl)
        sl.addWidget(self.done_lnk_lbl)
        lay.addWidget(summary_card)

        self.chk_launch_now = QCheckBox("Запустить Оникс сразу после закрытия установщика")
        self.chk_launch_now.setChecked(True)
        self.chk_launch_now.setObjectName("onyxCheck")
        self.chk_launch_now.setCursor(Qt.PointingHandCursor)
        lay.addWidget(self.chk_launch_now)

        lay.addStretch(1)
        lay.addLayout(self._make_footer("", "Готово", None, self._finish_and_close, hide_back=True))
        return w

    def _make_footer(self, back_text, next_text, back_cb, next_cb, second_btn=None, hide_back=False):
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 12, 0, 0)
        footer.setSpacing(14)
        if hide_back:
            footer.addStretch()
        else:
            btn_back = QPushButton(back_text)
            btn_back.setObjectName("secondaryBtn")
            btn_back.setFixedHeight(54)
            btn_back.setMinimumWidth(160)
            btn_back.setCursor(Qt.PointingHandCursor)
            btn_back.clicked.connect(back_cb)
            footer.addWidget(btn_back)

        btn_next = second_btn if second_btn is not None else QPushButton(next_text)
        if second_btn is None:
            btn_next.setObjectName("primaryBtn")
            btn_next.setFixedHeight(54)
            btn_next.setCursor(Qt.PointingHandCursor)
            btn_next.clicked.connect(next_cb)
        btn_next.setMinimumHeight(54)
        footer.addWidget(btn_next, 1)
        return footer

    # ---------- СТИЛИ ----------
    def _apply_styles(self):
        self.setStyleSheet(f"""
            QWidget {{
                color: {GRAY_1};
                font-family: 'Segoe UI', Arial, sans-serif;
            }}
            QLabel {{ border: none; background: transparent; }}

            QLabel#brandBig {{ color: {WHITE}; font-size: 24px; font-weight: 800; }}
            QLabel#brandVersion {{ color: {GRAY_3}; font-size: 12px; font-weight: 600; }}
            QLabel#tagline {{ color: {GRAY_3}; font-size: 12.5px; }}
            QLabel#sideCaption {{ color: {GRAY_4}; font-size: 10px; font-weight: 700; }}

            QLabel#adminPill {{
                color: {GRAY_1};
                background: rgba(255, 255, 255, 18);
                border: 1px solid rgba(255, 255, 255, 50);
                border-radius: 7px;
                padding: 5px 12px;
                font-size: 10px;
                font-weight: 700;
            }}

            QLabel#kicker {{ color: {GRAY_3}; font-size: 11px; font-weight: 700; }}
            QLabel#heroTitle {{ color: {WHITE}; font-size: 46px; font-weight: 300; }}
            QLabel#heroSub {{ color: {GRAY_3}; font-size: 14.5px; }}

            QLabel#statValue {{ color: {WHITE}; font-size: 30px; font-weight: 300; }}
            QLabel#statCaption {{ color: {GRAY_3}; font-size: 11.5px; }}

            QLabel#cardTitle {{ color: {WHITE}; font-size: 14.5px; font-weight: 600; }}
            QLabel#cardDesc {{ color: {GRAY_3}; font-size: 12.5px; }}
            QLabel#cardTitleSm {{ color: {GRAY_1}; font-size: 12.5px; font-weight: 600; }}
            QLabel#cardDescSm {{ color: {GRAY_3}; font-size: 11px; }}
            QLabel#fieldCaption {{ color: {GRAY_3}; font-size: 10px; font-weight: 700; }}
            QLabel#pctLbl {{ color: {WHITE}; font-size: 17px; font-weight: 700; }}

            QLabel#splashKicker {{ color: {GRAY_3}; font-size: 10px; font-weight: 700; }}
            QLabel#splashLetter {{ color: {WHITE}; font-size: 40px; font-weight: 300; }}
            QLabel#splashTagline {{ color: {GRAY_3}; font-size: 10px; font-weight: 600; }}
            QLabel#splashStatus {{ color: {GRAY_2}; font-size: 10.5px; font-weight: 700; }}
            QLabel#splashPct {{ color: {GRAY_2}; font-size: 12px; font-weight: 700; }}
            QLabel#splashVersion {{ color: {GRAY_4}; font-size: 10px; font-weight: 600; }}

            QWidget#splashUnderline {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 rgba(255,255,255,0), stop:0.15 {WHITE}, stop:0.85 {WHITE}, stop:1 rgba(255,255,255,0));
                border-radius: 1px;
            }}

            QLineEdit#pathInput {{
                background: rgba(0, 0, 0, 140);
                color: {GRAY_1};
                border: 1px solid rgba(255, 255, 255, 40);
                border-radius: 11px;
                padding: 11px 14px;
                font-size: 13px;
                selection-background-color: {WHITE};
                selection-color: {BLACK};
            }}
            QLineEdit#pathInput:focus {{ border: 1px solid {GRAY_2}; background: rgba(0, 0, 0, 190); }}

            QCheckBox#onyxCheck {{ color: {GRAY_1}; font-size: 13px; spacing: 10px; }}
            QCheckBox#onyxCheck::indicator {{
                width: 20px; height: 20px; border-radius: 6px;
                border: 1px solid rgba(255, 255, 255, 70);
                background: rgba(0, 0, 0, 90);
            }}
            QCheckBox#onyxCheck::indicator:hover {{ border: 1px solid {GRAY_2}; }}
            QCheckBox#onyxCheck::indicator:checked {{
                background: {WHITE};
                border: 1px solid {WHITE};
            }}

            QProgressBar#onyxProgress {{
                background: rgba(255, 255, 255, 22);
                border: none;
                border-radius: 3px;
            }}
            QProgressBar#onyxProgress::chunk {{
                background: {WHITE};
                border-radius: 3px;
            }}

            QTextEdit#logBox {{
                background: rgba(0, 0, 0, 150);
                color: {GRAY_3};
                border: 1px solid rgba(255, 255, 255, 28);
                border-radius: 14px;
                padding: 14px;
                font-family: Consolas, monospace;
                font-size: 12px;
            }}

            QPushButton#winBtn, QPushButton#winCloseBtn {{
                background: rgba(255, 255, 255, 12);
                color: {GRAY_2}; border: none; border-radius: 9px; font-size: 16px;
            }}
            QPushButton#winBtn:hover {{ background: rgba(255, 255, 255, 30); color: {WHITE}; }}
            QPushButton#winCloseBtn:hover {{ background: {WHITE}; color: {BLACK}; }}

            QPushButton#primaryBtn {{
                background: {WHITE};
                color: {BLACK};
                border: none;
                border-radius: 13px;
                font-size: 14.5px;
                font-weight: 700;
            }}
            QPushButton#primaryBtn:hover {{ background: {GRAY_1}; }}
            QPushButton#primaryBtn:pressed {{ background: {GRAY_2}; }}
            QPushButton#primaryBtn:disabled {{ background: rgba(255, 255, 255, 35); color: {GRAY_4}; }}

            QPushButton#secondaryBtn {{
                background: rgba(255, 255, 255, 12);
                color: {GRAY_1};
                border: 1px solid rgba(255, 255, 255, 55);
                border-radius: 13px;
                font-size: 13.5px;
                font-weight: 600;
                padding: 0 22px;
            }}
            QPushButton#secondaryBtn:hover {{
                background: rgba(255, 255, 255, 24);
                border: 1px solid {GRAY_2};
            }}
        """)

    # ---------- ЛОГИКА ----------
    def _drag_press(self, event):
        if event.button() == Qt.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()

    def _toggle_fullscreen(self, event):
        if self.isFullScreen():
            self.showMaximized()
        else:
            self.showFullScreen()

    def _go_step(self, idx: int, animate: bool = True):
        for i, item in enumerate(self.step_items):
            item.set_state("done" if i < idx else ("active" if i == idx else "idle"))

        if hasattr(self, "install_sphere"):
            self.install_sphere.set_state("think" if idx == 2 else "idle")
        if hasattr(self, "done_sphere"):
            if idx == 3:
                self.done_sphere.set_state("speak")
                self.done_sphere.set_audio_level(0.55)
            else:
                self.done_sphere.set_state("idle")
                self.done_sphere.set_audio_level(0.0)

        self.stack.setCurrentIndex(idx)
        if animate:
            if self._fade_anim:
                self._fade_anim.stop()
            anim = QPropertyAnimation(self.stack_eff, b"opacity", self)
            anim.setDuration(280)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.start()
            self._fade_anim = anim
        else:
            self.stack_eff.setOpacity(1.0)

    def _browse_dir(self):
        chosen = QFileDialog.getExistingDirectory(self, "Выберите папку установки", self.path_edit.text())
        if chosen:
            if os.path.basename(os.path.normpath(chosen)).lower() != INSTALL_FOLDER_NAME.lower():
                chosen = os.path.join(chosen, INSTALL_FOLDER_NAME)
            self.path_edit.setText(chosen)

    def _update_disk_info(self):
        path = self.path_edit.text().strip() or get_default_install_dir()
        drive = os.path.splitdrive(path)[0] or os.path.abspath(os.sep)
        if drive and not drive.endswith(os.sep):
            drive += os.sep
        try:
            usage = shutil.disk_usage(drive if os.path.exists(drive) else os.path.abspath(os.sep))
            free_gb = usage.free / (1024 ** 3)
            self.disk_info_lbl.setText(
                f"Свободно на диске: {free_gb:.1f} ГБ  ·  Итоговый файл: {os.path.join(path, TARGET_EXE_NAME)}"
            )
        except Exception:
            self.disk_info_lbl.setText(f"Итоговый файл: {os.path.join(path, TARGET_EXE_NAME)}")

    def _refresh_source_status(self):
        if self.source_exe and os.path.isfile(self.source_exe):
            mb = os.path.getsize(self.source_exe) / (1024 * 1024)
            self.exe_status_lbl.setText(f"Источник найден автоматически: {os.path.basename(self.source_exe)} ({mb:.1f} МБ)")
            self.exe_status_lbl.setStyleSheet(f"color: {GRAY_2}; font-size: 12px;")
            self.btn_pick_exe.hide()
        elif self.download_url:
            self.exe_status_lbl.setText(
                "Onyx.exe будет загружен с GitHub (последний релиз репозитория)."
            )
            self.exe_status_lbl.setStyleSheet(f"color: {GRAY_2}; font-size: 12px;")
            self.btn_pick_exe.hide()
        else:
            self.exe_status_lbl.setText(
                "Нет интернета или релиз не найден. Укажите Onyx.exe вручную:"
            )
            self.exe_status_lbl.setStyleSheet(f"color: {GRAY_2}; font-size: 12px;")
            self.btn_pick_exe.show()
        self._sync_install_btn()
        self._update_welcome_btn()

    def _pick_source_exe(self):
        p, _ = QFileDialog.getOpenFileName(self, "Выберите Onyx.exe", "", "Исполняемые файлы (*.exe)")
        if p and os.path.isfile(p):
            self.source_exe = p
            self._refresh_source_status()

    def _sync_install_btn(self):
        has_local = bool(self.source_exe and os.path.isfile(self.source_exe))
        ok = self.chk_confirm.isChecked() and (has_local or bool(self.download_url))
        self.btn_install.setEnabled(ok)

    def _start_install(self):
        has_local = bool(self.source_exe and os.path.isfile(self.source_exe))
        if not has_local and not self.download_url:
            QMessageBox.warning(
                self, "Файл не найден",
                "Сначала выберите Onyx.exe или подключитесь к интернету.",
            )
            return
        install_dir = self.path_edit.text().strip() or get_default_install_dir()

        self._go_step(2)
        self.btn_win_close.setEnabled(False)
        self.btn_relaunch_admin.hide()
        self.install_log.clear()
        self.progress_bar.setValue(0)
        self.prog_pct_lbl.setText("0%")

        self.worker = InstallWorker(
            source_exe=self.source_exe,
            source_icon=self.source_icon,
            install_dir=install_dir,
            create_desktop_lnk=self.chk_desktop.isChecked(),
            create_start_lnk=self.chk_start.isChecked(),
            download_url=self.download_url,
        )
        self.worker.progress.connect(self._on_install_progress)
        self.worker.log_msg.connect(self.install_log.append)
        self.worker.finished_ok.connect(self._on_install_done)
        self.worker.failed.connect(self._on_install_failed)
        self.worker.start()

    def _on_install_progress(self, pct: int, stage: str):
        self.progress_bar.setValue(pct)
        self.prog_pct_lbl.setText(f"{pct}%")
        self.prog_title_lbl.setText(stage)
        self.install_stage_lbl.setText(stage)
        if hasattr(self, "install_sphere"):
            self.install_sphere.set_audio_level(0.15 + 0.6 * (pct / 100.0))

    def _on_install_done(self, dst_exe: str, desktop_lnk: str):
        self.installed_exe_path = dst_exe
        self.btn_win_close.setEnabled(True)
        self.done_path_lbl.setText(f"Установлено в: {dst_exe}")
        self.done_lnk_lbl.setText(
            f"Ярлык создан: {desktop_lnk}" if desktop_lnk else "Ярлык на Рабочем столе не создавался."
        )
        self._go_step(3)

    def _on_install_failed(self, msg: str, need_admin: bool):
        self.btn_win_close.setEnabled(True)
        self.install_stage_lbl.setText("Установка прервана из-за ошибки.")
        self.install_log.append(f"\n[ОШИБКА] {msg}")
        if hasattr(self, "install_sphere"):
            self.install_sphere.set_state("idle")
            self.install_sphere.set_audio_level(0.0)
        if need_admin and sys.platform == "win32":
            self.btn_relaunch_admin.show()
        else:
            QMessageBox.critical(self, "Ошибка установки", msg)
            self._go_step(1)

    def _do_relaunch_admin(self):
        if relaunch_as_admin():
            QApplication.quit()
        else:
            QMessageBox.warning(self, "UAC", "Не удалось запросить права администратора.")

    def _finish_and_close(self):
        if self.chk_launch_now.isChecked() and self.installed_exe_path and os.path.isfile(self.installed_exe_path):
            try:
                subprocess.Popen([self.installed_exe_path], cwd=os.path.dirname(self.installed_exe_path))
            except Exception as e:
                QMessageBox.warning(self, "Запуск", f"Не удалось запустить Оникс: {e}")
        self.close()

    def closeEvent(self, event):
        if self.worker is not None and self.worker.isRunning():
            answer = QMessageBox.question(
                self,
                "Установка идёт",
                "Установка ещё не завершена. Прервать и закрыть?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.worker.cancel()
            if not self.worker.wait(5000):
                self.worker.terminate()
            self.worker = None
        super().closeEvent(event)


if __name__ == "__main__":
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Onyx.Setup.Installer")
        except Exception:
            pass
        if not is_admin():
            if relaunch_as_admin():
                sys.exit(0)

    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    splash = Splash()

    def launch_main():
        win = OnyxInstaller()
        win.showFullScreen()
        splash.deleteLater()

    splash.finished.connect(launch_main)
    splash.show()
    sys.exit(app.exec())
