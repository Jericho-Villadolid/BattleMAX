"""Shared pixel-art panels for the desktop screens."""

import pygame

from config import FLEET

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
    "Genetic": ("Genetic Algorithm", "Uses evolved targeting weights", "and adapts to your fleet habits."),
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


def settings_layout(size, *, overlay=False):
    width, height = size
    action_count = 3 if overlay else 1
    row_height, row_gap = 44, 10
    action_height, action_gap = 36, 8
    rows_height = 4 * row_height + 3 * row_gap
    actions_height = action_count * action_height + (action_count - 1) * action_gap
    content_height = rows_height + 18 + actions_height
    top = 100 + (height - 100 - content_height) // 2
    rows = tuple(
        pygame.Rect(width // 2 - 256, top + index * (row_height + row_gap), 512, row_height)
        for index in range(4)
    )
    actions = tuple(
        pygame.Rect(width // 2 - 144, rows[-1].bottom + 18 + index * (action_height + action_gap),
                    288, action_height)
        for index in range(action_count)
    )
    return rows + actions


def setting_arrows(row):
    left = pygame.Rect(row.right - 239, row.centery - 13, 26, 26)
    right = pygame.Rect(row.right - 39, row.centery - 13, 26, 26)
    return left, right


def volume_track(row):
    left, _ = setting_arrows(row)
    return pygame.Rect(left.right + 10, row.centery - 4, 112, 8)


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
        panel_top = 33
        panel_bottom = max(row.bottom for row in rows) + 16
        panel = pygame.Rect(80, panel_top, screen.get_width() - 160, panel_bottom - panel_top)
        pygame.draw.rect(screen, PANEL, panel)
        pygame.draw.rect(screen, EDGE, panel, width=1)
        pygame.draw.rect(screen, TEAL, (panel.x, panel.y, panel.width, 2))
        heading = "Game Options"
        actions = ("Back", "Return to Main Menu", "Exit Game")
    title = title_font.render(heading, False, TEXT)
    screen.blit(title, title.get_rect(center=(screen.get_width() // 2, rows[0].top - 42)))
    for index, row in enumerate(rows[:4]):
        pygame.draw.rect(screen, PANEL, row)
        pygame.draw.rect(screen, AMBER if selected == index else EDGE, row, width=2 if selected == index else 1)
        label = ("Music", "Sound effects", "Motion", "Display mode")[index]
        text = heading_font.render(label, False, TEXT)
        screen.blit(text, text.get_rect(midleft=(row.x + 16, row.centery)))
        left, right = setting_arrows(row)
        if index < 2:
            value = volumes[("music", "sfx")[index]]
            track = volume_track(row)
            pygame.draw.rect(screen, INSET, track)
            if value:
                fill = track.copy()
                fill.width = round(track.width * value / 100)
                pygame.draw.rect(screen, TEAL, fill)
            value_text = hud_font.render(f"{value}%", False, TEXT)
            screen.blit(value_text, value_text.get_rect(midright=(right.left - 10, row.centery)))
            symbols = ("-", "+")
        else:
            value = ("Reduced" if reduced else "Full") if index == 2 else display_mode
            text = hud_font.render(value, False, TEAL)
            center_x = (left.right + right.left) // 2
            screen.blit(text, text.get_rect(center=(center_x, row.centery)))
            symbols = ("<", ">")
        for symbol, button in zip(symbols, (left, right)):
            pygame.draw.rect(screen, INSET, button)
            pygame.draw.rect(screen, AMBER if selected == index else EDGE, button, width=1)
            text = heading_font.render(symbol, False, AMBER)
            screen.blit(text, text.get_rect(center=button.center))
    for index, (label, rect) in enumerate(zip(actions, rows[4:], strict=True), start=4):
        focused = selected == index
        screen.blit(images[focused], rect)
        if focused:
            pygame.draw.rect(screen, AMBER, rect.inflate(6, 6), width=2)
        text = heading_font.render(label, False, NAVY if focused else TEXT)
        screen.blit(text, text.get_rect(center=rect.center))


def draw_menu_icon(screen, rect, color):
    x, y = rect.center
    for dy in (-6, 0, 6):
        pygame.draw.line(screen, color, (x - 8, y + dy), (x + 8, y + dy), 2)


def fleet_roster_rows(panel):
    return tuple(
        pygame.Rect(panel.x + 12, panel.y + 72 + index * 43, panel.width - 24, 36)
        for index in range(len(SHIP_LABELS))
    )


def draw_manifest(screen, panel, heading_font, hud_font, placements, selected, opponent, pointer):
    pygame.draw.rect(screen, PANEL, panel)
    pygame.draw.rect(screen, EDGE, panel, width=1)
    screen.blit(heading_font.render("Fleet roster", False, TEXT), (panel.x + 15, panel.y + 13))
    screen.blit(hud_font.render(f"Opponent: {opponent.title()}", False, MUTED), (panel.x + 15, panel.y + 42))
    screen.blit(hud_font.render(f"Opponent: {opponent.title()}", False, MUTED), (panel.x + 15, panel.y + 42))
    for index, (name, row) in enumerate(zip(SHIP_LABELS, fleet_roster_rows(panel))):
        placed = index in placements
        focused = index == selected
        hovered = row.collidepoint(pointer)
        pygame.draw.rect(screen, PANEL if hovered else INSET, row)
        pygame.draw.rect(screen, AMBER if focused else TEAL if hovered else EDGE, row, width=1)
        text = hud_font.render(name, False, TEXT if focused or placed or hovered else MUTED)
        screen.blit(text, text.get_rect(midleft=(row.x + 10, row.centery)))
        for cell in range(FLEET[index]):
            pygame.draw.rect(
                screen, TEAL if placed else EDGE,
                (row.x + 150 + cell * 8, row.centery - 3, 6, 6),
            )
        label = "Retrieve" if placed and hovered else "Placed" if placed else "Selected" if focused else "Place"
        color = TEAL if placed or hovered else AMBER if focused else MUTED
        text = hud_font.render(label, False, color)
        screen.blit(text, text.get_rect(midright=(row.right - 9, row.centery)))
    hint = hud_font.render("Click to select or retrieve a ship.", False, MUTED)
    screen.blit(hint, (panel.x + 15, panel.bottom - 24))


def draw_battle_status(screen, panel, heading_font, hud_font, status, detail, accent):
    pygame.draw.rect(screen, INSET, panel)
    pygame.draw.rect(screen, EDGE, panel, width=1)
    pygame.draw.rect(screen, accent, (panel.left, panel.top, 3, panel.height))
    screen.blit(heading_font.render(status, False, accent), (panel.x + 13, panel.y + 7))
    if detail:
        screen.blit(hud_font.render(detail, False, MUTED), (panel.x + 13, panel.y + 34))
