import sys
import os

# Qt plugin yolu sorununu otomatik cozelim
def _fix_qt_plugin_path():
    try:
        import PyQt5
        base = os.path.dirname(PyQt5.__file__)
        plugin_path = os.path.join(base, "Qt5", "plugins", "platforms")
        if os.path.exists(plugin_path):
            os.environ.setdefault("QT_QPA_PLATFORM_PLUGIN_PATH", plugin_path)
    except Exception:
        pass

_fix_qt_plugin_path()

import socket
import json
import struct
import threading

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QStackedWidget, QMessageBox,
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, pyqtSlot, QTimer
from PyQt5 import uic

from go_board import GoBoard  # game_screen.ui icindeki promoted widget icin

BLACK = 1
WHITE = 2
DEFAULT_PORT = 5555

UI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")


def ui_path(name):
    return os.path.join(UI_DIR, name)


GLOBAL_STYLE = """
QWidget {
    background-color: #1A1A2E;
    color: #E0E0E0;
    font-family: 'Segoe UI', Arial, sans-serif;
}
QLabel { background: transparent; }
QLineEdit {
    background: #0F3460;
    border: 2px solid #E94560;
    border-radius: 8px;
    padding: 8px 12px;
    color: #E0E0E0;
    font-size: 14px;
}
QLineEdit:focus { border-color: #FF6B80; }
QScrollBar:vertical {
    background: #0F3460; width: 8px; border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #E94560; border-radius: 4px; min-height: 20px;
}
"""


# Sunucudan gelen mesajlari okuyan thread
class NetworkWorker(QThread):
    message_received = pyqtSignal(dict)
    connected        = pyqtSignal()
    disconnected     = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.sock     = None
        self._running = False

    def connect_to_server(self, host, port):
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.settimeout(10)
            self.sock.connect((host, port))
            self.sock.settimeout(None)
            self._running = True
            self.connected.emit()
            return True, ""
        except socket.timeout:
            return False, "Bağlantı zaman aşımına uğradı"
        except ConnectionRefusedError:
            return False, "Bağlantı reddedildi — sunucu çalışıyor mu?"
        except OSError as e:
            return False, str(e)

    def run(self):
        while self._running and self.sock:
            msg = self._recv_msg()
            if msg is None:
                if self._running:
                    self.disconnected.emit("Sunucu bağlantısı kesildi")
                break
            self.message_received.emit(msg)

    def send(self, data):
        if not self.sock:
            return False
        try:
            raw = json.dumps(data).encode("utf-8")
            self.sock.sendall(struct.pack(">I", len(raw)) + raw)
            return True
        except Exception:
            return False

    def _recv_msg(self):
        raw_len = self._recv_all(4)
        if not raw_len:
            return None
        msg_len = struct.unpack(">I", raw_len)[0]
        if msg_len > 1_000_000:
            return None
        raw = self._recv_all(msg_len)
        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return None

    def _recv_all(self, n):
        data = b""
        while len(data) < n:
            try:
                chunk = self.sock.recv(n - len(data))
                if not chunk:
                    return None
                data += chunk
            except Exception:
                return None
        return data

    def disconnect(self):
        self._running = False
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None


class StartScreen(QWidget):
    connect_requested = pyqtSignal(str, int, str, int)

    def __init__(self):
        super().__init__()
        uic.loadUi(ui_path("start_screen.ui"), self)
        self.connect_btn.clicked.connect(self._on_connect)

    def _on_connect(self):
        host      = self.ip_edit.text().strip()
        port_text = self.port_edit.text().strip()
        name      = self.name_edit.text().strip()

        if not host:
            self.status_lbl.setText("Lütfen sunucu IP adresini girin.")
            return
        if not name:
            self.status_lbl.setText("Lütfen bir oyuncu adı girin.")
            return
        try:
            port = int(port_text)
            if not (1 <= port <= 65535):
                raise ValueError
        except ValueError:
            self.status_lbl.setText("Geçerli bir port numarası girin (1–65535).")
            return

        size = 19
        if self.rb_9.isChecked():
            size = 9
        elif self.rb_13.isChecked():
            size = 13

        self.connect_btn.setEnabled(False)
        self.status_lbl.setText("Bağlanılıyor...")
        self.connect_requested.emit(host, port, name, size)

    @pyqtSlot(str)
    def show_error(self, msg):
        self.status_lbl.setText(msg)
        self.connect_btn.setEnabled(True)

    def reset(self):
        self.connect_btn.setEnabled(True)
        self.status_lbl.setText("")


