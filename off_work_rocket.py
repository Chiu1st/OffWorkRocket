import ctypes
import json
import math
import os
import random
import sys
import time
import winsound
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import (
    QFileInfo,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QFont,
    QFontMetrics,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileIconProvider,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import QTime

from desktop_icons import DesktopIconController

# ==============================================================================
# OffWorkRocket — 下班火箭发射台 + 实时掉金币存钱罐 (Windows Desktop Edition)
# - 60 FPS Per-Pixel Alpha Transparent Glass Coin Jar & Launch Console
# - Real 2D Physics Bouncing 3D Gold Coins + Crisp Synthesized Sound Effects
# - Straps a REAL Windows Desktop Icon (WeChat / DingTalk / WeCom / Custom File)
#   onto the Rocket Nosecone and Blasts It Into Orbit at Off-Work Time (or 5s Demo)!
# - Press Esc ANYTIME to 100% losslessly restore desktop icons (ZERO file changes!)
# ==============================================================================
APP_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
DATA_DIR = Path(__file__).resolve().parent
SFX_DIR = APP_DIR / "sfx"
if not SFX_DIR.exists():
    SFX_DIR = DATA_DIR / "sfx"
CONFIG_PATH = DATA_DIR / "config.json"

DEFAULT_CONFIG = {
    "monthly_salary": 15000.0,
    "work_days": 21.75,
    "start_time": "09:00",
    "end_time": "18:00",
    "sound_enabled": True,
    "demo_countdown": 5,
    "selected_target": "",
}

COMEDY_PRESETS = [
    {"name": "钉钉", "tag": "dingtalk", "bubble": "钉钉：别带我走啊！！", "color": "#1677FF", "symbol": "钉"},
    {"name": "企业微信", "tag": "wecom", "bubble": "企微：还有一个会没开！", "color": "#2B7DE9", "symbol": "企"},
    {"name": "微信", "tag": "wechat", "bubble": "微信：凭什么绑我上天？！", "color": "#07C160", "symbol": "微"},
    {"name": "2026年终总结.docx", "tag": "docx", "bubble": "年终总结：我还没保存！！", "color": "#2563EB", "symbol": "W"},
    {"name": "老板画的饼.pptx", "tag": "pptx", "bubble": "PPT：再改第18版！！", "color": "#EA580C", "symbol": "P"},
]

BUBBLE_BY_KEYWORD = [
    ("微信", "微信：凭什么绑我上天？！"),
    ("wechat", "微信：凭什么绑我上天？！"),
    ("钉钉", "钉钉：别带我走啊！！"),
    ("ding", "钉钉：别带我走啊！！"),
    ("企微", "企微：还有一条未读消息！"),
    ("飞书", "飞书：别走！文档还没写完！"),
    ("feishu", "飞书：别走！文档还没写完！"),
    ("wps", "WPS：再改最后一版！！"),
    ("excel", "表格：公式还没拉完！！"),
    ("word", "文档：我还没点保存！！"),
    ("总结", "年终总结：放我下来！！"),
]


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except Exception:
            pass
    return cfg


def save_config(cfg: dict):
    try:
        CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def play_sfx(name: str, enabled: bool = True):
    if not enabled:
        return
    p = SFX_DIR / f"{name}.wav"
    if p.exists():
        try:
            winsound.PlaySound(str(p), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except Exception:
            pass


def make_preset_pixmap(preset: dict, size: int = 64) -> QPixmap:
    """Crisp glossy squircle vector icon for built-in comedy presets."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    rect = QRectF(3, 3, size - 6, size - 6)
    base = QColor(preset["color"])
    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0.0, base.lighter(122))
    grad.setColorAt(1.0, base.darker(118))
    p.setPen(QPen(QColor(255, 255, 255, 110), 1.6))
    p.setBrush(grad)
    p.drawRoundedRect(rect, size * 0.24, size * 0.24)
    # Top glass sheen
    sheen = QLinearGradient(rect.topLeft(), QPointF(rect.left(), rect.center().y()))
    sheen.setColorAt(0.0, QColor(255, 255, 255, 85))
    sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(sheen)
    p.drawRoundedRect(QRectF(5, 5, size - 10, (size - 10) * 0.48), size * 0.2, size * 0.2)
    # Crisp emblem letter
    p.setPen(QColor("#FFFFFF"))
    font = QFont("Microsoft YaHei UI", int(size * 0.42), QFont.Bold)
    p.setFont(font)
    p.drawText(rect, Qt.AlignCenter, preset["symbol"])
    p.end()
    return pm


def get_panic_bubble(icon_name: str) -> str:
    low = icon_name.lower()
    for k, msg in BUBBLE_BY_KEYWORD:
        if k in low:
            return msg
    short = icon_name[:8]
    return f"{short}：救命！别带我走！"


# ==============================================================================
# 1. FULL-SCREEN CLICK-THROUGH 60 FPS ROCKET LAUNCH & CONFETTI OVERLAY
# ==============================================================================
class LaunchOverlay(QWidget):
    launch_finished = Signal(bool)  # True if a real desktop icon was moved

    def __init__(self, icon_ctrl: DesktopIconController):
        super().__init__()
        self.icon_ctrl = icon_ctrl
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowTransparentForInput
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)

        scr = QApplication.primaryScreen().geometry()
        self.setGeometry(scr)
        self.W = scr.width()
        self.H = scr.height()

        self.phase = "IDLE"  # IDLE | COUNTDOWN | LIFTOFF | CELEBRATE
        self.phase_t = 0.0
        self.countdown_total = 5.0
        self.last_beep_sec = -1
        self.sound_enabled = True
        self.earned_text = "¥388.00"

        # Rocket state
        self.rocket_x = self.W - 260.0
        self.rocket_y = float(self.H + 160)
        self.rocket_base_y = float(self.H - 175)
        self.rocket_vy = 0.0
        self.rocket_shake = 0.0

        # Strapped target icon
        self.target_name = "钉钉"
        self.target_pixmap = make_preset_pixmap(COMEDY_PRESETS[0], 64)
        self.target_bubble = "钉钉：别带我走啊！！"
        self.target_lv_idx = -1
        self.target_orig_xy = (0, 0)
        self.moved_real_icon = False

        # Particle pools
        self.smoke = []      # [x, y, vx, vy, r, alpha, grow, life, max_life]
        self.sparks = []     # [x, y, vx, vy, r, color, life, max_life]
        self.confetti = []   # [x, y, vx, vy, w, h, rot, vrot, tilt, vtilt, color]
        self.rain_coins = [] # [x, y, vx, vy, r, phase]

        self._last_ts = time.perf_counter()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

    def start_sequence(
        self,
        countdown_sec: int,
        anchor_x: float,
        target_name: str,
        target_pixmap: QPixmap,
        lv_idx: int,
        orig_xy: tuple[int, int],
        earned_text: str,
        sound_enabled: bool,
    ):
        scr = QApplication.primaryScreen().geometry()
        self.setGeometry(scr)
        self.W, self.H = scr.width(), scr.height()

        self.countdown_total = float(max(3, countdown_sec))
        self.phase = "COUNTDOWN"
        self.phase_t = 0.0
        self.last_beep_sec = int(countdown_sec) + 1
        self.sound_enabled = sound_enabled
        self.earned_text = earned_text

        self.rocket_x = max(160.0, min(self.W - 180.0, anchor_x))
        self.rocket_base_y = float(self.H - 190)
        self.rocket_y = float(self.H + 140)
        self.rocket_vy = 0.0
        self.rocket_shake = 0.0

        self.target_name = target_name
        self.target_pixmap = target_pixmap
        self.target_bubble = get_panic_bubble(target_name)
        self.target_lv_idx = lv_idx
        self.target_orig_xy = orig_xy
        self.moved_real_icon = False

        self.smoke.clear()
        self.sparks.clear()
        self.confetti.clear()
        self.rain_coins.clear()

        self._last_ts = time.perf_counter()
        self.show()
        self.raise_()
        if not self.timer.isActive():
            self.timer.start(16)  # ~60 FPS

    def abort_and_hide(self):
        self.phase = "IDLE"
        self.timer.stop()
        self.hide()

    def _spawn_celebration_burst(self):
        play_sfx("celebration", self.sound_enabled)
        colors = [
            QColor("#FF5E7E"), QColor("#FFD166"), QColor("#06D6A0"),
            QColor("#38BDF8"), QColor("#C084FC"), QColor("#FB923C"), QColor("#FFFBEB"),
        ]
        # 240 joyous tumbling 3D confetti ribbons bursting from top-center & rocket exit column!
        for _ in range(240):
            cx = self.rocket_x + random.uniform(-420, 420)
            cx = max(40, min(self.W - 40, cx))
            cy = random.uniform(-120, 80)
            vx = random.uniform(-220, 220)
            vy = random.uniform(120, 480)
            self.confetti.append([
                cx, cy, vx, vy,
                random.uniform(9, 17), random.uniform(5, 9),
                random.uniform(0, 360), random.uniform(-360, 360),
                random.uniform(0, 6.28), random.uniform(4.0, 10.0),
                random.choice(colors),
            ])
        # 32 celebratory golden rain coins
        for _ in range(32):
            self.rain_coins.append([
                random.uniform(self.W * 0.12, self.W * 0.88),
                random.uniform(-260, -20),
                random.uniform(-60, 60),
                random.uniform(220, 460),
                random.uniform(13, 19),
                random.uniform(0, 6.28),
            ])

    def _tick(self):
        now = time.perf_counter()
        dt = min(0.05, max(0.004, now - self._last_ts))
        self._last_ts = now
        self.phase_t += dt

        if self.phase == "COUNTDOWN":
            rem = self.countdown_total - self.phase_t
            # Smoothly rise rocket out of the taskbar during first 1.1s!
            rise_p = min(1.0, self.phase_t / 1.1)
            ease = 1.0 - (1.0 - rise_p) ** 3
            self.rocket_y = (self.H + 140) + (self.rocket_base_y - (self.H + 140)) * ease

            # Play crisp countdown beep on integer crossings (5, 4, 3, 2, 1)
            sec_int = int(math.ceil(rem))
            if 1 <= sec_int < self.last_beep_sec:
                self.last_beep_sec = sec_int
                play_sfx("countdown_beep", self.sound_enabled)

            # Building pre-ignition rumble + cryogenic liquid-oxygen mist!
            urgency = max(0.0, 1.0 - rem / self.countdown_total)
            self.rocket_shake = (urgency ** 1.6) * 5.2
            if random.random() < 0.45 + urgency * 0.55:
                nozzle_y = self.rocket_y + 78
                self.smoke.append([
                    self.rocket_x + random.uniform(-20, 20),
                    nozzle_y + random.uniform(0, 12),
                    random.uniform(-85, 85),
                    random.uniform(15, 55),
                    random.uniform(14, 24),
                    0.55,
                    random.uniform(24, 42),
                    0.0,
                    random.uniform(0.9, 1.5),
                ])

            if rem <= 0.0:
                self.phase = "LIFTOFF"
                self.phase_t = 0.0
                self.rocket_vy = 160.0
                play_sfx("rocket_launch", self.sound_enabled)
                # Hijack real desktop icon off-screen seamlessly (100% lossless!)
                if self.target_lv_idx >= 0:
                    self.icon_ctrl.save_icon_pos(self.target_lv_idx, *self.target_orig_xy)
                    self.icon_ctrl.move_icon(self.target_lv_idx, int(self.rocket_x - 32), int(self.rocket_y - 125))
                    self.moved_real_icon = True

        elif self.phase == "LIFTOFF":
            # Explosive quadratic aerospace liftoff acceleration!
            accel = 1750.0 + self.phase_t * 1400.0
            self.rocket_vy += accel * dt
            self.rocket_y -= self.rocket_vy * dt
            self.rocket_shake = max(1.0, 4.5 - self.phase_t * 1.4)

            if self.moved_real_icon and self.target_lv_idx >= 0:
                # Park real icon safely off-screen above top once rocket passes top edge
                iy = max(-260, int(self.rocket_y - 125))
                self.icon_ctrl.move_icon(self.target_lv_idx, int(self.rocket_x - 32), iy)

            # Dense volumetric exhaust smoke + fiery golden sparks!
            nozzle_y = self.rocket_y + 82
            for _ in range(4):
                self.smoke.append([
                    self.rocket_x + random.uniform(-22, 22),
                    nozzle_y + random.uniform(-5, 18),
                    random.uniform(-110, 110),
                    random.uniform(120, 320),
                    random.uniform(18, 34),
                    0.78,
                    random.uniform(35, 65),
                    0.0,
                    random.uniform(0.85, 1.45),
                ])
            for _ in range(5):
                self.sparks.append([
                    self.rocket_x + random.uniform(-14, 14),
                    nozzle_y + random.uniform(0, 26),
                    random.uniform(-210, 210),
                    random.uniform(220, 560),
                    random.uniform(2.5, 5.5),
                    random.choice([QColor("#FFFBEB"), QColor("#FDE047"), QColor("#FB923C"), QColor("#F97316")]),
                    0.0,
                    random.uniform(0.35, 0.75),
                ])

            if self.rocket_y < -260:
                self.phase = "CELEBRATE"
                self.phase_t = 0.0
                self._spawn_celebration_burst()

        elif self.phase == "CELEBRATE":
            if self.phase_t > 6.6:
                self.phase = "IDLE"
                self.timer.stop()
                self.hide()
                self.launch_finished.emit(self.moved_real_icon)
                return

        # Update smoke clouds
        new_smoke = []
        for s in self.smoke:
            s[7] += dt
            if s[7] < s[8]:
                s[0] += s[2] * dt
                s[1] += s[3] * dt
                s[2] *= 0.96
                s[3] *= 0.96
                s[4] += s[6] * dt
                new_smoke.append(s)
        self.smoke = new_smoke

        # Update sparks
        new_sparks = []
        for sp in self.sparks:
            sp[6] += dt
            if sp[6] < sp[7]:
                sp[0] += sp[2] * dt
                sp[1] += sp[3] * dt
                sp[3] += 420 * dt
                new_sparks.append(sp)
        self.sparks = new_sparks

        # Update confetti
        new_conf = []
        for c in self.confetti:
            c[0] += c[2] * dt + math.sin(c[8]) * 38 * dt
            c[1] += c[3] * dt
            c[2] *= 0.992
            c[3] = min(520.0, c[3] + 290 * dt)
            c[6] += c[7] * dt
            c[8] += c[9] * dt
            if c[1] < self.H + 60:
                new_conf.append(c)
        self.confetti = new_conf

        # Update rain coins
        new_rc = []
        for rc in self.rain_coins:
            rc[0] += rc[2] * dt
            rc[1] += rc[3] * dt
            rc[3] = min(680.0, rc[3] + 520 * dt)
            rc[5] += 8.5 * dt
            if rc[1] < self.H + 50:
                new_rc.append(rc)
        self.rain_coins = new_rc

        self.update()

    def _draw_rocket(self, p: QPainter, cx: float, cy: float, is_ignited: bool):
        p.save()
        sx = random.uniform(-self.rocket_shake, self.rocket_shake)
        sy = random.uniform(-self.rocket_shake * 0.5, self.rocket_shake * 0.5)
        p.translate(cx + sx, cy + sy)
        p.scale(1.26, 1.26)  # Bold, unmistakable silhouette on phone-recorded vertical video!

        # 1. Seamless feathered volumetric plasma flame plume (ZERO hard ellipse boundary!)
        if is_ignited:
            flicker = random.uniform(0.88, 1.16)
            outer_h = 142 * flicker
            inner_h = 84 * flicker
            r_glow = outer_h * 0.88
            glow = QRadialGradient(QPointF(0, 118), r_glow)
            glow.setColorAt(0.0, QColor(255, 232, 145, 220))
            glow.setColorAt(0.32, QColor(255, 130, 40, 145))
            glow.setColorAt(0.68, QColor(255, 72, 18, 45))
            glow.setColorAt(1.0, QColor(255, 60, 10, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QPointF(0, 118), r_glow, r_glow)

            # Sculpted layered flame cone
            p.setBrush(QColor(255, 108, 28, 240))
            p.drawPolygon(QPolygonF([QPointF(-22, 74), QPointF(22, 74), QPointF(0, 74 + outer_h)]))
            p.setBrush(QColor(255, 228, 95, 248))
            p.drawPolygon(QPolygonF([QPointF(-14, 74), QPointF(14, 74), QPointF(0, 74 + inner_h)]))
            p.setBrush(QColor(255, 255, 248, 255))
            p.drawPolygon(QPolygonF([QPointF(-7, 74), QPointF(7, 74), QPointF(0, 74 + inner_h * 0.56)]))

        # 2. Left & right crimson aerodynamic tail fins
        fin_grad_l = QLinearGradient(-56, 30, -24, 78)
        fin_grad_l.setColorAt(0.0, QColor("#FF5A4E"))
        fin_grad_l.setColorAt(1.0, QColor("#B91C1C"))
        p.setPen(QPen(QColor(255, 255, 255, 70), 1.2))
        p.setBrush(fin_grad_l)
        left_fin = QPainterPath()
        left_fin.moveTo(-28, 22)
        left_fin.quadTo(-58, 48, -54, 82)
        left_fin.lineTo(-24, 68)
        left_fin.closeSubpath()
        p.drawPath(left_fin)

        right_fin = QPainterPath()
        right_fin.moveTo(28, 22)
        right_fin.quadTo(58, 48, 54, 82)
        right_fin.lineTo(24, 68)
        right_fin.closeSubpath()
        p.drawPath(right_fin)

        # 3. Nozzle bell
        nozzle_g = QLinearGradient(-20, 66, 20, 66)
        nozzle_g.setColorAt(0.0, QColor("#334155"))
        nozzle_g.setColorAt(0.5, QColor("#94A3B8"))
        nozzle_g.setColorAt(1.0, QColor("#1E293B"))
        p.setBrush(nozzle_g)
        p.setPen(QPen(QColor("#0F172A"), 1.2))
        p.drawPolygon(QPolygonF([QPointF(-16, 62), QPointF(16, 62), QPointF(23, 78), QPointF(-23, 78)]))

        # 4. Sleek pearl-white metallic rocket fuselage
        body_path = QPainterPath()
        body_path.moveTo(0, -82)
        body_path.cubicTo(32, -45, 36, 15, 26, 66)
        body_path.lineTo(-26, 66)
        body_path.cubicTo(-36, 15, -32, -45, 0, -82)
        body_path.closeSubpath()

        body_g = QLinearGradient(-34, 0, 34, 0)
        body_g.setColorAt(0.0, QColor("#CBD5E1"))
        body_g.setColorAt(0.35, QColor("#FFFFFF"))
        body_g.setColorAt(0.75, QColor("#E2E8F0"))
        body_g.setColorAt(1.0, QColor("#94A3B8"))
        p.setBrush(body_g)
        p.setPen(QPen(QColor(15, 23, 42, 110), 1.6))
        p.drawPath(body_path)

        # 5. Red aerospace nosecone cap + golden stripe band
        p.save()
        p.setClipPath(body_path)
        nose_g = QLinearGradient(-22, -82, 22, -44)
        nose_g.setColorAt(0.0, QColor("#FB7185"))
        nose_g.setColorAt(0.5, QColor("#EF4444"))
        nose_g.setColorAt(1.0, QColor("#B91C1C"))
        p.setPen(Qt.NoPen)
        p.setBrush(nose_g)
        p.drawRect(QRectF(-40, -86, 80, 42))
        p.setBrush(QColor("#FBBF24"))
        p.drawRect(QRectF(-40, -45, 80, 7))
        p.setBrush(QColor("#EF4444"))
        p.drawRect(QRectF(-40, 52, 80, 14))
        p.restore()

        # 6. Sapphire glowing glass porthole window
        p.setPen(QPen(QColor("#64748B"), 4.2))
        win_g = QRadialGradient(QPointF(-5, -14), 22)
        win_g.setColorAt(0.0, QColor("#BAE6FD"))
        win_g.setColorAt(0.45, QColor("#38BDF8"))
        win_g.setColorAt(1.0, QColor("#0369A1"))
        p.setBrush(win_g)
        p.drawEllipse(QPointF(0, -10), 17, 17)
        # Specular glass highlight on porthole
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 190))
        p.drawEllipse(QPointF(-6, -16), 5.5, 3.8)

        # 7. STRAPPED REAL DESKTOP WORK ICON RIDING CLEANLY ABOVE THE ROCKET NOSECONE!!
        wobble = math.sin(self.phase_t * (22.0 if is_ignited else 11.0)) * (11.0 if is_ignited else 4.5)
        p.save()
        p.translate(0, -132)
        p.rotate(wobble)
        # Cute red ropes tying the work icon securely to the rocket nosecone!
        p.setPen(QPen(QColor("#F87171"), 3.0, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-18, 22), QPointF(-11, 56))
        p.drawLine(QPointF(18, 22), QPointF(11, 56))
        # Subtle glow aura behind icon so it pops on ANY wallpaper
        icon_glow = QRadialGradient(QPointF(0, 0), 46)
        icon_glow.setColorAt(0.0, QColor(255, 255, 255, 120))
        icon_glow.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(icon_glow)
        p.drawEllipse(QPointF(0, 0), 44, 44)
        # Draw real 64x64 extracted icon!
        p.drawPixmap(-30, -30, 60, 60, self.target_pixmap)
        # Crisp dark-pill label cleanly tucked below icon (zero collision with nosecone!)
        f_lbl = QFont("Microsoft YaHei UI", 9, QFont.Bold)
        p.setFont(f_lbl)
        lbl = self.target_name[:12]
        fm_l = QFontMetrics(f_lbl)
        lw = min(130, fm_l.horizontalAdvance(lbl) + 16)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(15, 23, 42, 195))
        p.drawRoundedRect(QRectF(-lw / 2, 32, lw, 20), 7, 7)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(-lw / 2, 32, lw, 20), Qt.AlignCenter, lbl)
        p.restore()

        # 8. Hilarious panic speech bubble next to the strapped work icon!!
        if self.phase == "COUNTDOWN" and self.phase_t > 0.6 or is_ignited:
            p.save()
            bx = -225 if cx > self.W * 0.5 else 68
            by = -152
            f_bub = QFont("Microsoft YaHei UI", 11, QFont.Bold)
            p.setFont(f_bub)
            fm = QFontMetrics(f_bub)
            tw = fm.horizontalAdvance(self.target_bubble)
            bw = max(140, tw + 26)
            bh = 36
            if cx > self.W * 0.5:
                bx = -bw - 42
            else:
                bx = 42
            bub_rect = QRectF(bx, by, bw, bh)
            p.setPen(QPen(QColor("#FBBF24"), 2.0))
            p.setBrush(QColor(15, 23, 42, 230))
            p.drawRoundedRect(bub_rect, 14, 14)
            p.setPen(QColor("#FEF08A"))
            p.drawText(bub_rect, Qt.AlignCenter, self.target_bubble)
            p.restore()

        p.restore()

    def _draw_gold_coin(self, p: QPainter, x: float, y: float, r: float, phase: float):
        p.save()
        p.translate(x, y)
        sx = max(0.22, abs(math.cos(phase)))
        p.scale(sx, 1.0)
        g = QRadialGradient(QPointF(-r * 0.25, -r * 0.25), r * 1.25)
        g.setColorAt(0.0, QColor("#FEF9C3"))
        g.setColorAt(0.45, QColor("#FACC15"))
        g.setColorAt(1.0, QColor("#CA8A04"))
        p.setPen(QPen(QColor("#854D0E"), 1.6))
        p.setBrush(g)
        p.drawEllipse(QPointF(0, 0), r, r)
        p.setPen(QColor("#92400E"))
        p.setFont(QFont("Microsoft YaHei UI", max(8, int(r * 0.95)), QFont.Bold))
        p.drawText(QRectF(-r, -r, r * 2, r * 2), Qt.AlignCenter, "¥")
        p.restore()

    def paintEvent(self, _ev):
        if self.phase == "IDLE":
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)

        # 1. Soft volumetric smoke clouds
        for x, y, _vx, _vy, r, alpha, _grow, life, max_life in self.smoke:
            u = life / max_life
            a = int(alpha * (1.0 - u) ** 1.4 * 255)
            if a <= 2:
                continue
            sg = QRadialGradient(QPointF(x, y), r)
            sg.setColorAt(0.0, QColor(248, 250, 252, a))
            sg.setColorAt(0.55, QColor(226, 232, 240, int(a * 0.6)))
            sg.setColorAt(1.0, QColor(203, 213, 225, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(sg)
            p.drawEllipse(QPointF(x, y), r, r)

        # 2. Glowing rocket thruster sparks
        for x, y, _vx, _vy, r, col, life, max_life in self.sparks:
            a = int((1.0 - life / max_life) * 255)
            c = QColor(col)
            c.setAlpha(a)
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawEllipse(QPointF(x, y), r, r)

        # 3. Rocket + strapped work icon
        if self.phase in ("COUNTDOWN", "LIFTOFF"):
            self._draw_rocket(p, self.rocket_x, self.rocket_y, is_ignited=(self.phase == "LIFTOFF"))

        # 4. Crisp high-contrast countdown badge right above the rocket (pops on BOTH light & dark wallpapers!)
        if self.phase == "COUNTDOWN":
            rem = max(0.0, self.countdown_total - self.phase_t)
            sec_num = max(1, int(math.ceil(rem)))
            frac = rem - math.floor(rem)
            scale = 1.0 + (1.0 - frac) * 0.22
            p.save()
            p.translate(self.rocket_x, self.rocket_y - 265)
            p.scale(scale, scale)
            # Glowing circular aerospace countdown badge
            bg_c = QRadialGradient(QPointF(0, 0), 54)
            bg_c.setColorAt(0.0, QColor(30, 27, 75, 238))
            bg_c.setColorAt(1.0, QColor(15, 23, 42, 238))
            p.setPen(QPen(QColor("#FBBF24"), 3.5))
            p.setBrush(bg_c)
            p.drawEllipse(QPointF(0, 0), 48, 48)
            p.setFont(QFont("Microsoft YaHei UI", 42, QFont.Black))
            p.setPen(QColor("#FEF08A"))
            p.drawText(QRectF(-50, -50, 100, 100), Qt.AlignCenter, str(sec_num))
            p.restore()

        # 5. Celebratory Confetti + Coin Rain + Neon Off-Work Banner!
        for x, y, _vx, _vy, w, h, rot, _vr, tilt, _vt, col in self.confetti:
            p.save()
            p.translate(x, y)
            p.rotate(rot)
            p.scale(1.0, max(0.2, abs(math.cos(tilt))))
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(-w / 2, -h / 2, w, h), 2, 2)
            p.restore()

        for x, y, _vx, _vy, r, ph in self.rain_coins:
            self._draw_gold_coin(p, x, y, r, ph)

        if self.phase == "CELEBRATE":
            # Elastic pop-in & smooth fade-out banner at upper center
            pop = min(1.0, self.phase_t / 0.35)
            pop_scale = 0.65 + 0.35 * (1.0 - (1.0 - pop) ** 3) + math.sin(pop * math.pi) * 0.08
            fade = 1.0 if self.phase_t < 5.5 else max(0.0, 1.0 - (self.phase_t - 5.5) / 1.0)
            p.save()
            p.setOpacity(fade)
            p.translate(self.W / 2, self.H * 0.24)
            p.scale(pop_scale, pop_scale)

            bw, bh = 540, 134
            rect = QRectF(-bw / 2, -bh / 2, bw, bh)
            bg = QLinearGradient(rect.topLeft(), rect.bottomRight())
            bg.setColorAt(0.0, QColor(15, 23, 42, 232))
            bg.setColorAt(1.0, QColor(30, 27, 75, 232))
            p.setPen(QPen(QColor(251, 191, 36, 220), 2.5))
            p.setBrush(bg)
            p.drawRoundedRect(rect, 26, 26)

            p.setFont(QFont("Microsoft YaHei UI", 30, QFont.Black))
            p.setPen(QColor("#FEF08A"))
            p.drawText(QRectF(-bw / 2, -bh / 2 + 12, bw, 58), Qt.AlignCenter, "🎉 下班啦！！")

            p.setFont(QFont("Microsoft YaHei UI", 14, QFont.Bold))
            p.setPen(QColor("#E2E8F0"))
            sub = f"「{self.target_name}」已发射至外太空 · 今日已赚 {self.earned_text}"
            p.drawText(QRectF(-bw / 2 + 16, -bh / 2 + 74, bw - 32, 42), Qt.AlignCenter, sub)
            p.restore()

        p.end()


# ==============================================================================
# 2. REAL 2D PHYSICS TRANSPARENT GLASS COIN JAR WIDGET (存钱罐)
# ==============================================================================
class GlassCoinJarWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(134, 166)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("点击摇一摇存钱罐")
        self.coins = []    # [x, y, vx, vy, r, phase, settled]
        self.floats = []   # [x, y, text, life, max_life]
        self.jar_shake = 0.0
        # Seed 10 gleaming base coins so the jar immediately looks richly inviting!
        for i in range(10):
            cx = 36 + (i % 5) * 15 + random.uniform(-3, 3)
            cy = 144 - (i // 5) * 14 + random.uniform(-2, 2)
            self.coins.append([cx, cy, 0.0, 0.0, 10.5, random.uniform(0, 3.14), True])

    def drop_coin(self, inc_text: str):
        # Cap stacked coins at 42 (pop oldest bottom coin cleanly so jar stays lush and fast!)
        if len(self.coins) >= 42:
            self.coins.pop(0)
        self.coins.append([
            67.0 + random.uniform(-14, 14),
            12.0,
            random.uniform(-32, 32),
            60.0,
            10.5,
            random.uniform(0, 6.28),
            False,
        ])
        self.floats.append([67.0 + random.uniform(-16, 16), 34.0, inc_text, 0.0, 1.35])

    def shake_jar(self):
        self.jar_shake = 1.0
        for c in self.coins:
            c[2] += random.uniform(-140, 140)
            c[3] = random.uniform(-240, -110)
            c[6] = False

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.shake_jar()
            ev.accept()
        else:
            super().mousePressEvent(ev)

    def step_physics(self, dt: float):
        if self.jar_shake > 0:
            self.jar_shake = max(0.0, self.jar_shake - dt * 2.8)

        # Jar interior bounds: x in [24, 110], floor y = 148
        left_w, right_w, floor_y = 26.0, 108.0, 147.0
        for i, c in enumerate(self.coins):
            if c[6]:
                continue
            c[3] += 860.0 * dt
            c[0] += c[2] * dt
            c[1] += c[3] * dt
            c[5] += 8.0 * dt

            if c[0] < left_w:
                c[0] = left_w
                c[2] = abs(c[2]) * 0.45
            elif c[0] > right_w:
                c[0] = right_w
                c[2] = -abs(c[2]) * 0.45

            if c[1] > floor_y:
                c[1] = floor_y
                if abs(c[3]) > 75:
                    c[3] = -c[3] * 0.36
                    c[2] *= 0.72
                else:
                    c[3] = 0.0
                    c[2] *= 0.65

            # Simple circle-circle coin stacking collision
            for j in range(len(self.coins)):
                if i == j:
                    continue
                o = self.coins[j]
                dx = c[0] - o[0]
                dy = c[1] - o[1]
                dist = math.hypot(dx, dy)
                min_d = (c[4] + o[4]) * 0.84
                if 0.001 < dist < min_d:
                    nx, ny = dx / dist, dy / dist
                    overlap = (min_d - dist) * 0.52
                    c[0] += nx * overlap
                    c[1] += ny * overlap
                    if c[1] > floor_y:
                        c[1] = floor_y
                    if c[3] > 0 and ny < -0.3:
                        c[3] = -c[3] * 0.25 if abs(c[3]) > 90 else 0.0
                        c[2] *= 0.75

            if abs(c[2]) < 6.0 and abs(c[3]) < 6.0 and c[1] > 76:
                c[6] = True

        # Floating "+¥0.xx" popups
        alive_f = []
        for f in self.floats:
            f[3] += dt
            f[1] -= 34.0 * dt
            if f[3] < f[4]:
                alive_f.append(f)
        self.floats = alive_f
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.save()
        if self.jar_shake > 0:
            p.translate(math.sin(self.jar_shake * 28.0) * 4.5 * self.jar_shake, 0)

        # 1. Soft warm golden reflection pool under the glass jar
        base_glow = QRadialGradient(QPointF(67, 154), 56)
        base_glow.setColorAt(0.0, QColor(251, 191, 36, 95))
        base_glow.setColorAt(1.0, QColor(251, 191, 36, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(base_glow)
        p.drawEllipse(QPointF(67, 154), 52, 12)

        # 2. Translucent frosted glass jar back body
        jar_rect = QRectF(14, 34, 106, 126)
        back_g = QLinearGradient(jar_rect.topLeft(), jar_rect.bottomRight())
        back_g.setColorAt(0.0, QColor(30, 41, 59, 170))
        back_g.setColorAt(1.0, QColor(15, 23, 42, 205))
        p.setBrush(back_g)
        p.setPen(QPen(QColor(255, 255, 255, 85), 1.8))
        p.drawRoundedRect(jar_rect, 26, 26)

        # 3. Metallic gold coin-slot lid at top of jar
        lid_rect = QRectF(30, 22, 74, 16)
        lid_g = QLinearGradient(lid_rect.left(), 0, lid_rect.right(), 0)
        lid_g.setColorAt(0.0, QColor("#B45309"))
        lid_g.setColorAt(0.45, QColor("#FDE047"))
        lid_g.setColorAt(1.0, QColor("#92400E"))
        p.setBrush(lid_g)
        p.setPen(QPen(QColor("#FEF08A"), 1.0))
        p.drawRoundedRect(lid_rect, 7, 7)
        # Dark coin slot slit
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(15, 23, 42, 230))
        p.drawRoundedRect(QRectF(50, 27, 34, 5), 2.5, 2.5)

        # 4. Stacked & bouncing 3D gold coins clipped inside glass jar (falling coins visible above lid too!)
        for cx, cy, _vx, _vy, r, ph, settled in self.coins:
            p.save()
            p.translate(cx, cy)
            sx = 1.0 if settled else max(0.32, abs(math.cos(ph)))
            p.scale(sx, 1.0)
            cg = QRadialGradient(QPointF(-r * 0.28, -r * 0.28), r * 1.3)
            cg.setColorAt(0.0, QColor("#FEF9C3"))
            cg.setColorAt(0.45, QColor("#FACC15"))
            cg.setColorAt(1.0, QColor("#CA8A04"))
            p.setPen(QPen(QColor("#854D0E"), 1.3))
            p.setBrush(cg)
            p.drawEllipse(QPointF(0, 0), r, r)
            p.setPen(QColor("#92400E"))
            p.setFont(QFont("Microsoft YaHei UI", 8, QFont.Bold))
            p.drawText(QRectF(-r, -r, r * 2, r * 2), Qt.AlignCenter, "¥")
            p.restore()

        # 5. Front glass curved specular glare highlight (gives unmistakable 3D crystal jar feel!)
        glare = QLinearGradient(20, 44, 52, 148)
        glare.setColorAt(0.0, QColor(255, 255, 255, 78))
        glare.setColorAt(0.55, QColor(255, 255, 255, 16))
        glare.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glare)
        p.drawRoundedRect(QRectF(21, 44, 18, 102), 9, 9)

        # Crisp front glass rim
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 115), 1.5))
        p.drawRoundedRect(jar_rect, 26, 26)

        # 6. Floating "+¥0.xx" gold earning pill popups (clearly visible inside glass above coins!)
        p.setFont(QFont("Microsoft YaHei UI", 9, QFont.Bold))
        for fx, fy, txt, life, max_life in self.floats:
            a = int((1.0 - life / max_life) * 255)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(15, 23, 42, int(a * 0.78)))
            p.drawRoundedRect(QRectF(fx - 28, fy - 9, 56, 18), 7, 7)
            p.setPen(QColor(254, 240, 138, a))
            p.drawText(QRectF(fx - 28, fy - 9, 56, 18), Qt.AlignCenter, txt)

        p.restore()
        p.end()


# ==============================================================================
# 3. SLEEK DARK SETTINGS DIALOG
# ==============================================================================
class SettingsDialog(QDialog):
    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("下班火箭设置")
        self.setFixedWidth(340)
        self.setStyleSheet("""
            QDialog { background: #0F172A; color: #F8FAFC; font-family: "Microsoft YaHei UI"; }
            QLabel { color: #CBD5E1; font-size: 13px; }
            QDoubleSpinBox, QSpinBox, QTimeEdit {
                background: #1E293B; color: #F8FAFC; border: 1px solid #334155;
                border-radius: 6px; padding: 5px 8px; font-size: 13px;
            }
            QCheckBox { color: #F8FAFC; font-size: 13px; }
            QPushButton {
                background: #F97316; color: white; border: none; border-radius: 8px;
                padding: 8px 18px; font-weight: bold; font-size: 13px;
            }
            QPushButton:hover { background: #EA580C; }
        """)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(10)

        self.sp_salary = QDoubleSpinBox()
        self.sp_salary.setRange(1000, 999999)
        self.sp_salary.setSingleStep(500)
        self.sp_salary.setPrefix("¥ ")
        self.sp_salary.setValue(float(cfg.get("monthly_salary", 15000)))
        form.addRow("月薪：", self.sp_salary)

        self.sp_days = QDoubleSpinBox()
        self.sp_days.setRange(1, 31)
        self.sp_days.setDecimals(2)
        self.sp_days.setValue(float(cfg.get("work_days", 21.75)))
        form.addRow("月计薪天数：", self.sp_days)

        sh, sm = map(int, cfg.get("start_time", "09:00").split(":"))
        eh, em = map(int, cfg.get("end_time", "18:00").split(":"))
        self.tm_start = QTimeEdit(QTime(sh, sm))
        self.tm_start.setDisplayFormat("HH:mm")
        self.tm_end = QTimeEdit(QTime(eh, em))
        self.tm_end.setDisplayFormat("HH:mm")
        form.addRow("上班时间：", self.tm_start)
        form.addRow("下班时间：", self.tm_end)

        self.sp_demo = QSpinBox()
        self.sp_demo.setRange(3, 15)
        self.sp_demo.setSuffix(" 秒")
        self.sp_demo.setValue(int(cfg.get("demo_countdown", 5)))
        form.addRow("试射倒计时：", self.sp_demo)

        self.chk_sound = QCheckBox("开启金币叮当 & 火箭发射音效")
        self.chk_sound.setChecked(bool(cfg.get("sound_enabled", True)))
        form.addRow("", self.chk_sound)

        layout.addLayout(form)
        btn_row = QHBoxLayout()
        btn_ok = QPushButton("保存配置")
        btn_ok.clicked.connect(self.accept)
        btn_row.addStretch()
        btn_row.addWidget(btn_ok)
        layout.addLayout(btn_row)

    def values(self) -> dict:
        return {
            "monthly_salary": self.sp_salary.value(),
            "work_days": self.sp_days.value(),
            "start_time": self.tm_start.time().toString("HH:mm"),
            "end_time": self.tm_end.time().toString("HH:mm"),
            "demo_countdown": self.sp_demo.value(),
            "sound_enabled": self.chk_sound.isChecked(),
        }


# ==============================================================================
# 4. MAIN FLOATING TASKBAR DOCK (GLASS COIN JAR + LAUNCH CONSOLE)
# ==============================================================================
class OffWorkDock(QWidget):
    def __init__(self):
        super().__init__()
        self.cfg = load_config()
        self.icon_ctrl = DesktopIconController()
        self.icon_provider = QFileIconProvider()
        self.overlay = LaunchOverlay(self.icon_ctrl)
        self.overlay.launch_finished.connect(self._on_launch_finished)

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(468, 182)

        self._drag_pos = None
        self._launched_today = False
        self._last_coin_sec = -1
        self._icon_entries = []  # [{label, name, pixmap, lv_idx, xy}]
        self._build_ui()
        self._populate_targets()

        # Dock neatly above bottom-right Windows taskbar!
        avail = QApplication.primaryScreen().availableGeometry()
        self.move(avail.right() - self.width() - 20, avail.bottom() - self.height() - 12)

        self._last_t = time.perf_counter()
        self.phys_timer = QTimer(self)
        self.phys_timer.timeout.connect(self._tick)
        self.phys_timer.start(16)  # 60 FPS coin physics + Esc global poll!

    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(10)

        # Left: Real Physics Glass Coin Jar
        self.jar = GlassCoinJarWidget(self)
        root.addWidget(self.jar)

        # Right: Frosted Dark Launch Console
        panel = QWidget(self)
        panel.setObjectName("console")
        panel.setStyleSheet("""
            QWidget#console {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 rgba(15, 23, 42, 232), stop:1 rgba(30, 27, 68, 232));
                border: 1.5px solid rgba(251, 191, 36, 95);
                border-radius: 20px;
            }
            QLabel { color: #F8FAFC; font-family: "Microsoft YaHei UI"; background: transparent; }
            QPushButton.iconBtn {
                background: rgba(255, 255, 255, 20); color: #CBD5E1; border: none;
                border-radius: 11px; font-size: 12px; min-width: 22px; max-width: 22px; min-height: 22px; max-height: 22px;
            }
            QPushButton.iconBtn:hover { background: rgba(255, 255, 255, 45); color: #FFFFFF; }
            QComboBox {
                background: rgba(30, 41, 59, 210); color: #E2E8F0;
                border: 1px solid rgba(148, 163, 184, 80); border-radius: 9px;
                padding: 3px 8px; font-size: 11px; font-family: "Microsoft YaHei UI";
            }
            QComboBox::drop-down { border: none; width: 18px; }
            QComboBox QAbstractItemView {
                background: #0F172A; color: #F8FAFC; selection-background-color: #F97316;
                border: 1px solid #334155;
            }
        """)
        v = QVBoxLayout(panel)
        v.setContentsMargins(14, 10, 12, 10)
        v.setSpacing(5)

        # Row 1: Title + tiny action icons
        top = QHBoxLayout()
        top.setSpacing(5)
        lbl_t = QLabel("🚀 下班火箭发射台")
        lbl_t.setStyleSheet("font-size: 12px; font-weight: bold; color: #FDE68A;")
        top.addWidget(lbl_t)
        top.addStretch()

        self.btn_sound = QPushButton("🔊" if self.cfg["sound_enabled"] else "🔇")
        self.btn_sound.setProperty("class", "iconBtn")
        self.btn_sound.setToolTip("开关音效")
        self.btn_sound.clicked.connect(self._toggle_sound)
        top.addWidget(self.btn_sound)

        self.btn_restore = QPushButton("↩")
        self.btn_restore.setProperty("class", "iconBtn")
        self.btn_restore.setToolTip("恢复桌面图标 (Esc)")
        self.btn_restore.clicked.connect(self.restore_icons)
        top.addWidget(self.btn_restore)

        btn_cfg = QPushButton("⚙")
        btn_cfg.setProperty("class", "iconBtn")
        btn_cfg.setToolTip("薪资与下班时间设置")
        btn_cfg.clicked.connect(self._open_settings)
        top.addWidget(btn_cfg)

        btn_quit = QPushButton("✕")
        btn_quit.setProperty("class", "iconBtn")
        btn_quit.setToolTip("安全恢复桌面并退出")
        btn_quit.clicked.connect(self._safe_quit)
        top.addWidget(btn_quit)
        v.addLayout(top)

        # Row 2: Live Earned Salary Hero Display
        money_row = QHBoxLayout()
        money_row.setSpacing(6)
        lbl_m = QLabel("今日已赚")
        lbl_m.setStyleSheet("font-size: 11px; color: #94A3B8; padding-top: 6px;")
        self.lbl_earned = QLabel("¥ 0.00")
        self.lbl_earned.setStyleSheet("font-size: 26px; font-weight: 900; color: #FACC15;")
        money_row.addWidget(lbl_m)
        money_row.addWidget(self.lbl_earned)
        money_row.addStretch()
        v.addLayout(money_row)

        # Row 3: Live Countdown & Progress Bar
        cd_row = QHBoxLayout()
        self.lbl_cd = QLabel("距离下班  00:00:00")
        self.lbl_cd.setStyleSheet("font-size: 11px; color: #CBD5E1; font-weight: bold;")
        self.lbl_pct = QLabel("0%")
        self.lbl_pct.setStyleSheet("font-size: 11px; color: #38BDF8; font-weight: bold;")
        cd_row.addWidget(self.lbl_cd)
        cd_row.addStretch()
        cd_row.addWidget(self.lbl_pct)
        v.addLayout(cd_row)

        self.prog_bar = QWidget()
        self.prog_bar.setFixedHeight(6)
        self._prog_val = 0.0
        self.prog_bar.paintEvent = self._paint_progress
        v.addWidget(self.prog_bar)

        # Row 4: Target Icon Selector + 5-Second Viral Demo Launch Button!
        act_row = QHBoxLayout()
        act_row.setSpacing(7)
        self.cmb_target = QComboBox()
        self.cmb_target.setFixedHeight(30)
        self.cmb_target.setMinimumWidth(134)
        self.cmb_target.currentIndexChanged.connect(self._on_target_changed)
        act_row.addWidget(self.cmb_target, 1)

        self.btn_launch = QPushButton(f"🚀 {self.cfg['demo_countdown']}秒试射")
        self.btn_launch.setFixedHeight(30)
        self.btn_launch.setCursor(Qt.PointingHandCursor)
        self.btn_launch.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F97316, stop:1 #EC4899);
                color: #FFFFFF; border: none; border-radius: 10px;
                padding: 0 12px; font-size: 12px; font-weight: bold; font-family: "Microsoft YaHei UI";
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #FB923C, stop:1 #F472B6);
            }
        """)
        self.btn_launch.clicked.connect(self.trigger_demo_launch)
        act_row.addWidget(self.btn_launch)
        v.addLayout(act_row)

        # Row 5: Micro hint
        self.lbl_hint = QLabel("点存钱罐摇金币 · Esc 秒还原桌面图标")
        self.lbl_hint.setStyleSheet("font-size: 10px; color: rgba(148, 163, 184, 175);")
        v.addWidget(self.lbl_hint)

        root.addWidget(panel, 1)

    def _paint_progress(self, _ev):
        p = QPainter(self.prog_bar)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.prog_bar.width(), self.prog_bar.height()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(51, 65, 85, 190))
        p.drawRoundedRect(0, 0, w, h, 3, 3)
        fw = max(6, int(w * self._prog_val))
        g = QLinearGradient(0, 0, w, 0)
        g.setColorAt(0.0, QColor("#38BDF8"))
        g.setColorAt(0.55, QColor("#C084FC"))
        g.setColorAt(1.0, QColor("#FACC15"))
        p.setBrush(g)
        p.drawRoundedRect(0, 0, fw, h, 3, 3)
        p.end()

    def _populate_targets(self):
        self._icon_entries.clear()
        self.cmb_target.blockSignals(True)
        self.cmb_target.clear()

        # 1. Real Windows Desktop Icons first (prioritizing work apps like WeChat/DingTalk/WPS/Feishu!)
        priority_keys = ("微信", "wechat", "钉钉", "ding", "企微", "飞书", "wps", "word", "excel", "ppt", "剪映")
        real_icons = self.icon_ctrl.refresh()

        def prio(ic):
            low = ic["name"].lower()
            for idx, k in enumerate(priority_keys):
                if k in low:
                    return (0, idx, low)
            return (1, 99, low)

        real_icons_sorted = sorted(real_icons, key=prio)
        for ic in real_icons_sorted[:24]:
            pm = None
            if ic.get("file_path") and Path(ic["file_path"]).exists():
                qic = self.icon_provider.icon(QFileInfo(ic["file_path"]))
                if not qic.isNull():
                    pm = qic.pixmap(QSize(64, 64))
            if pm is None or pm.isNull():
                pm = make_preset_pixmap({"color": "#3B82F6", "symbol": ic["name"][:1] or "文"}, 64)
            tag = "桌面" if ic.get("real_lv") else "文件"
            entry = {
                "label": f"[{tag}] {ic['name'][:10]}",
                "name": ic["name"],
                "pixmap": pm,
                "lv_idx": ic["index"],
                "xy": (ic["x"], ic["y"]),
            }
            self._icon_entries.append(entry)
            self.cmb_target.addItem(QIcon(pm), entry["label"])

        # 2. Built-in hilarious comedy presets (guaranteed crisp look even on clean desktops!)
        for pr in COMEDY_PRESETS:
            pm = make_preset_pixmap(pr, 64)
            entry = {
                "label": f"[梗] {pr['name']}",
                "name": pr["name"],
                "pixmap": pm,
                "lv_idx": -1,
                "xy": (0, 0),
            }
            self._icon_entries.append(entry)
            self.cmb_target.addItem(QIcon(pm), entry["label"])

        # Restore saved selection or default to first comedy/work icon
        saved = self.cfg.get("selected_target", "")
        sel_idx = 0
        for i, e in enumerate(self._icon_entries):
            if saved and e["name"] == saved:
                sel_idx = i
                break
        self.cmb_target.setCurrentIndex(sel_idx)
        self.cmb_target.blockSignals(False)

    def _on_target_changed(self, idx: int):
        if 0 <= idx < len(self._icon_entries):
            self.cfg["selected_target"] = self._icon_entries[idx]["name"]
            save_config(self.cfg)

    def _calc_work_stats(self) -> tuple[float, float, int, float]:
        """Return (earned_today, per_sec_rate, remain_seconds, progress_0_to_1)."""
        now = datetime.now()
        sh, sm = map(int, self.cfg["start_time"].split(":"))
        eh, em = map(int, self.cfg["end_time"].split(":"))
        start_dt = now.replace(hour=sh, minute=sm, second=0, microsecond=0)
        end_dt = now.replace(hour=eh, minute=em, second=0, microsecond=0)
        if end_dt <= start_dt:
            end_dt = start_dt.replace(hour=min(23, sh + 9))
        total_sec = max(60.0, (end_dt - start_dt).total_seconds())
        daily_pay = float(self.cfg["monthly_salary"]) / max(1.0, float(self.cfg["work_days"]))
        per_sec = daily_pay / total_sec

        elapsed = (now - start_dt).total_seconds()
        if elapsed < 0:
            return 0.0, per_sec, int(total_sec), 0.0
        if elapsed >= total_sec:
            return daily_pay, per_sec, 0, 1.0
        return elapsed * per_sec, per_sec, int(total_sec - elapsed), elapsed / total_sec

    def _tick(self):
        now_perf = time.perf_counter()
        dt = min(0.05, max(0.004, now_perf - self._last_t))
        self._last_t = now_perf

        # Global Esc hotkey check (works even when focus is on another window!)
        if ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000:
            if self.overlay.phase != "IDLE" or self.icon_ctrl.saved_positions:
                self.restore_icons()

        self.jar.step_physics(dt)

        earned, per_sec, rem_sec, prog = self._calc_work_stats()
        self.lbl_earned.setText(f"¥ {earned:,.2f}")
        self._prog_val = prog
        self.prog_bar.update()
        self.lbl_pct.setText(f"{int(prog * 100)}%")

        if rem_sec > 0:
            hh, rem = divmod(rem_sec, 3600)
            mm, ss = divmod(rem, 60)
            self.lbl_cd.setText(f"距离下班  {hh:02d}:{mm:02d}:{ss:02d}")
        else:
            self.lbl_cd.setText("🎉 已到下班时间！")

        # Drop a gleaming physics gold coin every second!
        cur_sec = int(time.time())
        if cur_sec != self._last_coin_sec:
            self._last_coin_sec = cur_sec
            inc_display = max(0.01, per_sec)
            self.jar.drop_coin(f"+¥{inc_display:.2f}")
            if self.overlay.phase == "IDLE":
                play_sfx("coin_clink", self.cfg["sound_enabled"])

            # Auto-trigger real launch when real off-work countdown hits 10 seconds!
            if rem_sec == 10 and not self._launched_today and self.overlay.phase == "IDLE":
                self._launched_today = True
                self.trigger_demo_launch(countdown_override=10)

    def trigger_demo_launch(self, countdown_override: int | None = None):
        if self.overlay.phase != "IDLE":
            return
        idx = self.cmb_target.currentIndex()
        entry = self._icon_entries[idx] if 0 <= idx < len(self._icon_entries) else {
            "name": "钉钉",
            "pixmap": make_preset_pixmap(COMEDY_PRESETS[0], 64),
            "lv_idx": -1,
            "xy": (0, 0),
        }
        earned, _ps, _rem, _prog = self._calc_work_stats()
        # Display at least a satisfying daily figure if testing outside work hours
        daily_pay = float(self.cfg["monthly_salary"]) / max(1.0, float(self.cfg["work_days"]))
        show_earned = earned if earned > 10 else daily_pay
        cd = int(countdown_override if countdown_override is not None else self.cfg.get("demo_countdown", 5))
        anchor_x = float(self.x() + self.width() * 0.52)
        if entry["lv_idx"] >= 0 and entry["xy"][0] > 40:
            # Launch rocket nicely in clear view near the dock (still moves real icon!)
            pass

        self.jar.shake_jar()
        self.lbl_hint.setText(f"🔥 正在发射「{entry['name']}」… 按 Esc 可随时中止复原")
        self.overlay.start_sequence(
            countdown_sec=cd,
            anchor_x=anchor_x,
            target_name=entry["name"],
            target_pixmap=entry["pixmap"],
            lv_idx=entry["lv_idx"],
            orig_xy=entry["xy"],
            earned_text=f"¥{show_earned:,.2f}",
            sound_enabled=bool(self.cfg["sound_enabled"]),
        )

    def _on_launch_finished(self, moved_real: bool):
        if moved_real:
            self.lbl_hint.setText("✅ 图标已送上太空！点 ↩ 或按 Esc 秒恢复桌面")
        else:
            self.lbl_hint.setText("🎉 下班发射完成！再点试射可重玩 · Esc 复原")

    def restore_icons(self):
        self.overlay.abort_and_hide()
        self.icon_ctrl.restore_all()
        self.lbl_hint.setText("✅ 桌面图标已 100% 恢复原位！")

    def _toggle_sound(self):
        self.cfg["sound_enabled"] = not self.cfg["sound_enabled"]
        self.btn_sound.setText("🔊" if self.cfg["sound_enabled"] else "🔇")
        save_config(self.cfg)

    def _open_settings(self):
        dlg = SettingsDialog(self.cfg, self)
        if dlg.exec() == QDialog.Accepted:
            self.cfg.update(dlg.values())
            save_config(self.cfg)
            self.btn_sound.setText("🔊" if self.cfg["sound_enabled"] else "🔇")
            self.btn_launch.setText(f"🚀 {self.cfg['demo_countdown']}秒试射")

    def _safe_quit(self):
        self.restore_icons()
        QApplication.quit()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self._drag_pos = ev.globalPosition().toPoint() - self.frameGeometry().topLeft()
            ev.accept()

    def mouseMoveEvent(self, ev):
        if self._drag_pos is not None and (ev.buttons() & Qt.LeftButton):
            self.move(ev.globalPosition().toPoint() - self._drag_pos)
            ev.accept()

    def mouseReleaseEvent(self, _ev):
        self._drag_pos = None


# ==============================================================================
# 5. VISUAL QA SELF-CHECK MODE (--verify-shots)
# ==============================================================================
def run_visual_qa():
    qa_dir = DATA_DIR / "qa_shots"
    qa_dir.mkdir(exist_ok=True)
    app = QApplication(sys.argv)
    dock = OffWorkDock()
    dock.cfg["sound_enabled"] = False
    # Populate a few extra falling coins + "+¥0.18" popup so QA shot shows rich active jar!
    dock.jar.drop_coin("+¥0.18")
    for _ in range(18):
        dock.jar.step_physics(0.016)
    dock.lbl_earned.setText("¥ 318.45")
    dock.lbl_cd.setText("距离下班  00:12:08")
    dock._prog_val = 0.86
    dock.lbl_pct.setText("86%")
    dock.show()
    app.processEvents()
    dock.grab().save(str(qa_dir / "01_dock_widget.png"))

    # Capture countdown + rocket liftoff + celebration overlay cleanly on a dark desktop backdrop!
    ov = dock.overlay
    ov.sound_enabled = False
    preset = COMEDY_PRESETS[0]  # 钉钉
    ov.start_sequence(
        countdown_sec=5,
        anchor_x=ov.W * 0.5,
        target_name=preset["name"],
        target_pixmap=make_preset_pixmap(preset, 64),
        lv_idx=-1,
        orig_xy=(0, 0),
        earned_text="¥388.60",
        sound_enabled=False,
    )
    # Step to T-2.2s (Countdown with glowing "3" + panicked DingTalk tied to rocket!)
    for _ in range(175):
        ov._tick()
        time.sleep(0.001)
    ov.grab().save(str(qa_dir / "02_countdown_rocket.png"))

    # Step to Liftoff flame roaring upward!
    ov.phase = "LIFTOFF"
    ov.phase_t = 0.0
    ov.rocket_y = ov.H * 0.62
    ov.rocket_vy = 260.0
    for _ in range(24):
        ov._tick()
        time.sleep(0.001)
    ov.grab().save(str(qa_dir / "03_liftoff_flame.png"))

    # Step to Celebration confetti + neon banner!
    ov.phase = "CELEBRATE"
    ov.phase_t = 0.45
    ov._spawn_celebration_burst()
    for _ in range(36):
        ov._tick()
        time.sleep(0.001)
    ov.grab().save(str(qa_dir / "04_celebration_banner.png"))

    print("QA SHOTS SAVED:", sorted(p.name for p in qa_dir.glob("*.png")))
    dock._safe_quit()


if __name__ == "__main__":
    if "--verify-shots" in sys.argv:
        run_visual_qa()
    else:
        app = QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(False)
        dock = OffWorkDock()
        dock.show()
        sys.exit(app.exec())
