import pygame

from config import BOARD_SIZE

CELL_SIZE = 32
GRID_SIZE = BOARD_SIZE * CELL_SIZE
MARGIN = 24
GRID_TOP = 64

FLEET_GRID = pygame.Rect(MARGIN, GRID_TOP, GRID_SIZE, GRID_SIZE)
TARGET_GRID = FLEET_GRID.move(GRID_SIZE + MARGIN, 0)
WINDOW_SIZE = (TARGET_GRID.right + MARGIN, FLEET_GRID.bottom + MARGIN)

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


def draw_grid(screen, font, grid, title):
    label = font.render(title, True, TEXT_COLOR)
    screen.blit(label, (grid.left, grid.top - label.get_height() - 12))

    for row in range(BOARD_SIZE):
        for col in range(BOARD_SIZE):
            rect = cell_rect(grid, row, col)
            pygame.draw.rect(screen, WATER_COLOR, rect)
            pygame.draw.rect(screen, GRID_COLOR, rect, width=1)


def main():
    pygame.init()
    try:
        screen = pygame.display.set_mode(WINDOW_SIZE)
        pygame.display.set_caption("BattleMAX")
        font = pygame.font.Font(None, 30)
        clock = pygame.time.Clock()

        while True:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return

            screen.fill(BACKGROUND_COLOR)
            draw_grid(screen, font, FLEET_GRID, "Your fleet")
            draw_grid(screen, font, TARGET_GRID, "Targeting grid")
            pygame.display.flip()
            clock.tick(60)
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()