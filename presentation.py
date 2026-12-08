"""Shared pixel-art panels for the desktop screens."""

import pygame

NAVY = (17, 27, 43)
PANEL = (22, 42, 58)
INSET = (16, 32, 46)
EDGE = (60, 92, 111)
TEXT = (239, 246, 252)
MUTED = (158, 185, 198)
AMBER = (255, 197, 97)
TEAL = (117, 213, 202)
CORAL = (255, 130, 126)

OPPONENT_DETAILS = {
    "Random": ("Random", "Picks from untried cells.", "A good first match."),
    "Greedy": ("Greedy", "Chooses the most likely hit", "based on possible fleets."),
    "Expectimax": ("Expectimax", "Looks ahead at possible", "shot outcomes."),
    "Back": ("Main menu", "Return to the title screen.", ""),
}
SHIP_LABELS = ("Aircraft carrier", "Battleship", "Cruiser", "Submarine", "Patrol boat")


def make_backdrop(size, tile, carrier=None):
    """Compose the title backdrop from art already in the game."""
    backdrop = pygame.Surface(size).convert()
    backdrop.fill(NAVY)
    area = pygame.Rect(274, 25, size[0] - 300, size[1] - 50)
    pygame.draw.rect(backdrop, INSET, area)
    chart = area.inflate(-18, -20)
    for x in range(chart.left + 14, chart.right, 24):
        pygame.draw.line(backdrop, (35, 61, 76), (x, chart.top), (x, chart.bottom - 1))
    for y in range(chart.top + 6, chart.bottom, 24):
        pygame.draw.line(backdrop, (35, 61, 76), (chart.left, y), (chart.right - 1, y))

    if carrier is not None:
        sea = pygame.Rect(0, 0, 352, 160)
        sea.center = area.center
        clip = backdrop.get_clip()
        backdrop.set_clip(sea)
        for x in range(sea.left, sea.right, tile.get_width()):
            for y in range(sea.top, sea.bottom, tile.get_height()):
                backdrop.blit(tile, (x, y))
        backdrop.set_clip(clip)
        pygame.draw.rect(backdrop, EDGE, sea, width=1)
        ship = pygame.transform.scale(carrier, (carrier.get_width() * 2, carrier.get_height() * 2))
        backdrop.blit(ship, ship.get_rect(center=sea.center))
    for x in (chart.left, chart.right - 11):
        for y in (chart.top, chart.bottom - 11):
            pygame.draw.rect(backdrop, TEAL, (x, y, 11, 11), width=1)
    return backdrop


def draw_opponent_details(screen, heading_font, hud_font, selected_label):
    area = pygame.Rect(294, 177, screen.get_width() - 332, 170)
    pygame.draw.rect(screen, PANEL, area)
    pygame.draw.rect(screen, EDGE, area, width=1)
    pygame.draw.rect(screen, TEAL, (area.left, area.top, area.width, 2))
    title, first, second = OPPONENT_DETAILS[selected_label]
    screen.blit(heading_font.render(title, False, TEXT), (area.x + 20, area.y + 24))
    for index, line in enumerate((first, second)):
        screen.blit(hud_font.render(line, False, MUTED), (area.x + 20, area.y + 66 + index * 25))


def volume_track(row):
    return pygame.Rect(row.centerx - 22, row.centery - 4, 150, 8)


