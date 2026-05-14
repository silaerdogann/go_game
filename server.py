# Go oyunu sunucusu - konsol uygulamasi
# Kullanim: python server.py [port]

import socket
import json
import struct
import threading
import sys
import time
from go_logic import GoGame, BLACK, WHITE, EMPTY


def send_msg(sock, data):
    """JSON mesajı 4 byte uzunluk prefix'i ile gönder."""
    try:
        msg = json.dumps(data).encode('utf-8')
        sock.sendall(struct.pack('>I', len(msg)) + msg)
        return True
    except Exception:
        return False


def recv_all(sock, n):
    """Tam olarak n byte oku."""
    data = b''
    while len(data) < n:
        try:
            packet = sock.recv(n - len(data))
            if not packet:
                return None
            data += packet
        except Exception:
            return None
    return data


def recv_msg(sock):
    """4 byte prefix'li JSON mesaj oku."""
    raw_len = recv_all(sock, 4)
    if not raw_len:
        return None
    msg_len = struct.unpack('>I', raw_len)[0]
    if msg_len > 1_000_000:  # 1MB güvenlik sınırı
        return None
    raw_msg = recv_all(sock, msg_len)
    if not raw_msg:
        return None
    try:
        return json.loads(raw_msg.decode('utf-8'))
    except json.JSONDecodeError:
        return None


class GameRoom:
    """İki oyuncu arasındaki oyun odasını yönetir."""

    def __init__(self, room_id):
        self.room_id = room_id
        self.clients = {}   # color -> socket
        self.names = {}     # color -> name
        self.game = None
        self.board_size = 19
        self.lock = threading.Lock()
        self.play_again_votes = set()
        self.game_active = False

    def add_client(self, sock, name, board_size=19):
        """İlk istemci siyah, ikinci beyaz olur."""
        with self.lock:
            if BLACK not in self.clients:
                self.clients[BLACK] = sock
                self.names[BLACK] = name
                self.board_size = board_size
                print(f"[Oda {self.room_id}] {name} SIYAH olarak katıldı")
                return BLACK
            elif WHITE not in self.clients:
                self.clients[WHITE] = sock
                self.names[WHITE] = name
                print(f"[Oda {self.room_id}] {name} BEYAZ olarak katıldı")
                return WHITE
            return None

    def is_full(self):
        return len(self.clients) == 2

    def start_game(self):
        """Oyunu başlat ve her iki istemciye bildir."""
        self.game = GoGame(self.board_size)
        self.game_active = True
        self.play_again_votes.clear()
        print(f"[Oda {self.room_id}] Oyun başladı! Boyut: {self.board_size}x{self.board_size}")

        for color, sock in list(self.clients.items()):
            opponent_color = WHITE if color == BLACK else BLACK
            send_msg(sock, {
                'type': 'game_start',
                'color': color,
                'your_name': self.names[color],
                'opponent_name': self.names.get(opponent_color, ''),
                'board_size': self.board_size,
            })

        self.broadcast_state()

    def broadcast_state(self):
        """Oyun durumunu her iki istemciye gönder."""
        if not self.game:
            return
        state = self.game.get_state()
        msg = {
            'type': 'game_state',
            **state,
        }
        # list() ile snapshot al — eş zamanlı kopmalar dict'i değiştirebilir
        for sock in list(self.clients.values()):
            send_msg(sock, msg)

    def broadcast(self, msg, exclude=None):
        """Mesajı tüm istemcilere gönder (exclude hariç)."""
        for color, sock in list(self.clients.items()):
            if sock != exclude:
                send_msg(sock, msg)

    def handle_move(self, color, x, y):
        with self.lock:
            if not self.game or self.game.game_over:
                send_msg(self.clients[color], {'type': 'error', 'message': 'Oyun aktif değil'})
                return
            if self.game.current_player != color:
                send_msg(self.clients[color], {'type': 'error', 'message': 'Sıra sizde değil'})
                return

            success, msg, captured = self.game.make_move(x, y)
            if not success:
                send_msg(self.clients[color], {'type': 'invalid_move', 'message': msg})
                return

            color_name = 'Siyah' if color == BLACK else 'Beyaz'
            col_letter = chr(ord('A') + x + (1 if x >= 8 else 0))
            row_num = self.board_size - y
            print(f"[Oda {self.room_id}] {self.names[color]} ({color_name}): {col_letter}{row_num}"
                  + (f" → {captured} taş yakalandı" if captured else ""))

            if self.game.game_over:
                self._end_game('çift_pas')
            else:
                self.broadcast_state()

    def handle_pass(self, color):
        with self.lock:
            if not self.game or self.game.game_over:
                return
            if self.game.current_player != color:
                send_msg(self.clients[color], {'type': 'error', 'message': 'Sıra sizde değil'})
                return

            success, msg = self.game.pass_turn()
            color_name = 'Siyah' if color == BLACK else 'Beyaz'
            print(f"[Oda {self.room_id}] {self.names[color]} ({color_name}): PAS")

            if self.game.game_over:
                self._end_game('çift_pas')
            else:
                self.broadcast_state()

    def handle_resign(self, color):
        with self.lock:
            if not self.game or self.game.game_over:
                return
            color_name = 'Siyah' if color == BLACK else 'Beyaz'
            print(f"[Oda {self.room_id}] {self.names[color]} ({color_name}): TESLİM")
            self.game.resign(color)
            self._end_game('teslim')

    def _end_game(self, reason):
        """Oyun sonu mesajını gönder (lock içinde çağrılmalı)."""
        self.game_active = False
        scores = self.game.scores
        winner = self.game.winner
        winner_name = self.names.get(winner, 'Bilinmiyor') if winner else 'Berabere'

        print(f"[Oda {self.room_id}] Oyun bitti! Kazanan: {winner_name} ({reason})")

        msg = {
            'type': 'game_over',
            'winner': winner,
            'winner_name': winner_name,
            'reason': reason,
            'scores': scores,
            'board': self.game.board_to_list(),
        }
        for sock in list(self.clients.values()):
            send_msg(sock, msg)

    def handle_play_again(self, color):
        with self.lock:
            self.play_again_votes.add(color)
            color_name = 'Siyah' if color == BLACK else 'Beyaz'
            print(f"[Oda {self.room_id}] {self.names[color]} ({color_name}): Tekrar oyna")

            other_color = WHITE if color == BLACK else BLACK
            if other_color in self.clients:
                send_msg(self.clients[other_color], {
                    'type': 'opponent_play_again',
                    'player_name': self.names[color],
                })

            if len(self.play_again_votes) == 2:
                print(f"[Oda {self.room_id}] Her iki oyuncu da tekrar oynamak istiyor, yeni oyun başlıyor...")
                self.start_game()

    def remove_client(self, color):
        """Bağlantı kopan istemciyi kaldır, diğerine bildir."""
        with self.lock:
            if color in self.clients:
                name = self.names.get(color, 'Bilinmiyor')
                del self.clients[color]
                del self.names[color]
                print(f"[Oda {self.room_id}] {name} bağlantıyı kesti")

                if self.game_active and not self.game.game_over:
                    # Kalan oyuncuyu bildir ve oyunu bitir
                    for sock in list(self.clients.values()):
                        send_msg(sock, {
                            'type': 'opponent_disconnected',
                            'message': f'{name} bağlantıyı kesti. Oyun sona erdi.',
                        })
                    self.game_active = False


