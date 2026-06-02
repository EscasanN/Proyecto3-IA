"""
OthelloVisualizer: Interfaz gráfica (GUI) con Pygame para el proyecto de Othello.

Modos de juego:
  - Humano vs Humano
  - Humano vs IA
  - IA vs IA
  - Torneo (20 partidas automáticas)

Algoritmos de IA disponibles:
  Alpha-Beta (profundización iterativa) | Expectimax | MCTS (UCT)

Dificultades: Fácil / Medio / Difícil  (controla profundidad o iteraciones)
"""

import pygame
import sys
import threading
import time

from game_engine import OthelloEngine

# ── Constantes de layout ──────────────────────────────────────────────────────
W, H        = 920, 660      # tamaño de ventana
BOARD_PX    = 560           # tablero 560×560 píxeles
CELL        = BOARD_PX // 8 # 70 px por celda
BX, BY      = 20, 50        # esquina superior-izquierda del tablero
SX          = BX + BOARD_PX + 25   # inicio del panel lateral
SW          = W - SX - 10          # ancho del panel lateral

# ── Paleta de colores ─────────────────────────────────────────────────────────
C_BG        = (15,  20,  40)
C_TABLERO   = (34,  85,  34)
C_GRILLA    = (20,  60,  20)
C_NEGRA     = (25,  25,  25)
C_BLANCA    = (235, 235, 235)
C_PISTA     = (120, 210, 120)   # indicador de movimiento legal
C_ULTIMO    = (255, 220,  50)   # última jugada
C_TEXTO     = (220, 220, 220)
C_TENUE     = (140, 140, 160)
C_ACENTO    = (80,  160, 255)
C_ORO       = (255, 200,   0)
C_BTN       = (35,  70, 115)
C_BTN_HOV   = (55, 100, 155)
C_BTN_SEL   = (70, 130, 200)
C_PANEL     = (18,  28,  55)
C_BORDE     = (40,  60, 100)


# ── Caché de fuentes (inicializado tras pygame.init) ──────────────────────────
_fuentes: dict = {}

def _fuente(tam: int, negrita: bool = False) -> pygame.font.Font:
    """Devuelve fuente cacheada para evitar recrearla en cada frame."""
    clave = (tam, negrita)
    if clave not in _fuentes:
        _fuentes[clave] = pygame.font.SysFont('Segoe UI', tam, negrita)
    return _fuentes[clave]


# ── Widget de botón ───────────────────────────────────────────────────────────

class Boton:
    def __init__(self, rect, etiqueta, tam_fuente=18, seleccionado=False):
        self.rect        = pygame.Rect(rect)
        self.etiqueta    = etiqueta
        self.tam_fuente  = tam_fuente
        self.seleccionado = seleccionado

    def dibujar(self, surf):
        mx, my = pygame.mouse.get_pos()
        encima = self.rect.collidepoint(mx, my)
        col = C_BTN_SEL if self.seleccionado else (C_BTN_HOV if encima else C_BTN)
        pygame.draw.rect(surf, col,      self.rect, border_radius=7)
        pygame.draw.rect(surf, C_ACENTO, self.rect, 1, border_radius=7)
        txt = _fuente(self.tam_fuente).render(self.etiqueta, True, C_TEXTO)
        surf.blit(txt, txt.get_rect(center=self.rect.center))

    def presionado(self, evento):
        """Devuelve True si el evento es un clic izquierdo sobre este botón."""
        return (evento.type == pygame.MOUSEBUTTONDOWN and
                evento.button == 1 and
                self.rect.collidepoint(evento.pos))


# ── Clase principal del visualizador ─────────────────────────────────────────