def draw_settings(
    screen, title_font, hud_font, heading_font, rows, selected, volumes, reduced, images,
    display_mode, *, backdrop=None,
):
    if backdrop is None:
        screen.fill(NAVY)
        heading = "Settings"
        actions = ("Back",)
    else:
        screen.blit(backdrop, (0, 0))
        shade = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        shade.fill((8, 17, 28, 180))
        screen.blit(shade, (0, 0))
        panel = pygame.Rect(80, 33, screen.get_width() - 160, 442)
        pygame.draw.rect(screen, PANEL, panel)
        pygame.draw.rect(screen, EDGE, panel, width=1)
        pygame.draw.rect(screen, TEAL, (panel.x, panel.y, panel.width, 2))
        heading = "Game Options"
        actions = ("Return to Main Menu", "Exit Game")
    title = title_font.render(heading, False, TEXT)
    screen.blit(title, title.get_rect(center=(screen.get_width() // 2, 75)))
    for index, row in enumerate(rows[:4]):
        pygame.draw.rect(screen, PANEL, row)
        pygame.draw.rect(screen, AMBER if selected == index else EDGE, row, width=2 if selected == index else 1)
        label = ("Music", "Sound effects", "Motion", "Display mode")[index]
        screen.blit(heading_font.render(label, False, TEXT), (row.x + 16, row.y + 11))
        if index < 2:
            value = volumes[("music", "sfx")[index]]
            track = volume_track(row)
            pygame.draw.rect(screen, INSET, track)
            if value:
                fill = track.copy()
                fill.width = round(track.width * value / 100)
                pygame.draw.rect(screen, TEAL, fill)
            value_text = hud_font.render(f"{value}%", False, TEXT)
            screen.blit(value_text, value_text.get_rect(midright=(row.right - 37, row.centery)))
            for sign, x in (("-", row.centerx - 49), ("+", row.right - 17)):
                mark = heading_font.render(sign, False, AMBER)
                screen.blit(mark, mark.get_rect(center=(x, row.centery)))
        elif index == 2:
            text = hud_font.render("Reduced" if reduced else "Full", False, TEAL)
            screen.blit(text, text.get_rect(midright=(row.right - 17, row.centery)))
        else:
            text = hud_font.render(display_mode, False, TEAL)
            screen.blit(text, text.get_rect(center=(row.right - 88, row.centery)))
            for arrow, x in (("<", row.right - 159), (">", row.right - 17)):
                text = heading_font.render(arrow, False, AMBER)
                screen.blit(text, text.get_rect(center=(x, row.centery)))
    for index, (label, rect) in enumerate(zip(actions, rows[4:], strict=True), start=4):
        focused = selected == index
        screen.blit(images[focused], rect)
        if focused:
            pygame.draw.rect(screen, AMBER, rect.inflate(6, 6), width=2)
        text = heading_font.render(label, False, NAVY if focused else TEXT)
        screen.blit(text, text.get_rect(center=rect.center))


def draw_control_icon(screen, rect, icon, color):
    x, y = rect.center
    if icon == "Menu":
        for dy in (-6, 0, 6):
            pygame.draw.line(screen, color, (x - 8, y + dy), (x + 8, y + dy), 2)
    else:
        pygame.draw.lines(screen, color, False, (
            (x - 8, y - 3), (x + 2, y - 3), (x + 6, y),
            (x + 6, y + 4), (x + 2, y + 7), (x - 3, y + 7),
        ), 2)
        pygame.draw.lines(screen, color, False, (
            (x - 3, y - 8), (x - 8, y - 3), (x - 3, y + 2),
        ), 2)


def draw_manifest(screen, panel, heading_font, hud_font, thumbnails, placed, opponent):
    pygame.draw.rect(screen, PANEL, panel)
    pygame.draw.rect(screen, EDGE, panel, width=1)
    screen.blit(heading_font.render("Fleet roster", False, TEXT), (panel.x + 15, panel.y + 13))
    screen.blit(hud_font.render(f"Opponent: {opponent.title()}", False, MUTED), (panel.x + 15, panel.y + 42))
    for index, name in enumerate(SHIP_LABELS):
        row = pygame.Rect(panel.x + 12, panel.y + 72 + index * 43, panel.width - 24, 36)
        next_ship = index == placed
        pygame.draw.rect(screen, INSET, row)
        pygame.draw.rect(screen, AMBER if next_ship else EDGE, row, width=1)
        sprite = thumbnails[index]
        screen.blit(sprite, sprite.get_rect(midleft=(row.x + 8, row.centery)))
        text = hud_font.render(name, False, TEXT if index <= placed else MUTED)
        screen.blit(text, text.get_rect(midleft=(row.x + 94, row.centery)))
        marker = "OK" if index < placed else ">" if next_ship else "-"
        text = hud_font.render(marker, False, TEAL if index < placed else AMBER if next_ship else MUTED)
        screen.blit(text, text.get_rect(midright=(row.right - 8, row.centery)))


def draw_battle_status(screen, panel, heading_font, hud_font, status, detail, accent):
    pygame.draw.rect(screen, INSET, panel)
    pygame.draw.rect(screen, EDGE, panel, width=1)
    pygame.draw.rect(screen, accent, (panel.left, panel.top, 3, panel.height))
    screen.blit(heading_font.render(status, False, accent), (panel.x + 13, panel.y + 7))
    if detail:
        screen.blit(hud_font.render(detail, False, MUTED), (panel.x + 13, panel.y + 34))


def draw_pause(screen, frozen_screen, heading_font, hud_font, resume_rect, resume_image):
    screen.blit(frozen_screen, (0, 0))
    shade = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
    shade.fill((8, 17, 28, 175))
    screen.blit(shade, (0, 0))
    panel = pygame.Rect(0, 0, 320, 164)
    panel.center = (screen.get_width() // 2, resume_rect.centery - 33)
    pygame.draw.rect(screen, PANEL, panel)
    pygame.draw.rect(screen, AMBER, panel, width=2)
    heading = heading_font.render("Paused", False, TEXT)
    screen.blit(heading, heading.get_rect(center=(panel.centerx, panel.top + 30)))
    hint = hud_font.render("Esc or Enter to resume", False, MUTED)
    screen.blit(hint, hint.get_rect(center=(panel.centerx, panel.top + 62)))
    screen.blit(resume_image, resume_rect)
    label = heading_font.render("Resume", False, NAVY)
    screen.blit(label, label.get_rect(center=resume_rect.center))
