"""
Punto de entrada del proyecto Othello – IA Adversarial 2026.

Ejecución:
    python main.py

Requisito: pip install pygame
"""

from game_visualizer import OthelloVisualizer


def main():
    visualizador = OthelloVisualizer()
    visualizador.run()


if __name__ == '__main__':
    main()