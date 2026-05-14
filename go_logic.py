# Go oyununun kurallari ve skor hesabi

EMPTY = 0
BLACK = 1
WHITE = 2
KOMI = 6.5  # beyaz oyuncuya verilen komi


class GoGame:
    def __init__(self, size=19):
        self.size = size
        self.board = [[EMPTY] * size for _ in range(size)]  # board[y][x]
        self.current_player = BLACK
        self.captures = {BLACK: 0, WHITE: 0}
        self.ko_point = None  # Ko kuralı ihlali için yasak nokta (x, y)
        self.pass_count = 0
        self.game_over = False
        self.winner = None
        self.scores = None
        self.move_count = 0
        self.last_move = None  # Son hamlenin (x, y) konumu — görsel işaret için

    def get_neighbors(self, x, y):
        neighbors = []
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            nx, ny = x + dx, y + dy
            if 0 <= nx < self.size and 0 <= ny < self.size:
                neighbors.append((nx, ny))
        return neighbors

    def get_group_and_liberties(self, x, y):
        """Verilen konumdaki taşın grubunu ve özgürlüklerini döndürür."""
        color = self.board[y][x]
        if color == EMPTY:
            return set(), set()

        group = set()
        liberties = set()
        stack = [(x, y)]

        while stack:
            cx, cy = stack.pop()
            if (cx, cy) in group:
                continue
            group.add((cx, cy))
            for nx, ny in self.get_neighbors(cx, cy):
                cell = self.board[ny][nx]
                if cell == EMPTY:
                    liberties.add((nx, ny))
                elif cell == color and (nx, ny) not in group:
                    stack.append((nx, ny))

        return group, liberties

    def is_valid_move(self, x, y, color):
        """Hamlenin geçerli olup olmadığını kontrol eder."""
        if self.board[y][x] != EMPTY:
            return False, "Bu konum dolu"

        if self.ko_point == (x, y):
            return False, "Ko kuralı ihlali"

        # Geçici olarak taşı koy
        self.board[y][x] = color
        opponent = WHITE if color == BLACK else BLACK

        # Rakip grupları yakala
        captured = set()
        for nx, ny in self.get_neighbors(x, y):
            if self.board[ny][nx] == opponent:
                grp, libs = self.get_group_and_liberties(nx, ny)
                if len(libs) == 0:
                    captured.update(grp)

        # Yerleştirilen taşın grubu intihar mı?
        _, liberties = self.get_group_and_liberties(x, y)
        self.board[y][x] = EMPTY  # Geri al

        if len(liberties) == 0 and len(captured) == 0:
            return False, "İntihar hamlesi yasak"

        return True, "Geçerli"

    def make_move(self, x, y):
        """Hamle yap. (başarı, mesaj, yakalanan_sayı) döndürür."""
        if self.game_over:
            return False, "Oyun bitti", 0

        color = self.current_player
        valid, msg = self.is_valid_move(x, y, color)
        if not valid:
            return False, msg, 0

        # Taşı yerleştir
        self.board[y][x] = color
        opponent = WHITE if color == BLACK else BLACK

        # Rakip taşları yakala
        captured_stones = set()
        for nx, ny in self.get_neighbors(x, y):
            if self.board[ny][nx] == opponent:
                grp, libs = self.get_group_and_liberties(nx, ny)
                if len(libs) == 0:
                    captured_stones.update(grp)

        for cx, cy in captured_stones:
            self.board[cy][cx] = EMPTY

        captured_count = len(captured_stones)
        self.captures[color] += captured_count

        # Ko tespiti: tam 1 taş yakalandıysa ko noktası belirle
        if captured_count == 1:
            self.ko_point = list(captured_stones)[0]
        else:
            self.ko_point = None

        self.pass_count = 0
        self.move_count += 1
        self.last_move = (x, y)
        self.current_player = opponent
        return True, "Hamle yapıldı", captured_count

    def pass_turn(self):
        """Sırayı geç. (başarı, mesaj) döndürür."""
        if self.game_over:
            return False, "Oyun bitti"

        self.pass_count += 1
        self.move_count += 1
        self.last_move = None  # Pas: önceki hamle işaretini temizle
        self.ko_point = None
        opponent = WHITE if self.current_player == BLACK else BLACK
        self.current_player = opponent

        if self.pass_count >= 2:
            self.game_over = True
            self.calculate_score()
            return True, "Çift pas - oyun bitti"

        return True, "Pas geçildi"

    def resign(self, color):
        """Oyuncunun teslim olması."""
        self.game_over = True
        self.winner = WHITE if color == BLACK else BLACK

    def calculate_score(self):
        """Çin kurallarıyla (alan puanlaması) skoru hesapla."""
        black_stones = 0
        white_stones = 0

        for y in range(self.size):
            for x in range(self.size):
                if self.board[y][x] == BLACK:
                    black_stones += 1
                elif self.board[y][x] == WHITE:
                    white_stones += 1

        visited = [[False] * self.size for _ in range(self.size)]
        black_territory = 0
        white_territory = 0

        for y in range(self.size):
            for x in range(self.size):
                if self.board[y][x] == EMPTY and not visited[y][x]:
                    region = []
                    borders = set()
                    stack = [(x, y)]

                    while stack:
                        cx, cy = stack.pop()
                        if visited[cy][cx]:
                            continue
                        visited[cy][cx] = True
                        region.append((cx, cy))

                        for nx, ny in self.get_neighbors(cx, cy):
                            if self.board[ny][nx] == EMPTY and not visited[ny][nx]:
                                stack.append((nx, ny))
                            elif self.board[ny][nx] != EMPTY:
                                borders.add(self.board[ny][nx])

                    if len(borders) == 1:
                        if BLACK in borders:
                            black_territory += len(region)
                        else:
                            white_territory += len(region)

        black_score = black_stones + black_territory + self.captures[BLACK]
        white_score = white_stones + white_territory + self.captures[WHITE] + KOMI

        if black_score > white_score:
            self.winner = BLACK
        else:
            self.winner = WHITE

        self.scores = {
            'black': black_score,
            'white': white_score,
            'black_stones': black_stones,
            'white_stones': white_stones,
            'black_territory': black_territory,
            'white_territory': white_territory,
            'black_captures': self.captures[BLACK],
            'white_captures': self.captures[WHITE],
            'komi': KOMI,
        }
        return self.scores

    def board_to_list(self):
        return [row[:] for row in self.board]

    def get_state(self):
        return {
            'board': self.board_to_list(),
            'current_player': self.current_player,
            'captures': {str(BLACK): self.captures[BLACK], str(WHITE): self.captures[WHITE]},
            'game_over': self.game_over,
            'winner': self.winner,
            'size': self.size,
            'ko_point': list(self.ko_point) if self.ko_point else None,
            'last_move': list(self.last_move) if self.last_move else None,
            'move_count': self.move_count,
        }
