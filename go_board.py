# Go tahtasi widget'i - QPainter ile cizilir
# game_screen.ui icinde promoted widget olarak kullanilir

from PyQt5.QtWidgets import QWidget, QSizePolicy
from PyQt5.QtCore import Qt, pyqtSignal, QPointF, QRectF, QSize
from PyQt5.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont,
    QRadialGradient, QLinearGradient,
)

EMPTY = 0
BLACK = 1
WHITE = 2

STAR_POINTS = {
    9:  [(2, 2), (6, 2), (4, 4), (2, 6), (6, 6)],
    13: [(3, 3), (9, 3), (6, 6), (3, 9), (9, 9)],
    19: [(3, 3), (9, 3), (15, 3), (3, 9), (9, 9), (15, 9),
         (3, 15), (9, 15), (15, 15)],
}

COL_LABELS = [c for c in 'ABCDEFGHJKLMNOPQRST']   # I atlandı

C_BOARD_BG   = QColor(0xDC, 0xB1, 0x67)
C_BOARD_DARK = QColor(0xB8, 0x8A, 0x4A)
C_LINE       = QColor(0x2A, 0x1A, 0x00)
C_KO         = QColor(0xFF, 0x40, 0x40, 180)


class GoBoard(QWidget):
    move_made = pyqtSignal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.board     = []
        self.size      = 19
        self.my_color  = BLACK
        self.active    = False
        self.hover_pos = None
        self.ko_point  = None
        self.last_move = None
        self.setMouseTracking(True)
        self.setMinimumSize(400, 400)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    # Metrik hesaplari
    def _metrics(self):
        w, h = self.width(), self.height()
        margin = min(w, h) * 0.06 + 20
        board_px = min(w, h) - 2 * margin
        cell = board_px / (self.size - 1)
        ox = (w - board_px) / 2
        oy = (h - board_px) / 2
        return ox, oy, cell

    def _to_pixel(self, gx, gy):
        ox, oy, cell = self._metrics()
        return ox + gx * cell, oy + gy * cell

    def _to_grid(self, px, py):
        ox, oy, cell = self._metrics()
        if cell == 0:
            return -1, -1
        gx = round((px - ox) / cell)
        gy = round((py - oy) / cell)
        if 0 <= gx < self.size and 0 <= gy < self.size:
            dist = ((px - (ox + gx * cell))**2 + (py - (oy + gy * cell))**2)**0.5
            if dist < cell * 0.45:
                return gx, gy
        return -1, -1

    # Boyama
    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        ox, oy, cell = self._metrics()
        board_px = cell * (self.size - 1)

        # Zemin
        grad = QLinearGradient(ox, oy, ox + board_px, oy + board_px)
        grad.setColorAt(0, C_BOARD_BG)
        grad.setColorAt(1, C_BOARD_DARK)
        p.fillRect(
            int(ox - cell * 0.5), int(oy - cell * 0.5),
            int(board_px + cell),  int(board_px + cell),
            QBrush(grad),
        )

        # Koordinat etiketleri
        p.setFont(QFont("Segoe UI", max(7, int(cell * 0.25))))
        p.setPen(C_LINE)
        for i in range(self.size):
            px, _ = self._to_pixel(i, 0)
            _, py = self._to_pixel(0, i)
            if i < len(COL_LABELS):
                p.drawText(QRectF(px - 15, oy - cell * 0.48 - 18, 30, 18),
                           Qt.AlignCenter, COL_LABELS[i])
            p.drawText(QRectF(ox - cell * 0.48 - 26, py - 10, 24, 20),
                       Qt.AlignRight | Qt.AlignVCenter, str(self.size - i))

        # Izgara
        pen = QPen(C_LINE, max(1, cell * 0.02))
        p.setPen(pen)
        for i in range(self.size):
            x0, y0 = self._to_pixel(0, i)
            x1, _  = self._to_pixel(self.size - 1, i)
            p.drawLine(int(x0), int(y0), int(x1), int(y0))
            x0, y0 = self._to_pixel(i, 0)
            _, y1  = self._to_pixel(i, self.size - 1)
            p.drawLine(int(x0), int(y0), int(x0), int(y1))

        # Yıldız noktaları
        sr = max(3, cell * 0.12)
        p.setBrush(QBrush(C_LINE))
        p.setPen(Qt.NoPen)
        for sx, sy in STAR_POINTS.get(self.size, []):
            px, py = self._to_pixel(sx, sy)
            p.drawEllipse(QPointF(px, py), sr, sr)

        # Ko noktası
        if self.ko_point:
            kx, ky = self.ko_point
            px, py = self._to_pixel(kx, ky)
            p.setBrush(QBrush(C_KO))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(px, py), cell * 0.3, cell * 0.3)

        # Taşlar
        stone_r = cell * 0.46
        if self.board:
            for gy in range(self.size):
                for gx in range(self.size):
                    val = self.board[gy][gx]
                    if val != EMPTY:
                        px, py = self._to_pixel(gx, gy)
                        self._draw_stone(p, px, py, stone_r, val)
                        if self.last_move == (gx, gy):
                            mc = QColor(255, 100, 100) if val == BLACK else QColor(80, 80, 80)
                            p.setPen(QPen(mc, max(1.5, stone_r * 0.12)))
                            p.setBrush(Qt.NoBrush)
                            p.drawEllipse(QPointF(px, py), stone_r * 0.35, stone_r * 0.35)

        # Hover
        if self.hover_pos and self.active:
            hx, hy = self.hover_pos
            if self.board and self.board[hy][hx] == EMPTY:
                px, py = self._to_pixel(hx, hy)
                hc = QColor(0, 0, 0, 120) if self.my_color == BLACK else QColor(255, 255, 255, 120)
                p.setBrush(QBrush(hc))
                p.setPen(Qt.NoPen)
                p.drawEllipse(QPointF(px, py), stone_r, stone_r)

    def _draw_stone(self, p, px, py, r, color):
        p.setPen(Qt.NoPen)
        # Gölge
        sh = QRadialGradient(px + r * 0.15, py + r * 0.15, r)
        sh.setColorAt(0, QColor(0, 0, 0, 70))
        sh.setColorAt(1, QColor(0, 0, 0, 0))
        p.setBrush(QBrush(sh))
        p.drawEllipse(QPointF(px + r * 0.1, py + r * 0.1), r * 1.05, r * 1.05)

        # Taş gövdesi
        sg = QRadialGradient(px - r * 0.3, py - r * 0.3, r * 1.2)
        if color == BLACK:
            sg.setColorAt(0, QColor(80, 80, 80))
            sg.setColorAt(0.4, QColor(30, 30, 30))
            sg.setColorAt(1, QColor(5, 5, 5))
        else:
            sg.setColorAt(0, QColor(255, 255, 255))
            sg.setColorAt(0.5, QColor(230, 230, 225))
            sg.setColorAt(1, QColor(180, 180, 175))
        p.setBrush(QBrush(sg))
        p.drawEllipse(QPointF(px, py), r, r)

        # Parlaklık
        hl = QRadialGradient(px - r * 0.3, py - r * 0.35, r * 0.6)
        hl.setColorAt(0, QColor(255, 255, 255, 130 if color == BLACK else 200))
        hl.setColorAt(1, QColor(255, 255, 255, 0))
        p.setBrush(QBrush(hl))
        p.drawEllipse(QPointF(px - r * 0.15, py - r * 0.2), r * 0.5, r * 0.4)

    # Mouse olaylari
    def mouseMoveEvent(self, event):
        gx, gy = self._to_grid(event.x(), event.y())
        new_pos = (gx, gy) if gx >= 0 else None
        if new_pos != self.hover_pos:
            self.hover_pos = new_pos
            self.update()

    def leaveEvent(self, _event):
        self.hover_pos = None
        self.update()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or not self.active:
            return
        gx, gy = self._to_grid(event.x(), event.y())
        if gx >= 0:
            self.move_made.emit(gx, gy)

    def sizeHint(self):
        return QSize(600, 600)