class WaitingScreen(QWidget):
    cancel_requested = pyqtSignal()

    def __init__(self):
        super().__init__()
        uic.loadUi(ui_path("waiting_screen.ui"), self)
        self.cancel_btn.clicked.connect(self.cancel_requested.emit)

        self._dot_count = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(500)

    def set_info(self, name, color, board_size=None):
        color_name = "Siyah ♟" if color == BLACK else "Beyaz ○"
        size_part = f"  ·  Tahta: {board_size}×{board_size}" if board_size else ""
        self.info_lbl.setText(f"Hoş geldiniz {name}  ·  Renginiz: {color_name}{size_part}")

    def _animate(self):
        self._dot_count = (self._dot_count + 1) % 4
        self.dots_lbl.setText("•" * self._dot_count + "○" * (3 - self._dot_count))


class GameScreen(QWidget):
    pass_requested   = pyqtSignal()
    resign_requested = pyqtSignal()
    move_made        = pyqtSignal(int, int)
    chat_sent        = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        uic.loadUi(ui_path("game_screen.ui"), self)
        self._board_size = 19

        # board_widget, uic tarafından GoBoard olarak yüklendi
        self.board_widget.move_made.connect(self.move_made)
        self.pass_btn.clicked.connect(self.pass_requested.emit)
        self.resign_btn.clicked.connect(self._confirm_resign)
        self.send_btn.clicked.connect(self._send_chat)
        self.chat_input.returnPressed.connect(self._send_chat)

    def set_board_size(self, size):
        self._board_size = size

    def _confirm_resign(self):
        reply = QMessageBox.question(
            self, "Teslim Ol",
            "Gerçekten teslim olmak istiyor musunuz?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.resign_requested.emit()

    def _send_chat(self):
        text = self.chat_input.text().strip()
        if text:
            self.chat_sent.emit(text)
            self.chat_input.clear()

    def load_state(self, state, my_color, my_name, opp_name):
        board          = state.get("board", [])
        size           = state.get("size", 19)
        ko_point       = state.get("ko_point")
        last_move      = state.get("last_move")
        current_player = state.get("current_player", BLACK)
        captures       = state.get("captures", {})
        move_count     = state.get("move_count", 0)
        is_my_turn     = (current_player == my_color) and not state.get("game_over", False)

        # Tahtayı güncelle
        bw = self.board_widget
        bw.board     = board
        bw.size      = size
        bw.ko_point  = tuple(ko_point) if ko_point else None
        bw.last_move = tuple(last_move) if last_move else None
        bw.my_color  = my_color
        bw.active    = is_my_turn
        bw.update()

        # Bilgi panelini güncelle
        if is_my_turn:
            self.turn_lbl.setText("SİZİN SIRANIZ")
            self.turn_lbl.setStyleSheet(
                "font-size: 14px; font-weight: bold; color: white;"
                "background: #E94560; border-radius: 8px; padding: 8px;"
            )
        else:
            self.turn_lbl.setText(f"{opp_name}'in sırası")
            self.turn_lbl.setStyleSheet(
                "font-size: 13px; font-weight: bold; color: #E0E0E0;"
                "background: #0F3460; border-radius: 8px; padding: 8px;"
            )

        my_sym  = "⚫" if my_color == BLACK else "⚪"
        opp_sym = "⚪" if my_color == BLACK else "⚫"
        self.player_lbl.setText(
            f"{my_sym} Siz: {my_name}\n"
            f"{opp_sym} Rakip: {opp_name}\n"
            f"Tahta: {size}×{size}"
        )

        self.black_cap_lbl.setText(f"⚫  Siyah: {captures.get(str(BLACK), 0)}")
        self.white_cap_lbl.setText(f"⚪  Beyaz: {captures.get(str(WHITE), 0)}")
        self.move_lbl.setText(str(move_count))
        self.pass_btn.setEnabled(is_my_turn)

    def add_chat(self, sender, message):
        self.chat_display.append(f"<b>{sender}:</b> {message}")

    def freeze(self):
        self.board_widget.active = False
        self.board_widget.update()
        self.pass_btn.setEnabled(False)
        self.resign_btn.setEnabled(False)


class EndScreen(QWidget):
    play_again_requested = pyqtSignal()
    quit_requested       = pyqtSignal()

    def __init__(self):
        super().__init__()
        uic.loadUi(ui_path("end_screen.ui"), self)
        self.play_again_btn.clicked.connect(self.play_again_requested.emit)
        self.quit_btn.clicked.connect(self.quit_requested.emit)

    def show_result(self, winner, winner_name, reason, scores, my_color, my_name):
        if winner is None:
            self.result_lbl.setText("BERABERE")
            self.result_lbl.setStyleSheet("font-size: 40px; font-weight: bold; color: #E94560;")
            self.sub_lbl.setText("Eşit puan")
        elif winner == my_color:
            self.result_lbl.setText("🏆  KAZANDINIZ!")
            self.result_lbl.setStyleSheet("font-size: 40px; font-weight: bold; color: #FFD700;")
            self.sub_lbl.setText(reason.replace("_", " ").capitalize() + " nedeniyle kazandınız")
        else:
            self.result_lbl.setText("Kaybettiniz")
            self.result_lbl.setStyleSheet("font-size: 40px; font-weight: bold; color: #E94560;")
            self.sub_lbl.setText(f"{winner_name} kazandı  ({reason.replace('_', ' ')})")

        if scores:
            self.val_b_stones.setText(str(scores.get("black_stones", "?")))
            self.val_b_terr.setText(str(scores.get("black_territory", "?")))
            self.val_b_cap.setText(str(scores.get("black_captures", "?")))
            self.val_b_total.setText(str(scores.get("black", "?")))
            self.val_w_stones.setText(str(scores.get("white_stones", "?")))
            self.val_w_terr.setText(str(scores.get("white_territory", "?")))
            self.val_w_cap.setText(str(scores.get("white_captures", "?")))
            self.val_w_komi.setText(f"+{scores.get('komi', 6.5)}")
            self.val_w_total.setText(str(scores.get("white", "?")))

        self.wait_lbl.setText("")
        self.play_again_btn.setEnabled(True)

    def show_waiting_for_opponent(self):
        self.play_again_btn.setEnabled(False)
        self.wait_lbl.setText("Rakibiniz kararını veriyor...")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Go Oyunu")
        self.setMinimumSize(900, 700)
        self.resize(1100, 760)

        self.network        = NetworkWorker()
        self.my_color       = None
        self.my_name        = ""
        self.opp_name       = ""
        self.requested_size = 19  # Kullanıcının seçtiği tahta boyutu

        # Ekranlar
        self.stack          = QStackedWidget()
        self.start_screen   = StartScreen()
        self.waiting_screen = WaitingScreen()
        self.game_screen    = GameScreen()
        self.end_screen     = EndScreen()

        for screen in (self.start_screen, self.waiting_screen,
                       self.game_screen, self.end_screen):
            self.stack.addWidget(screen)

        self.setCentralWidget(self.stack)

        # Sinyal bağlantıları
        self.start_screen.connect_requested.connect(self._connect)
        self.waiting_screen.cancel_requested.connect(self._cancel)
        self.game_screen.move_made.connect(self._send_move)
        self.game_screen.pass_requested.connect(self._send_pass)
        self.game_screen.resign_requested.connect(self._send_resign)
        self.game_screen.chat_sent.connect(self._send_chat)
        self.end_screen.play_again_requested.connect(self._send_play_again)
        self.end_screen.quit_requested.connect(self.close)
        self.network.message_received.connect(self._on_message)
        self.network.disconnected.connect(self._on_disconnected)

        self.stack.setCurrentWidget(self.start_screen)

    # Ag islemleri
    def _connect(self, host, port, name, size):
        self.my_name        = name
        self.requested_size = size

        def do_connect():
            ok, err = self.network.connect_to_server(host, port)
            if ok:
                self.network.send({"type": "join", "name": name, "board_size": size})
                self.network.start()
            else:
                from PyQt5.QtCore import QMetaObject, Q_ARG
                QMetaObject.invokeMethod(
                    self.start_screen, "show_error",
                    Qt.QueuedConnection,
                    Q_ARG(str, f"Bağlantı hatası: {err}"),
                )

        threading.Thread(target=do_connect, daemon=True).start()

    def _cancel(self):
        self.network.disconnect()
        self.start_screen.reset()
        self.stack.setCurrentWidget(self.start_screen)

    def _send_move(self, x, y):
        self.network.send({"type": "move", "x": x, "y": y})

    def _send_pass(self):
        self.network.send({"type": "pass"})

    def _send_resign(self):
        self.network.send({"type": "resign"})

    def _send_chat(self, text):
        self.network.send({"type": "chat", "message": text})
        self.game_screen.add_chat("Sen", text)

    def _send_play_again(self):
        self.network.send({"type": "play_again"})
        self.end_screen.show_waiting_for_opponent()

    # Gelen mesajlari isle
    def _on_message(self, msg):
        mtype = msg.get("type")

        if mtype == "waiting":
            self.my_color = msg.get("color", BLACK)
            board_size    = msg.get("board_size", self.requested_size)
            self.waiting_screen.set_info(self.my_name, self.my_color, board_size)
            self.stack.setCurrentWidget(self.waiting_screen)

        elif mtype == "game_start":
            self.my_color = msg.get("color", BLACK)
            self.opp_name = msg.get("opponent_name", "Rakip")
            actual_size   = msg.get("board_size", 19)
            self.game_screen.resign_btn.setEnabled(True)
            self.game_screen.chat_display.clear()
            self.game_screen.set_board_size(actual_size)
            self.stack.setCurrentWidget(self.game_screen)

        elif mtype == "game_state":
            self.game_screen.load_state(msg, self.my_color, self.my_name, self.opp_name)

        elif mtype == "invalid_move":
            self.statusBar().showMessage(msg.get("message", "Geçersiz hamle"), 3000)

        elif mtype == "error":
            self.statusBar().showMessage(msg.get("message", "Hata"), 3000)

        elif mtype == "game_over":
            self.game_screen.freeze()
            self.end_screen.show_result(
                msg.get("winner"),
                msg.get("winner_name", "?"),
                msg.get("reason", ""),
                msg.get("scores"),
                self.my_color,
                self.my_name,
            )
            self.stack.setCurrentWidget(self.end_screen)

        elif mtype == "opponent_disconnected":
            QMessageBox.warning(self, "Bağlantı Kesildi",
                                msg.get("message", "Rakibiniz bağlantıyı kesti."))
            self.start_screen.reset()
            self.stack.setCurrentWidget(self.start_screen)

        elif mtype == "opponent_play_again":
            opp = msg.get("player_name", "Rakibiniz")
            self.end_screen.wait_lbl.setText(f"{opp} tekrar oynamak istiyor!")

        elif mtype == "chat":
            self.game_screen.add_chat(msg.get("from", "Rakip"), msg.get("message", ""))

    def _on_disconnected(self, reason):
        if self.stack.currentWidget() != self.start_screen:
            QMessageBox.warning(self, "Bağlantı Kesildi", reason)
            self.start_screen.reset()
            self.stack.setCurrentWidget(self.start_screen)

    def closeEvent(self, event):
        self.network.disconnect()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Go Oyunu")
    app.setStyle("Fusion")
    app.setStyleSheet(GLOBAL_STYLE)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