class GoServer:
    def __init__(self, host='0.0.0.0', port=5555):
        self.host = host
        self.port = port
        self.rooms = []
        # Boyut başına ayrı bekleme odası: {9: room, 13: room, 19: room}
        self.waiting_rooms = {}
        self.lock = threading.Lock()
        self.running = False

    def start(self):
        server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server_sock.bind((self.host, self.port))
        server_sock.listen(10)
        self.running = True

        try:
            local_ip = socket.gethostbyname(socket.gethostname())
        except Exception:
            local_ip = "127.0.0.1"

        print(f"Go sunucusu basladi - port {self.port}")
        print(f"Yerel IP: {local_ip}")
        print("Istemci bekleniyor...")

        try:
            while self.running:
                try:
                    client_sock, addr = server_sock.accept()
                    print(f"\nYeni bağlantı: {addr[0]}:{addr[1]}")
                    thread = threading.Thread(
                        target=self.handle_client_join,
                        args=(client_sock, addr),
                        daemon=True,
                    )
                    thread.start()
                except KeyboardInterrupt:
                    break
        finally:
            server_sock.close()
            print("\nSunucu kapatıldı.")

    def handle_client_join(self, sock, addr):
        """İstemcinin katılma mesajını bekle ve odaya yerleştir."""
        msg = recv_msg(sock)
        if not msg or msg.get('type') != 'join':
            sock.close()
            return

        name = msg.get('name', f'Oyuncu_{addr[1]}')[:30]
        board_size = msg.get('board_size', 19)
        if board_size not in (9, 13, 19):
            board_size = 19

        with self.lock:
            # İstenen boyutta geçerli bir bekleme odası var mı?
            existing = self.waiting_rooms.get(board_size)
            valid_waiting = (
                existing is not None
                and len(existing.clients) > 0
                and not existing.is_full()
            )

            if not valid_waiting:
                # Bu boyut için yeni oda oluştur, bu istemciyi beklet
                room = GameRoom(len(self.rooms) + 1)
                color = room.add_client(sock, name, board_size)
                self.rooms.append(room)
                self.waiting_rooms[board_size] = room
                send_msg(sock, {
                    'type': 'waiting',
                    'message': f'{board_size}×{board_size} için rakip bekleniyor...',
                    'your_name': name,
                    'color': color,
                    'board_size': board_size,
                })
                room_ref = room
            else:
                # Aynı boyuttaki bekleyen odaya katıl
                room = existing
                color = room.add_client(sock, name)
                if room.is_full():
                    del self.waiting_rooms[board_size]
                room_ref = room

        if color is None:
            send_msg(sock, {'type': 'error', 'message': 'Oda dolu'})
            sock.close()
            return

        if room_ref.is_full():
            room_ref.start_game()

        # İstemciyi dinlemeye başla
        self.client_loop(sock, color, room_ref)

    def client_loop(self, sock, color, room):
        """İstemciden gelen mesajları işle."""
        try:
            while True:
                msg = recv_msg(sock)
                if msg is None:
                    break

                mtype = msg.get('type')

                if mtype == 'move':
                    x = msg.get('x', -1)
                    y = msg.get('y', -1)
                    if 0 <= x < room.board_size and 0 <= y < room.board_size:
                        room.handle_move(color, x, y)

                elif mtype == 'pass':
                    room.handle_pass(color)

                elif mtype == 'resign':
                    room.handle_resign(color)

                elif mtype == 'play_again':
                    room.handle_play_again(color)

                elif mtype == 'chat':
                    text = str(msg.get('message', ''))[:200]
                    room.broadcast({
                        'type': 'chat',
                        'from': room.names.get(color, ''),
                        'message': text,
                    }, exclude=sock)

        except Exception as e:
            print(f"İstemci hatası: {e}")
        finally:
            room.remove_client(color)
            try:
                sock.close()
            except Exception:
                pass


if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5555
    server = GoServer(port=port)
    server.start()
