import pygame

from config import BOARD_SIZE, FLEET
from game.board import Board

CELL_SIZE = 32
BOARD_WIDTH = BOARD_SIZE * CELL_SIZE
MARGIN = 32
GAP = 48
GRID_TOP = 64
WINDOW_SIZE = (2 * MARGIN + 2 * BOARD_WIDTH + GAP, GRID_TOP + BOARD_WIDTH + MARGIN)


def draw_board(screen, font, title, left):
    label = font.render(title, True, "white")
    screen.blit(label, (left, GRID_TOP - label.get_height() - 8))

    for row in range(BOARD_SIZE):
        for col in range(BOARD_SIZE):
            x = left + col * CELL_SIZE
            y = GRID_TOP + row * CELL_SIZE
            pygame.draw.rect(screen, "#68849a", (x, y, CELL_SIZE, CELL_SIZE), 1)


def cell_at(position, left):
    x, y = position
    col = (x - left) // CELL_SIZE
    row = (y - GRID_TOP) // CELL_SIZE
    if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE:
        return row, col
    return None


def main():
    pygame.init()
    screen = pygame.display.set_mode(WINDOW_SIZE)
    pygame.display.set_caption("BattleMAX")
    font = pygame.font.Font(None, 28)
    clock = pygame.time.Clock()

    player_board = Board()
    direction = "H"
    feedback = ""
    running = True

    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_r:
                if not player_board.fleet_ready:
                    direction = "V" if direction == "H" else "H"
                    feedback = ""
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                cell = cell_at(event.pos, MARGIN)
                if cell is not None and not player_board.fleet_ready:
                    if player_board.place_ship(cell, direction):
                        feedback = ""
                    else:
                        feedback = "Ship must fit without overlap. "

        screen.fill("#142633")
        draw_board(screen, font, "Your fleet", MARGIN)
        draw_board(screen, font, "Your shots", MARGIN + BOARD_WIDTH + GAP)

        for row, col in player_board.occupied_cells:
            x = MARGIN + col * CELL_SIZE
            y = GRID_TOP + row * CELL_SIZE
            pygame.draw.rect(screen, "#69b9ae", (x + 2, y + 2, CELL_SIZE - 4, CELL_SIZE - 4))

        if player_board.fleet_ready:
            status = "Fleet ready"
        else:
            length = FLEET[len(player_board.ships)]
            status = f"{feedback}Place length {length} ({direction}) | R to rotate"

        pygame.display.set_caption(f"BattleMAX | {status}")
        pygame.display.flip()
        clock.tick(30)

    pygame.quit()


if __name__ == "__main__":
    main()