class OthelloVisualizer:

    MODOS  = ['Humano vs Humano', 'Humano vs IA', 'IA vs IA']
    ALGOS  = ['Alpha-Beta', 'Expectimax', 'MCTS']
    DIFS   = ['Facil', 'Medio', 'Dificil']

    # Parámetros por algoritmo y dificultad
    # Alpha-Beta/Expectimax → profundidad máxima de búsqueda
    # MCTS → número de iteraciones (simulaciones)
    PARAMS = {
        'Alpha-Beta': {'Facil': 2, 'Medio': 4, 'Dificil': 6},
        'Expectimax': {'Facil': 2, 'Medio': 3, 'Dificil': 4},
        'MCTS':       {'Facil': 200, 'Medio': 700, 'Dificil': 1800},
    }

    def __init__(self):
        pygame.init()
        self.pantalla = pygame.display.set_mode((W, H))
        pygame.display.set_caption('Othello – Búsqueda Adversarial con IA')
        self.reloj    = pygame.time.Clock()

        self.motor = OthelloEngine()

        # Estado de la interfaz
        self.estado  = 'menu'   # menu | jugando | fin_juego | torneo

        # Configuración por defecto
        self.modo      = 'Humano vs IA'
        self.algo_n    = 'Alpha-Beta'   # algoritmo para piezas negras
        self.dif_n     = 'Medio'
        self.algo_b    = 'MCTS'         # algoritmo para piezas blancas
        self.dif_b     = 'Medio'


        # Estado del juego
        self.movs_legales = []
        self.ultimo_mov   = None
        self.ultimas_volt = []
        self.msg_estado   = ''
        self.ia_pensando  = False
        self.datos_ia     = None   # dict con jugada + estadísticas cuando la IA termina
        self._hilo_ia     = None

        # Historial de estadísticas por jugada
        self.log_stats: list = []

        # Torneo
        self.tourn_resultados = {'Negras': 0, 'Blancas': 0, 'Empate': 0}
        self.tourn_partida    = 0
        self.tourn_total      = 20
        self.tourn_activo     = False
        self.tourn_log        = []

        self._crear_botones_menu()

    # ── Layout de botones del menú ────────────────────────────────────────────

    def _crear_botones_menu(self):
        cx = 320   # centro del panel izquierdo
        y  = 270
        self.btn_menu = {
            'hvh':   Boton((cx-140, y,      280, 48), 'Humano vs Humano', 20),
            'hvai':  Boton((cx-140, y+65,   280, 48), 'Humano vs IA',     20),
            'aivai': Boton((cx-140, y+130,  280, 48), 'IA vs IA',         20),
            'tourn': Boton((cx-140, y+195,  280, 48), 'Torneo (20 partidas)', 18),
        }

        # Botones del panel lateral de configuración
        # Layout calculado para que cada etiqueta tenga espacio visible encima
        ax, bw = SX, SW

        # ── Negras ──────────────────────────────────────────────
        # Etiqueta "IA Negras – Algoritmo" ≈ y=55
        yn_algo = 75   # primer botón de algoritmo para negras
        self.btn_algo_n = {a: Boton((ax, yn_algo + i*38, bw, 32), a, 16,
                                     seleccionado=(a == self.algo_n))
                           for i, a in enumerate(self.ALGOS)}

        # Etiqueta "IA Negras – Dificultad" ≈ y=210
        yn_dif = 228   # primer botón de dificultad para negras
        self.btn_dif_n  = {d: Boton((ax, yn_dif + i*34, bw, 28), d, 15,
                                     seleccionado=(d == self.dif_n))
                           for i, d in enumerate(self.DIFS)}

        # ── Blancas ─────────────────────────────────────────────
        # Separador + etiqueta "IA Blancas – Algoritmo" ≈ y=345
        yb_algo = 365  # primer botón de algoritmo para blancas
        self.btn_algo_b = {a: Boton((ax, yb_algo + i*38, bw, 32), a, 16,
                                     seleccionado=(a == self.algo_b))
                           for i, a in enumerate(self.ALGOS)}

        # Etiqueta "IA Blancas – Dificultad" ≈ y=497
        yb_dif = 516   # primer botón de dificultad para blancas
        self.btn_dif_b  = {d: Boton((ax, yb_dif + i*34, bw, 28), d, 15,
                                     seleccionado=(d == self.dif_b))
                           for i, d in enumerate(self.DIFS)}

    def _actualizar_seleccion(self):
        """Sincroniza el estado 'seleccionado' de todos los botones de configuración."""
        for a, b in self.btn_algo_n.items(): b.seleccionado = (a == self.algo_n)
        for d, b in self.btn_dif_n.items():  b.seleccionado = (d == self.dif_n)
        for a, b in self.btn_algo_b.items(): b.seleccionado = (a == self.algo_b)
        for d, b in self.btn_dif_b.items():  b.seleccionado = (d == self.dif_b)

    # ── Iniciar / reiniciar partida ───────────────────────────────────────────

    def _iniciar_partida(self, modo):
        self.modo = modo
        self.motor         = OthelloEngine()
        self.movs_legales  = self.motor.get_legal_moves()
        self.ultimo_mov    = None
        self.ultimas_volt  = []
        self.ia_pensando   = False
        self.datos_ia      = None
        self.log_stats     = []
        self.msg_estado    = 'Turno: Negras'
        self.estado = 'jugando'

        # Si negras son IA, iniciar su cálculo inmediatamente
        if self._es_turno_ia():
            self._solicitar_jugada_ia()

    def _es_turno_ia(self):
        """Devuelve True si el jugador actual es controlado por la IA."""
        cp = self.motor.current_player
        if self.modo == 'Humano vs Humano':
            return False
        if self.modo == 'Humano vs IA':
            return cp == OthelloEngine.WHITE   # blancas son IA
        return True   # IA vs IA o torneo

    # ── Hilo de IA ────────────────────────────────────────────────────────────

    def _solicitar_jugada_ia(self):
        """Lanza la IA en un hilo separado para no bloquear la interfaz."""
        if self.ia_pensando:
            return
        self.ia_pensando = True
        self.datos_ia    = None
        jugador = self.motor.current_player
        algo    = self.algo_n if jugador == OthelloEngine.BLACK else self.algo_b
        dif     = self.dif_n  if jugador == OthelloEngine.BLACK else self.dif_b
        hilo = threading.Thread(target=self._trabajador_ia,
                                args=(algo, dif), daemon=True)
        self._hilo_ia = hilo
        hilo.start()

    def _trabajador_ia(self, algo, dif):
        """Ejecutado en hilo secundario: calcula la jugada y guarda estadísticas."""
        motor_copia = self.motor.copy()
        limite      = 1.9   # límite estricto de 2 segundos por jugada

        if algo == 'Alpha-Beta':
            prof  = self.PARAMS['Alpha-Beta'][dif]
            jugada = motor_copia.get_best_move_alphabeta(prof, limite)
        elif algo == 'Expectimax':
            prof  = self.PARAMS['Expectimax'][dif]
            jugada = motor_copia.get_best_move_expectimax(prof, limite)
        else:   # MCTS
            iters  = self.PARAMS['MCTS'][dif]
            jugada = motor_copia.get_best_move_mcts(iters, 1.414, limite)

        # Guardar resultados para el hilo principal
        self.datos_ia = {
            'jugada':  jugada,
            'algo':    algo,
            'dif':     dif,
            'nodos':   motor_copia.nodes_explored,
            'tiempo':  motor_copia.move_time,
            'eval':    motor_copia.board_evaluation,
        }
        self.ia_pensando = False

    # ── Aplicar movimiento ────────────────────────────────────────────────────

    def _aplicar_movimiento(self, mov):
        """Coloca la pieza, voltea fichas y avanza el turno."""
        jugador = self.motor.current_player
        self.ultimas_volt = self.motor.apply_move(mov, jugador)
        self.ultimo_mov   = mov
        self._avanzar_turno()

    def _avanzar_turno(self):
        """Cambia de jugador, verifica movimientos disponibles y detecta fin del juego."""
        self.motor.current_player = -self.motor.current_player
        self.movs_legales = self.motor.get_legal_moves()

        if self.motor.is_terminal():
            self._terminar_juego()
            return

        if not self.movs_legales:
            # El jugador actual no tiene movimientos: pasa turno automáticamente
            nombre = ('Negras' if self.motor.current_player == OthelloEngine.BLACK
                      else 'Blancas')
            self.msg_estado = f'{nombre} sin movimientos – pasan turno'
            self.motor.current_player = -self.motor.current_player
            self.movs_legales = self.motor.get_legal_moves()
            if not self.movs_legales:
                self._terminar_juego()
                return

        cp     = self.motor.current_player
        nombre = 'Negras' if cp == OthelloEngine.BLACK else 'Blancas'
        self.msg_estado = f'Turno: {nombre}'

        if self._es_turno_ia():
            self._solicitar_jugada_ia()

    def _terminar_juego(self):
        """Determina el ganador y actualiza estadísticas del torneo si aplica."""
        n, b = self.motor.count_pieces()
        if n > b:
            self.msg_estado = f'¡Ganan Negras!  {n} – {b}'
            resultado = 'Negras'
        elif b > n:
            self.msg_estado = f'¡Ganan Blancas!  {n} – {b}'
            resultado = 'Blancas'
        else:
            self.msg_estado = f'¡Empate!  {n} – {b}'
            resultado = 'Empate'

        if self.tourn_activo:
            self.tourn_resultados[resultado] += 1
            self.tourn_log.append(
                f'Partida {self.tourn_partida}: {resultado}  ({n}N – {b}B)')
            self.tourn_partida += 1
            if self.tourn_partida <= self.tourn_total:
                self._iniciar_partida_torneo()
            else:
                self.tourn_activo = False
                self.estado = 'torneo'
        else:
            self.estado = 'fin_juego'

    # ── Torneo ────────────────────────────────────────────────────────────────

    def _iniciar_torneo(self):
        """Configura y arranca el torneo de 20 partidas."""
        self.tourn_resultados = {'Negras': 0, 'Blancas': 0, 'Empate': 0}
        self.tourn_partida    = 1
        self.tourn_activo     = True
        self.tourn_log        = []
        self.estado           = 'jugando'
        self._iniciar_partida_torneo()

    def _iniciar_partida_torneo(self):
        """Reinicia el motor para la siguiente partida del torneo."""
        self.motor        = OthelloEngine()
        self.movs_legales = self.motor.get_legal_moves()
        self.ultimo_mov   = None
        self.ultimas_volt = []
        self.ia_pensando  = False
        self.datos_ia     = None
        self.log_stats    = []
        self.msg_estado   = (f'Torneo {self.tourn_partida}/{self.tourn_total} – '
                             f'Turno: Negras')
        self._solicitar_jugada_ia()   # siempre IA vs IA en torneo

    # ── Helpers de dibujo ─────────────────────────────────────────────────────

    def _texto(self, surf, txt, tam, color, pos, negrita=False, centrado=False):
        """Dibuja texto y devuelve la coordenada Y inferior del texto renderizado."""
        s = _fuente(tam, negrita).render(txt, True, color)
        r = s.get_rect(center=pos) if centrado else s.get_rect(topleft=pos)
        surf.blit(s, r)
        return r.bottom

    def _linea_h(self, surf, y, x1=None, x2=None, color=C_BORDE):
        if x1 is None: x1 = SX
        if x2 is None: x2 = SX + SW
        pygame.draw.line(surf, color, (x1, y), (x2, y))

    # ── Dibujo del tablero ────────────────────────────────────────────────────

    def _dibujar_tablero(self):
        # Fondo verde del tablero
        pygame.draw.rect(self.pantalla, C_TABLERO, (BX, BY, BOARD_PX, BOARD_PX))

        # Líneas de la grilla
        for i in range(9):
            pygame.draw.line(self.pantalla, C_GRILLA,
                             (BX, BY + i*CELL), (BX + BOARD_PX, BY + i*CELL))
            pygame.draw.line(self.pantalla, C_GRILLA,
                             (BX + i*CELL, BY), (BX + i*CELL, BY + BOARD_PX))

        # Puntos de referencia del tablero (estilo go)
        for pr, pc in [(2,2),(2,5),(5,2),(5,5)]:
            pygame.draw.circle(self.pantalla, C_GRILLA,
                               (BX + pc*CELL + CELL//2, BY + pr*CELL + CELL//2), 4)

        # Resaltar la última jugada realizada
        if self.ultimo_mov:
            lr, lc = self.ultimo_mov
            s = pygame.Surface((CELL, CELL), pygame.SRCALPHA)
            s.fill((*C_ULTIMO, 70))
            self.pantalla.blit(s, (BX + lc*CELL, BY + lr*CELL))

        # Pistas de movimientos legales (solo en turno humano)
        if not self._es_turno_ia() and self.estado == 'jugando':
            for hr, hc in self.movs_legales:
                cx = BX + hc*CELL + CELL//2
                cy = BY + hr*CELL + CELL//2
                pygame.draw.circle(self.pantalla, C_PISTA, (cx, cy), CELL//5)

        # Dibujar piezas
        for r in range(8):
            for c in range(8):
                pieza = self.motor.board[r][c]
                if pieza == OthelloEngine.EMPTY:
                    continue
                px  = BX + c*CELL + CELL//2
                py  = BY + r*CELL + CELL//2
                rad = CELL//2 - 5
                # Sombra
                pygame.draw.circle(self.pantalla, (0,0,0), (px+2, py+2), rad)
                col = C_NEGRA if pieza == OthelloEngine.BLACK else C_BLANCA
                pygame.draw.circle(self.pantalla, col, (px, py), rad)
                # Brillo (reflejo)
                brillo = (70,70,70) if pieza == OthelloEngine.BLACK else (255,255,255)
                pygame.draw.circle(self.pantalla, brillo,
                                   (px - rad//3, py - rad//3), rad//4)

        # Marco del tablero
        pygame.draw.rect(self.pantalla, C_ACENTO,
                         (BX-2, BY-2, BOARD_PX+4, BOARD_PX+4), 2)

    # ── Dibujo del panel lateral ──────────────────────────────────────────────

    def _dibujar_panel(self):
        # Fondo del panel
        fondo = pygame.Surface((SW + 14, H), pygame.SRCALPHA)
        fondo.fill((*C_PANEL, 210))
        self.pantalla.blit(fondo, (SX - 7, 0))

        x, y = SX, 8

        # Título
        y = self._texto(self.pantalla, 'OTHELLO', 28, C_ORO, (x, y), negrita=True)
        y += 2

        self._linea_h(self.pantalla, y); y += 8

        # Puntaje
        n, b = self.motor.count_pieces()
        y = self._texto(self.pantalla, 'Puntaje', 16, C_TENUE, (x, y)) + 4
        pygame.draw.circle(self.pantalla, C_NEGRA,  (x+10, y+9), 9)
        pygame.draw.circle(self.pantalla, C_ACENTO, (x+10, y+9), 9, 1)
        y = self._texto(self.pantalla, f'Negras: {n}', 17, C_TEXTO, (x+24, y)) + 2
        pygame.draw.circle(self.pantalla, C_BLANCA, (x+10, y+9), 9)
        pygame.draw.circle(self.pantalla, C_ACENTO, (x+10, y+9), 9, 1)
        y = self._texto(self.pantalla, f'Blancas: {b}', 17, C_TEXTO, (x+24, y)) + 6

        # Jugador actual
        cp    = self.motor.current_player
        nombre = 'NEGRAS' if cp == OthelloEngine.BLACK else 'BLANCAS'
        col   = C_NEGRA  if cp == OthelloEngine.BLACK else C_BLANCA
        pygame.draw.circle(self.pantalla, col,      (x+9, y+9), 9)
        pygame.draw.circle(self.pantalla, C_ACENTO, (x+9, y+9), 9, 1)
        y = self._texto(self.pantalla, nombre, 17, C_TEXTO, (x+22, y)) + 4

        # Mensaje de estado
        self._linea_h(self.pantalla, y); y += 6
        y = self._texto(self.pantalla, self.msg_estado, 14,
                        (200,230,100), (x, y)) + 4

        # Fase del juego
        fase   = self.motor.get_game_phase()
        piezas = self.motor.total_pieces()
        y = self._texto(self.pantalla, f'Fase: {fase}  ({piezas}/64)',
                        14, C_TENUE, (x, y)) + 8

        # ── Estadísticas de IA ──────────────────────────────────────────────
        self._linea_h(self.pantalla, y); y += 6
        y = self._texto(self.pantalla, 'Rendimiento IA', 15, C_ACENTO,
                        (x, y), negrita=True) + 4

        if self.ia_pensando:
            puntos = '.' * (int(time.time()*3) % 4)
            y = self._texto(self.pantalla, f'Pensando{puntos}', 14,
                            (255,210,50), (x, y)) + 4

        if self.log_stats:
            ult = self.log_stats[-1]
            jugador_str = ('Negras' if ult.get('jugador') == OthelloEngine.BLACK
                           else 'Blancas')
            lineas = [
                f"Jugador: {jugador_str}",
                f"Algo:    {ult['algo']} ({ult['dif']})",
                f"Nodos:   {ult['nodos']:,}",
                f"Tiempo:  {ult['tiempo']:.3f} s",
                f"Eval:    {ult['eval']:.1f}",
            ]
            for ln in lineas:
                y = self._texto(self.pantalla, ln, 13, C_TEXTO, (x, y)) + 2
        y += 6

        # Modo de juego
        self._linea_h(self.pantalla, y); y += 6
        y = self._texto(self.pantalla, f'Modo: {self.modo}', 14, C_TENUE, (x, y)) + 3
        if self.modo != 'Humano vs Humano':
            y = self._texto(self.pantalla,
                            f'IA Negras: {self.algo_n} / {self.dif_n}',
                            13, C_TEXTO, (x, y)) + 2
        if self.modo in ('IA vs IA', 'Torneo (20 partidas)'):
            y = self._texto(self.pantalla,
                            f'IA Blancas: {self.algo_b} / {self.dif_b}',
                            13, C_TEXTO, (x, y)) + 2

        # Progreso del torneo
        if self.tourn_activo:
            y += 4
            self._linea_h(self.pantalla, y); y += 6
            y = self._texto(self.pantalla,
                            f'Torneo: {self.tourn_partida-1}/{self.tourn_total}',
                            14, C_ORO, (x, y)) + 3
            res = self.tourn_resultados
            y = self._texto(self.pantalla,
                            f'N {res["Negras"]}  B {res["Blancas"]}  E {res["Empate"]}',
                            13, C_TEXTO, (x, y)) + 2

        # Botón de volver al menú (parte inferior del panel)
        btn_volver = Boton((SX, H-50, SW, 38), '← Volver al Menú', 16)
        btn_volver.dibujar(self.pantalla)

    # ── Dibujo del menú principal ─────────────────────────────────────────────

    def _dibujar_menu(self):
        self.pantalla.fill(C_BG)

        # Divisor vertical entre panel izquierdo y panel de configuración
        pygame.draw.line(self.pantalla, C_BORDE, (SX-10, 0), (SX-10, H))

        # Panel izquierdo: título y botones de modo
        cx = (SX-10)//2
        self._texto(self.pantalla, 'OTHELLO', 52, C_ORO,
                    (cx, 80), negrita=True, centrado=True)
        self._texto(self.pantalla, 'Juegos Adversarios – IA 2026',
                    17, C_TENUE, (cx, 150), centrado=True)
        self._texto(self.pantalla, 'Selecciona el modo de juego', 18, C_TEXTO,
                    (cx, 220), centrado=True)

        for btn in self.btn_menu.values():
            btn.dibujar(self.pantalla)

        # Panel derecho: configuración de IA (posiciones fijas alineadas a los botones)
        x = SX
        self._texto(self.pantalla, 'Configuracion IA', 20, C_ORO,
                    (x, 10), negrita=True)

        # ── Negras ───────────────────────────────────────────────────────────
        self._linea_h(self.pantalla, 52, SX, SX+SW)
        self._texto(self.pantalla, 'IA Negras - Algoritmo', 13, C_TENUE, (x, 56))
        for btn in self.btn_algo_n.values(): btn.dibujar(self.pantalla)
        # btn_algo_n: y = 75, 113, 151

        self._texto(self.pantalla, 'IA Negras - Dificultad', 13, C_TENUE, (x, 208))
        for btn in self.btn_dif_n.values(): btn.dibujar(self.pantalla)
        # btn_dif_n: y = 228, 262, 296

        # ── Blancas ───────────────────────────────────────────────────────────
        self._linea_h(self.pantalla, 338, SX, SX+SW)
        self._texto(self.pantalla, 'IA Blancas - Algoritmo', 13, C_TENUE, (x, 342))
        for btn in self.btn_algo_b.values(): btn.dibujar(self.pantalla)
        # btn_algo_b: y = 365, 403, 441

        self._texto(self.pantalla, 'IA Blancas - Dificultad', 13, C_TENUE, (x, 496))
        for btn in self.btn_dif_b.values(): btn.dibujar(self.pantalla)
        # btn_dif_b: y = 516, 550, 584

    # ── Overlay de fin de juego ───────────────────────────────────────────────

    def _dibujar_fin_juego(self):
        overlay = pygame.Surface((BOARD_PX + 4, 160), pygame.SRCALPHA)
        overlay.fill((10, 15, 35, 210))
        self.pantalla.blit(overlay, (BX-2, BY + BOARD_PX//2 - 80))

        cx = BX + BOARD_PX//2
        self._texto(self.pantalla, 'Fin de Partida', 34, C_ORO,
                    (cx, BY + BOARD_PX//2 - 60), negrita=True, centrado=True)
        self._texto(self.pantalla, self.msg_estado, 22, C_TEXTO,
                    (cx, BY + BOARD_PX//2 - 15), centrado=True)

        self.btn_otra  = Boton((cx-130, BY+BOARD_PX//2+25, 120, 40),
                               'Otra partida', 17)
        self.btn_menu2 = Boton((cx+10,  BY+BOARD_PX//2+25, 120, 40),
                               'Menú', 17)
        self.btn_otra.dibujar(self.pantalla)
        self.btn_menu2.dibujar(self.pantalla)

    # ── Pantalla de resultados del torneo ─────────────────────────────────────

    def _dibujar_torneo(self):
        self.pantalla.fill(C_BG)
        cx = W // 2
        y  = 40
        y = self._texto(self.pantalla, 'Resultados del Torneo', 36, C_ORO,
                        (cx, y), negrita=True, centrado=True) + 20

        res   = self.tourn_resultados
        total = sum(res.values())
        filas = [
            (f"Victorias Negras:  {res['Negras']} / {total}", (160,200,255)),
            (f"Victorias Blancas: {res['Blancas']} / {total}", C_BLANCA),
            (f"Empates:           {res['Empate']} / {total}",  C_TENUE),
        ]
        for txt, col in filas:
            y = self._texto(self.pantalla, txt, 24, col,
                            (cx, y), negrita=True, centrado=True) + 10

        # Configuración utilizada
        y += 10
        for ln in [f'IA Negras: {self.algo_n} ({self.dif_n})',
                   f'IA Blancas: {self.algo_b} ({self.dif_b})']:
            y = self._texto(self.pantalla, ln, 16, C_TENUE, (cx, y), centrado=True) + 5

        # Registro de partidas (últimas 16)
        y += 20
        self._texto(self.pantalla, 'Registro de partidas', 18, C_ACENTO,
                    (cx, y), negrita=True, centrado=True)
        y += 25
        for entrada in self.tourn_log[-16:]:
            col = ((160,200,255) if 'Negras' in entrada else
                   C_BLANCA if 'Blancas' in entrada else C_TENUE)
            y = self._texto(self.pantalla, entrada, 14, col, (cx, y), centrado=True) + 3

        # Botón de regreso
        self.btn_menu_t = Boton((cx-100, H-60, 200, 40), 'Menú Principal', 18)
        self.btn_menu_t.dibujar(self.pantalla)

    # ── Bucle principal de eventos ────────────────────────────────────────────

    def run(self):
        while True:
            self.reloj.tick(60)
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    pygame.quit(); sys.exit()
                if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                    if self.estado in ('jugando', 'fin_juego'):
                        self.estado = 'menu'
                self._manejar_evento(ev)

            self._actualizar()
            self._renderizar()
            pygame.display.flip()

    def _manejar_evento(self, ev):
        """Despacha eventos según el estado actual de la interfaz."""
        if self.estado == 'menu':
            self._eventos_menu(ev)

        elif self.estado == 'jugando':
            # Clic en el tablero: movimiento humano
            if (ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1
                    and not self.ia_pensando and not self.tourn_activo):
                mx, my = ev.pos
                if BX <= mx < BX+BOARD_PX and BY <= my < BY+BOARD_PX:
                    c = (mx - BX) // CELL
                    r = (my - BY) // CELL
                    if (r, c) in self.movs_legales and not self._es_turno_ia():
                        self._aplicar_movimiento((r, c))
            # Botón volver al menú
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                if pygame.Rect(SX, H-50, SW, 38).collidepoint(ev.pos):
                    if not self.tourn_activo:
                        self.estado = 'menu'

        elif self.estado == 'fin_juego':
            if hasattr(self, 'btn_otra')  and self.btn_otra.presionado(ev):
                self._iniciar_partida(self.modo)
            if hasattr(self, 'btn_menu2') and self.btn_menu2.presionado(ev):
                self.estado = 'menu'

        elif self.estado == 'torneo':
            if hasattr(self, 'btn_menu_t') and self.btn_menu_t.presionado(ev):
                self.estado = 'menu'

    def _eventos_menu(self, ev):
        """Maneja clics en el menú principal y panel de configuración."""
        # Botones de modo de juego
        if self.btn_menu['hvh'].presionado(ev):
            self._iniciar_partida('Humano vs Humano')
        if self.btn_menu['hvai'].presionado(ev):
            self._iniciar_partida('Humano vs IA')
        if self.btn_menu['aivai'].presionado(ev):
            self._iniciar_partida('IA vs IA')
        if self.btn_menu['tourn'].presionado(ev):
            self.modo = 'IA vs IA'
            self._iniciar_torneo()

        # Selección de algoritmo para negras
        for a, btn in self.btn_algo_n.items():
            if btn.presionado(ev):
                self.algo_n = a; self._actualizar_seleccion()
        # Selección de dificultad para negras
        for d, btn in self.btn_dif_n.items():
            if btn.presionado(ev):
                self.dif_n = d;  self._actualizar_seleccion()
        # Selección de algoritmo para blancas
        for a, btn in self.btn_algo_b.items():
            if btn.presionado(ev):
                self.algo_b = a; self._actualizar_seleccion()
        # Selección de dificultad para blancas
        for d, btn in self.btn_dif_b.items():
            if btn.presionado(ev):
                self.dif_b = d;  self._actualizar_seleccion()

    def _actualizar(self):
        """Verifica si la IA terminó de calcular y aplica su jugada."""
        if self.estado != 'jugando':
            return
        if not self.ia_pensando and self.datos_ia is not None:
            datos = self.datos_ia
            self.datos_ia = None
            datos['jugador'] = self.motor.current_player
            self.log_stats.append(datos)
            if datos['jugada'] is not None:
                self._aplicar_movimiento(datos['jugada'])
            else:
                # IA sin movimientos: avanzar turno manualmente
                self._avanzar_turno()

    def _renderizar(self):
        """Dibuja el frame actual según el estado del juego."""
        self.pantalla.fill(C_BG)

        if self.estado == 'menu':
            self._dibujar_menu()

        elif self.estado == 'jugando':
            # Etiquetas de columnas y filas
            for i in range(8):
                self._texto(self.pantalla, str(i+1), 13, C_TENUE,
                            (BX - 16, BY + i*CELL + CELL//2 - 7))
                self._texto(self.pantalla, chr(ord('A')+i), 13, C_TENUE,
                            (BX + i*CELL + CELL//2 - 5, BY - 18))
            self._dibujar_tablero()
            self._dibujar_panel()

        elif self.estado == 'fin_juego':
            for i in range(8):
                self._texto(self.pantalla, str(i+1), 13, C_TENUE,
                            (BX - 16, BY + i*CELL + CELL//2 - 7))
                self._texto(self.pantalla, chr(ord('A')+i), 13, C_TENUE,
                            (BX + i*CELL + CELL//2 - 5, BY - 18))
            self._dibujar_tablero()
            self._dibujar_panel()
            self._dibujar_fin_juego()

        elif self.estado == 'torneo':
            self._dibujar_torneo()