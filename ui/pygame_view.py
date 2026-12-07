import pygame

from config import BOARD_SIZE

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


def main():
    pygame.init()
    screen = pygame.display.set_mode(WINDOW_SIZE)
    pygame.display.set_caption("BattleMAX")
    font = pygame.font.Font(None, 28)
    clock = pygame.time.Clock()
    running = True

    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
        screen.fill("#142633")
        draw_board(screen, font, "Your fleet", MARGIN)
        draw_board(screen, font, "Your shots", MARGIN + BOARD_WIDTH + GAP)
        pygame.display.flip()
        clock.tick(30)
    pygame.quit()


if __name__ == "__main__":
    main()