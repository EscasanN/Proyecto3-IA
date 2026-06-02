"""
OthelloEngine: Lógica central del juego Othello (Reversi) en un tablero de 8x8.

Algoritmos implementados:
  - Minimax puro (sin poda) – para análisis de explosión combinatoria
  - Alfa-Beta con profundización iterativa – minimax optimizado con poda
  - Expectimax – modela un oponente no óptimo mediante nodos de azar
  - MCTS con fórmula UCT – búsqueda por Monte Carlo, algoritmo probabilístico

Componentes heurísticos (pesos según fase del juego):
  - Control de esquinas  (factor posicional más importante)
  - Penalización casillas-X  (diagonales adyacentes a esquinas vacías)
  - Movilidad  (diferencia en cantidad de movimientos legales)
  - Tabla de pesos posicionales  (tabla estándar de Othello competitivo)
  - Estabilidad  (piezas ancladas a esquinas que no pueden ser volteadas)
  - Paridad de fichas  (diferencia de conteo – más relevante al final del juego)
"""

import math
import random
import time


class OthelloEngine:
    EMPTY = 0
    BLACK = 1    # jugador maximizador
    WHITE = -1   # jugador minimizador

    # Tabla de pesos posicionales estándar usada en motores competitivos de Othello
    POS_WEIGHTS = [
        [ 4, -3,  2,  2,  2,  2, -3,  4],
        [-3, -4, -1, -1, -1, -1, -4, -3],
        [ 2, -1,  1,  0,  0,  1, -1,  2],
        [ 2, -1,  0,  1,  1,  0, -1,  2],
        [ 2, -1,  0,  1,  1,  0, -1,  2],
        [ 2, -1,  1,  0,  0,  1, -1,  2],
        [-3, -4, -1, -1, -1, -1, -4, -3],
        [ 4, -3,  2,  2,  2,  2, -3,  4],
    ]

    CORNERS    = [(0, 0), (0, 7), (7, 0), (7, 7)]
    CORNER_MAP = {(1,1):(0,0), (1,6):(0,7), (6,1):(7,0), (6,6):(7,7)}
    X_SQUARES  = [(1,1),(1,6),(6,1),(6,6)]
    DIRS       = [(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)]

    # ── Construcción ──────────────────────────────────────────────────────────

    def __init__(self):
        self.board            = self._make_initial_board()
        self.current_player   = self.BLACK
        self.nodes_explored   = 0    # nodos explorados en la última búsqueda
        self.move_time        = 0.0  # tiempo empleado en la última jugada (segundos)
        self.board_evaluation = 0.0  # valor heurístico del último estado evaluado

    def _make_initial_board(self):
        """Crea el tablero inicial con las 4 piezas centrales."""
        b = [[self.EMPTY] * 8 for _ in range(8)]
        b[3][3] = self.WHITE
        b[3][4] = self.BLACK
        b[4][3] = self.BLACK
        b[4][4] = self.WHITE
        return b

    def reset(self):
        """Reinicia el motor al estado inicial."""
        self.board            = self._make_initial_board()
        self.current_player   = self.BLACK
        self.nodes_explored   = 0
        self.move_time        = 0.0
        self.board_evaluation = 0.0

    def copy(self):
        """Devuelve una copia independiente del motor (sin compartir referencias)."""
        eng                   = OthelloEngine.__new__(OthelloEngine)
        eng.board             = [row[:] for row in self.board]
        eng.current_player    = self.current_player
        eng.nodes_explored    = 0
        eng.move_time         = 0.0
        eng.board_evaluation  = 0.0
        return eng

    # ── Operaciones de tablero ────────────────────────────────────────────────

    def get_legal_moves(self, player=None):
        """Retorna la lista de movimientos válidos (fila, col) para el jugador dado."""
        if player is None:
            player = self.current_player
        opp   = -player
        moves = []
        for r in range(8):
            for c in range(8):
                if self.board[r][c] != self.EMPTY:
                    continue
                # Verificar si al colocar aquí se voltea al menos una pieza rival
                for dr, dc in self.DIRS:
                    nr, nc = r + dr, c + dc
                    if not (0 <= nr < 8 and 0 <= nc < 8 and
                            self.board[nr][nc] == opp):
                        continue
                    nr += dr; nc += dc
                    while (0 <= nr < 8 and 0 <= nc < 8 and
                           self.board[nr][nc] == opp):
                        nr += dr; nc += dc
                    if (0 <= nr < 8 and 0 <= nc < 8 and
                            self.board[nr][nc] == player):
                        moves.append((r, c))
                        break
        return moves

    def apply_move(self, move, player=None):
        """Coloca una pieza y voltea las piezas rivales. Retorna lista de coords volteadas."""
        if player is None:
            player = self.current_player
        r, c  = move
        opp   = -player
        self.board[r][c] = player
        flipped = []
        for dr, dc in self.DIRS:
            linea = []
            nr, nc = r + dr, c + dc
            while (0 <= nr < 8 and 0 <= nc < 8 and
                   self.board[nr][nc] == opp):
                linea.append((nr, nc))
                nr += dr; nc += dc
            # Solo voltear si la línea está "cerrada" por una pieza propia
            if (linea and 0 <= nr < 8 and 0 <= nc < 8 and
                    self.board[nr][nc] == player):
                for fr, fc in linea:
                    self.board[fr][fc] = player
                flipped.extend(linea)
        return flipped

    def count_pieces(self):
        """Retorna (negras, blancas) en el tablero actual."""
        black = sum(self.board[r][c] == self.BLACK
                    for r in range(8) for c in range(8))
        white = sum(self.board[r][c] == self.WHITE
                    for r in range(8) for c in range(8))
        return black, white

    def total_pieces(self):
        """Cantidad total de piezas en el tablero."""
        return sum(self.board[r][c] != self.EMPTY
                   for r in range(8) for c in range(8))

    def get_game_phase(self):
        """
        Determina la fase actual del juego:
          apertura (≤20 piezas), juego medio (21-50), cierre (>50).
        """
        t = self.total_pieces()
        if t <= 20:  return 'apertura'
        if t <= 50:  return 'juego medio'
        return 'cierre'

    def is_terminal(self):
        """Devuelve True si ningún jugador tiene movimientos disponibles."""
        return (not self.get_legal_moves(self.BLACK) and
                not self.get_legal_moves(self.WHITE))

    def get_winner(self):
        """Retorna el ganador (BLACK / WHITE / EMPTY en empate)."""
        b, w = self.count_pieces()
        if b > w: return self.BLACK
        if w > b: return self.WHITE
        return self.EMPTY

    # ── Función heurística ────────────────────────────────────────────────────

    def evaluate(self, player=None):
        """
        Heurística multi-componente con pesos adaptativos según fase del juego.

        Apertura   (≤20):  esquinas > pesos posicionales > movilidad > estabilidad
        Juego medio (21-50): esquinas > estabilidad > movilidad > posición > paridad
        Cierre      (>50):  paridad >> esquinas > estabilidad > movilidad

        Retorna un valor numérico desde la perspectiva del jugador indicado.
        """
        if player is None:
            player = self.BLACK
        opp = -player

        # Estado terminal: puntaje máximo o mínimo
        if self.is_terminal():
            b, w   = self.count_pieces()
            mine   = b if player == self.BLACK else w
            theirs = w if player == self.BLACK else b
            if mine > theirs: return  100_000
            if mine < theirs: return -100_000
            return 0

        fase = self.get_game_phase()

        # 1. Control de esquinas – las esquinas son permanentes e inamovibles
        corner_score = sum(
            100 if self.board[r][c] == player else
            (-100 if self.board[r][c] == opp else 0)
            for r, c in self.CORNERS
        )

        # 2. Penalización casillas-X – colocar aquí regala la esquina al rival
        x_score = 0
        for xr, xc in self.X_SQUARES:
            cr, cc = self.CORNER_MAP[(xr, xc)]
            if self.board[cr][cc] == self.EMPTY:  # solo penalizar si la esquina está libre
                if   self.board[xr][xc] == player: x_score -= 50
                elif self.board[xr][xc] == opp:    x_score += 50

        # 3. Movilidad – más opciones de movimiento = mayor control del juego
        my_m  = len(self.get_legal_moves(player))
        opp_m = len(self.get_legal_moves(opp))
        mob   = 100 * (my_m - opp_m) / (my_m + opp_m + 1)

        # 4. Pesos posicionales – tabla calibrada para Othello competitivo
        pos = sum(
            self.POS_WEIGHTS[r][c] *
            (1 if self.board[r][c] == player else
             (-1 if self.board[r][c] == opp else 0))
            for r in range(8) for c in range(8)
        )

        # 5. Estabilidad – piezas ancladas a esquinas que nunca serán volteadas
        my_s  = self._count_stable(player)
        opp_s = self._count_stable(opp)
        stab  = 100 * (my_s - opp_s) / (my_s + opp_s + 1)

        # 6. Paridad de fichas – diferencia de conteo (relevante en el cierre)
        b, w   = self.count_pieces()
        mine   = b if player == self.BLACK else w
        theirs = w if player == self.BLACK else b
        paridad = 100 * (mine - theirs) / (mine + theirs + 1)

        # Combinación ponderada según fase
        if fase == 'apertura':
            return corner_score * 4 + x_score + pos * 3 + mob * 2 + stab * 2
        elif fase == 'juego medio':
            return (corner_score * 5 + x_score + stab * 3
                    + mob * 3 + pos * 2 + paridad)
        else:  # cierre
            return paridad * 6 + corner_score * 4 + stab * 3 + mob * 2

    def _count_stable(self, player):
        """
        Cuenta piezas estables ancladas a esquinas.
        Una pieza estable no puede ser volteada en ningún movimiento futuro.
        """
        stable = [[False] * 8 for _ in range(8)]
        for cr, cc in self.CORNERS:
            if self.board[cr][cc] != player:
                continue
            dr = 1 if cr == 0 else -1
            dc = 1 if cc == 0 else -1
            # Expandir horizontalmente desde la esquina
            r = cr
            while 0 <= r < 8 and self.board[r][cc] == player:
                stable[r][cc] = True;  r += dr
            # Expandir verticalmente desde la esquina
            c = cc
            while 0 <= c < 8 and self.board[cr][c] == player:
                stable[cr][c] = True;  c += dc
        return sum(stable[r][c] for r in range(8) for c in range(8))

    # ── Ordenamiento de movimientos ───────────────────────────────────────────

    def _order_moves(self, moves):
        """
        Ordena movimientos para mejorar la poda alfa-beta:
        esquinas primero, luego bordes, luego interior.
        """
        def prioridad(m):
            if m in self.CORNERS: return 3
            r, c = m
            if r in (0, 7) or c in (0, 7): return 1
            return 0
        return sorted(moves, key=prioridad, reverse=True)

    # ── Minimax puro (sin poda) – análisis de explosión combinatoria ──────────

    def minimax(self, depth, maximizing=True, player=None, _cnt=None):
        """
        Minimax sin poda alfa-beta.
        Solo usar a profundidades bajas (≤3) por crecimiento exponencial.
        _cnt: contador compartido [n] para medir nodos explorados correctamente.
        """
        if player is None: player = self.BLACK
        if _cnt is None:   _cnt   = [0]
        _cnt[0] += 1  # contabilizar este nodo

        if depth == 0 or self.is_terminal():
            return self.evaluate(player), None

        current = player if maximizing else -player
        moves   = self._order_moves(self.get_legal_moves(current))

        if not moves:
            # Sin movimientos: pasar turno
            s, _ = self.minimax(depth - 1, not maximizing, player, _cnt)
            return s, None

        mejor_mov = moves[0]
        mejor = float('-inf') if maximizing else float('inf')

        for m in moves:
            hijo = self.copy()
            hijo.apply_move(m, current)
            s, _ = hijo.minimax(depth - 1, not maximizing, player, _cnt)
            if maximizing and s > mejor:
                mejor = s; mejor_mov = m
            elif not maximizing and s < mejor:
                mejor = s; mejor_mov = m

        return mejor, mejor_mov

    def get_best_move_minimax(self, depth=3):
        """Envoltorio de minimax puro (solo para análisis de nodos)."""
        cnt   = [0]
        start = time.time()
        s, m  = self.minimax(depth, True, self.current_player, cnt)
        self.nodes_explored   = cnt[0]
        self.move_time        = time.time() - start
        self.board_evaluation = s
        if m is None:
            ms = self.get_legal_moves()
            m  = ms[0] if ms else None
        return m

    # ── Poda Alfa-Beta ────────────────────────────────────────────────────────

    def alpha_beta(self, depth, alpha, beta, maximizing=True,
                   player=None, start_time=None, time_limit=2.0, _cnt=None):
        """
        Minimax con poda alfa-beta.
        Elimina ramas que no pueden influir en la decisión final.
        _cnt: contador compartido para medir el total de nodos explorados.
        """
        if player     is None: player     = self.BLACK
        if start_time is None: start_time = time.time()
        if _cnt       is None: _cnt       = [0]
        _cnt[0] += 1  # contabilizar este nodo

        # Límite de tiempo: devolver evaluación estática si se agota
        if time.time() - start_time > time_limit:
            return self.evaluate(player), None
        if depth == 0 or self.is_terminal():
            return self.evaluate(player), None

        current = player if maximizing else -player
        moves   = self._order_moves(self.get_legal_moves(current))

        if not moves:
            # Sin movimientos: pasar turno
            s, _ = self.alpha_beta(depth - 1, alpha, beta, not maximizing,
                                   player, start_time, time_limit, _cnt)
            return s, None

        mejor_mov = moves[0]

        if maximizing:
            mejor = float('-inf')
            for m in moves:
                hijo = self.copy()
                hijo.apply_move(m, current)
                s, _ = hijo.alpha_beta(depth - 1, alpha, beta, False,
                                       player, start_time, time_limit, _cnt)
                if s > mejor:
                    mejor = s; mejor_mov = m
                alpha = max(alpha, mejor)
                if alpha >= beta: break   # corte beta – rama descartada
            return mejor, mejor_mov
        else:
            mejor = float('inf')
            for m in moves:
                hijo = self.copy()
                hijo.apply_move(m, current)
                s, _ = hijo.alpha_beta(depth - 1, alpha, beta, True,
                                       player, start_time, time_limit, _cnt)
                if s < mejor:
                    mejor = s; mejor_mov = m
                beta = min(beta, mejor)
                if alpha >= beta: break   # corte alfa – rama descartada
            return mejor, mejor_mov

    def get_best_move_alphabeta(self, depth=6, time_limit=1.9):
        """
        Alfa-Beta con profundización iterativa (IDA*).
        Busca profundidades 1..N dentro del límite de tiempo,
        guardando siempre el último resultado completo.
        Límite estricto: 2 segundos por jugada.
        """
        start     = time.time()
        cnt       = [0]
        player    = self.current_player
        mejor_mov = None

        for d in range(1, depth + 1):
            # Detener si ya se usó el 85% del tiempo disponible
            if time.time() - start > time_limit * 0.85:
                break
            s, m = self.alpha_beta(d, float('-inf'), float('inf'),
                                   True, player, start, time_limit, cnt)
            if m is not None:
                mejor_mov             = m
                self.board_evaluation = s

        if mejor_mov is None:
            ms = self.get_legal_moves()
            mejor_mov = ms[0] if ms else None

        self.nodes_explored = cnt[0]
        self.move_time      = time.time() - start
        return mejor_mov

    # ── Expectimax ────────────────────────────────────────────────────────────

    def expectimax(self, depth, is_max=True, player=None,
                   start_time=None, time_limit=2.0, _cnt=None):
        """
        Búsqueda Expectimax.
        Nodos MAX  – la IA elige el movimiento que maximiza su puntaje.
        Nodos AZAR – los movimientos del oponente se tratan como uniformemente
                     aleatorios, calculando el valor esperado sobre todas las opciones.
        Modela un oponente imperfecto o sub-óptimo en lugar de un adversario ideal.
        """
        if player     is None: player     = self.BLACK
        if start_time is None: start_time = time.time()
        if _cnt       is None: _cnt       = [0]
        _cnt[0] += 1

        if time.time() - start_time > time_limit:
            return self.evaluate(player), None
        if depth == 0 or self.is_terminal():
            return self.evaluate(player), None

        current = player if is_max else -player
        moves   = self.get_legal_moves(current)

        if not moves:
            # Sin movimientos: pasar turno
            return self.expectimax(depth - 1, not is_max, player,
                                   start_time, time_limit, _cnt)

        if is_max:
            # Nodo MAX: elegir el mejor movimiento para la IA
            mejor = float('-inf'); mejor_mov = moves[0]
            for m in self._order_moves(moves):
                hijo = self.copy()
                hijo.apply_move(m, current)
                s, _ = hijo.expectimax(depth - 1, False, player,
                                       start_time, time_limit, _cnt)
                if s > mejor:
                    mejor = s; mejor_mov = m
            return mejor, mejor_mov
        else:
            # Nodo AZAR: valor esperado bajo distribución uniforme del oponente
            total = 0.0
            for m in moves:
                hijo = self.copy()
                hijo.apply_move(m, current)
                s, _ = hijo.expectimax(depth - 1, True, player,
                                       start_time, time_limit, _cnt)
                total += s
            return total / len(moves), None

    def get_best_move_expectimax(self, depth=4, time_limit=1.9):
        """Envoltorio de Expectimax con medición de rendimiento."""
        start  = time.time()
        cnt    = [0]
        player = self.current_player
        s, m   = self.expectimax(depth, True, player, start, time_limit, cnt)
        self.nodes_explored   = cnt[0]
        self.move_time        = time.time() - start
        self.board_evaluation = s
        if m is None:
            ms = self.get_legal_moves()
            m  = ms[0] if ms else None
        return m

    # ── MCTS ──────────────────────────────────────────────────────────────────

    class _Nodo:
        """Nodo del árbol MCTS (clase interna)."""
        __slots__ = ['tablero','jugador','sin_explorar','hijos',
                     'visitas','victorias','padre','movimiento']
        def __init__(self, tablero, jugador, sin_explorar, padre=None, movimiento=None):
            self.tablero      = tablero
            self.jugador      = jugador        # jugador que mueve desde este nodo
            self.sin_explorar = sin_explorar   # movimientos aún no expandidos
            self.hijos        = []
            self.visitas      = 0
            self.victorias    = 0.0
            self.padre        = padre
            self.movimiento   = movimiento     # acción que llevó a este nodo

        def uct(self, C):
            """
            Fórmula UCT (Upper Confidence Bound for Trees):
              tasa_victoria + C × √( ln(visitas_padre) / visitas_nodo )
            C controla el balance exploración/explotación.
            """
            if self.visitas == 0:
                return float('inf')
            return (self.victorias / self.visitas +
                    C * math.sqrt(math.log(self.padre.visitas) / self.visitas))

    def mcts(self, iterations=1000, C=1.414, time_limit=1.9):
        """
        Búsqueda por Árbol de Monte Carlo (MCTS) con política UCT.

        Cuatro fases por iteración:
          1. SELECCIÓN    – descender el árbol con UCT hasta nodo expandible.
          2. EXPANSIÓN    – agregar un hijo nuevo para un movimiento sin explorar.
          3. SIMULACIÓN   – partida aleatoria hasta estado terminal.
          4. RETROPROPAGACIÓN – propagar resultado hacia la raíz.

        Devuelve el movimiento del hijo más visitado de la raíz (hijo robusto).
        """
        inicio             = time.time()
        self.nodes_explored = 0
        jugador_orig       = self.current_player

        legales = self._fast_legal(self.board, jugador_orig)
        if not legales:
            return None

        raiz = self._Nodo([row[:] for row in self.board], jugador_orig, list(legales))

        while (self.nodes_explored < iterations and
               time.time() - inicio < time_limit):
            self.nodes_explored += 1

            # 1. SELECCIÓN – bajar por el árbol usando UCT
            nodo = raiz
            while not nodo.sin_explorar and nodo.hijos:
                nodo = max(nodo.hijos, key=lambda n: n.uct(C))

            # 2. EXPANSIÓN – crear un hijo nuevo
            if nodo.sin_explorar:
                idx          = random.randrange(len(nodo.sin_explorar))
                mov          = nodo.sin_explorar.pop(idx)
                nuevo_tablero = self._fast_apply(nodo.tablero, mov, nodo.jugador)

                siguiente    = -nodo.jugador
                sig_movs     = self._fast_legal(nuevo_tablero, siguiente)
                if not sig_movs:            # el oponente no tiene movimientos: pasar
                    siguiente = nodo.jugador
                    sig_movs  = self._fast_legal(nuevo_tablero, nodo.jugador)

                hijo = self._Nodo(nuevo_tablero, siguiente, list(sig_movs),
                                  padre=nodo, movimiento=mov)
                nodo.hijos.append(hijo)
                nodo = hijo

            # 3. SIMULACIÓN – partida aleatoria desde el nodo expandido
            resultado = self._fast_playout(nodo.tablero, nodo.jugador, jugador_orig)

            # 4. RETROPROPAGACIÓN – actualizar estadísticas hacia la raíz
            cur = nodo
            while cur is not None:
                cur.visitas   += 1
                cur.victorias += resultado
                cur            = cur.padre

        self.move_time = time.time() - inicio

        if not raiz.hijos:
            return legales[0] if legales else None

        # Hijo robusto: el más visitado (más estable que el de mayor tasa de victoria)
        mejor = max(raiz.hijos, key=lambda n: n.visitas)
        if mejor.visitas > 0:
            self.board_evaluation = mejor.victorias / mejor.visitas * 200 - 100
        return mejor.movimiento

    # ── Operaciones rápidas de tablero para simulaciones MCTS ────────────────

    def _fast_legal(self, tablero, jugador):
        """Movimientos legales operando sobre listas puras (sin crear objetos)."""
        opp   = -jugador
        moves = []
        for r in range(8):
            for c in range(8):
                if tablero[r][c] != self.EMPTY:
                    continue
                for dr, dc in self.DIRS:
                    nr, nc = r + dr, c + dc
                    if not (0 <= nr < 8 and 0 <= nc < 8 and
                            tablero[nr][nc] == opp):
                        continue
                    nr += dr; nc += dc
                    while (0 <= nr < 8 and 0 <= nc < 8 and
                           tablero[nr][nc] == opp):
                        nr += dr; nc += dc
                    if (0 <= nr < 8 and 0 <= nc < 8 and
                            tablero[nr][nc] == jugador):
                        moves.append((r, c)); break
        return moves

    def _fast_apply(self, tablero, mov, jugador):
        """Aplica un movimiento a una copia del tablero y devuelve el nuevo estado."""
        b    = [row[:] for row in tablero]
        r, c = mov
        opp  = -jugador
        b[r][c] = jugador
        for dr, dc in self.DIRS:
            linea = []
            nr, nc = r + dr, c + dc
            while (0 <= nr < 8 and 0 <= nc < 8 and b[nr][nc] == opp):
                linea.append((nr, nc)); nr += dr; nc += dc
            if (linea and 0 <= nr < 8 and 0 <= nc < 8 and
                    b[nr][nc] == jugador):
                for fr, fc in linea:
                    b[fr][fc] = jugador
        return b

    def _fast_playout(self, tablero, jugador, jugador_orig):
        """
        Simulación aleatoria hasta estado terminal.
        Retorna 1.0 / 0.5 / 0.0 según victoria, empate o derrota del jugador original.
        """
        b   = [row[:] for row in tablero]
        cur = jugador
        for _ in range(64):
            ms = self._fast_legal(b, cur)
            if not ms:
                cur = -cur
                if not self._fast_legal(b, cur):
                    break   # ambos sin movimientos: fin del juego
                continue
            b   = self._fast_apply(b, random.choice(ms), cur)
            cur = -cur
        negras = sum(b[r][c] == self.BLACK for r in range(8) for c in range(8))
        blancas = sum(b[r][c] == self.WHITE for r in range(8) for c in range(8))
        mias   = negras if jugador_orig == self.BLACK else blancas
        suyas  = blancas if jugador_orig == self.BLACK else negras
        if mias > suyas: return 1.0
        if mias < suyas: return 0.0
        return 0.5

    def get_best_move_mcts(self, iterations=1000, C=1.414, time_limit=1.9):
        """Envoltorio de MCTS con medición de rendimiento."""
        self.nodes_explored = 0
        mov = self.mcts(iterations, C, time_limit)
        return mov