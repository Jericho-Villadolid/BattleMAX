from random import Random

import pygame

from config import BOARD_SIZE, FLEET
from game.board import Board
from game.placement import build_random_board

CELL_SIZE = 32
GRID_SIZE = BOARD_SIZE * CELL_SIZE
MARGIN = 24
GRID_TOP = 64

FLEET_GRID = pygame.Rect(MARGIN, GRID_TOP, GRID_SIZE, GRID_SIZE)
TARGET_GRID = FLEET_GRID.move(GRID_SIZE + MARGIN, 0)
WINDOW_SIZE = (TARGET_GRID.right + MARGIN, FLEET_GRID.bottom + 88)
SHIP_COLOR = (54, 146, 123)
BACKGROUND_COLOR = (17, 27, 43)
WATER_COLOR = (28, 57, 79)
GRID_COLOR = (79, 112, 135)
TEXT_COLOR = (239, 246, 252)


def cell_rect(grid, row, col):
    return pygame.Rect(
        grid.left + col * CELL_SIZE,
        grid.top + row * CELL_SIZE,
        CELL_SIZE,
        CELL_SIZE,
    )


def draw_grid(screen, font, grid, title, occupied_cells=frozenset()):
    label = font.render(title, True, TEXT_COLOR)
    screen.blit(label, (grid.left, grid.top - label.get_height() - 12))

    for row in range(BOARD_SIZE):
        for col in range(BOARD_SIZE):
            rect = cell_rect(grid, row, col)
            color = SHIP_COLOR if (row, col) in occupied_cells else WATER_COLOR
            pygame.draw.rect(screen, color, rect)
            pygame.draw.rect(screen, GRID_COLOR, rect, width=1)


def main():
    pygame.init()
    try:
        screen = pygame.display.set_mode(WINDOW_SIZE)
        pygame.display.set_caption("BattleMAX")
        font = pygame.font.Font(None, 30)
        clock = pygame.time.Clock()

        placement_rng = Random()
        player_board = Board()
        direction = "H"
        placement_error = ""

        while True:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return

                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_SPACE and not player_board.fleet_ready:
                        direction = "V" if direction == "H" else "H"
                        placement_error = ""
                    elif event.key == pygame.K_r:
                        player_board = build_random_board(placement_rng)
                        placement_error = ""
                    elif event.key == pygame.K_c:
                        player_board = Board()
                        direction = "H"
                        placement_error = ""

                if (
                    event.type == pygame.MOUSEBUTTONDOWN
                    and event.button == 1
                    and not player_board.fleet_ready
                    and FLEET_GRID.collidepoint(event.pos)
                ):
                    x, y = event.pos
                    row = (y - FLEET_GRID.top) // CELL_SIZE
                    col = (x - FLEET_GRID.left) // CELL_SIZE

                    if player_board.place_ship((row, col), direction):
                        placement_error = ""
                    else:
                        placement_error = "Keep the ship on the grid and clear of other ships."

            if player_board.fleet_ready:
                status = "Fleet ready."
            elif placement_error:
                status = placement_error
            else:
                length = FLEET[len(player_board.ships)]
                orientation = "horizontal" if direction == "H" else "vertical"
                status = f"Click to place a length-{length} ship ({orientation})."

            screen.fill(BACKGROUND_COLOR)
            draw_grid(screen, font, FLEET_GRID, "Your fleet", player_board.occupied_cells)
            draw_grid(screen, font, TARGET_GRID, "Targeting grid")
            screen.blit(
                font.render(status, True, TEXT_COLOR),
                (MARGIN, FLEET_GRID.bottom + 16),
            )
            screen.blit(
                font.render("Space to rotate   |   R to randomize   |   C to clear", True, TEXT_COLOR),
                (MARGIN, FLEET_GRID.bottom + 48),
            )
            pygame.display.flip()
            clock.tick(60)
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()