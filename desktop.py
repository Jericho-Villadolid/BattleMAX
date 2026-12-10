import json
from math import sin, tau
import os
import os
from pathlib import Path
from random import Random
import re
import sys
import sys
from tempfile import NamedTemporaryFile
from time import perf_counter
from time import perf_counter
from concurrent.futures import ThreadPoolExecutor
import logging
import threading

import pygame

from config import BOARD_SIZE, FLEET
from game.board import Board, can_place_ship, ship_cells
from game.placement import build_random_board
from ai.random_policy import choose_random_shot
from game.engine import Match
from fleet_visuals import FleetVisuals
from game_display import DISPLAY_MODES, GameDisplay, configure_windows_dpi
import presentation
from argparse import ArgumentParser
from ai.density_policy import choose_density_shot
from ai.expectimax_policy import ExpectimaxPolicy
from ai.genetic_persistence import GeneticStateStore
from ai.greedy_policy import GreedyPolicy
from game.user_paths import settings_file_path as _user_settings_file_path

CELL_SIZE = 32
ASSET_DIR = Path(__file__).resolve().parent / "assets"
MUSIC_DIR = ASSET_DIR / "audio" / "music"
MENU_MUSIC = MUSIC_DIR / "menu_theme.wav"
BATTLE_MUSIC = MUSIC_DIR / "battle_theme.wav"
RESULT_MUSIC = {
    "victory": MUSIC_DIR / "victory_theme.wav",
    "defeat": MUSIC_DIR / "defeat_theme.wav",
}
# Sprite sheet, frame count, milliseconds per frame, WAV, next-shot delay.
SHOT_EFFECTS = {
    "miss": ("water-splash.png", 9, 50, "shot_miss.wav", 300),
    "hit": ("hit-spark.png", 6, 55, "shot_hit.wav", 180),
    "sunk": ("explosion.png", 10, 70, "ship_sunk.wav", 400),
}
GRID_SIZE = BOARD_SIZE * CELL_SIZE
MARGIN = 24
GRID_TOP = 64

FLEET_GRID = pygame.Rect(MARGIN, GRID_TOP, GRID_SIZE, GRID_SIZE)
TARGET_GRID = FLEET_GRID.move(GRID_SIZE + MARGIN, 0)
WINDOW_SIZE = (TARGET_GRID.right + MARGIN, FLEET_GRID.bottom + 133)
BACKGROUND_COLOR = (17, 27, 43)
WATER_COLOR = (28, 57, 79)
GRID_COLOR = (57, 89, 113)
TEXT_COLOR = (239, 246, 252)
MISS_COLOR = (201, 218, 230)
HIT_COLOR = (255, 113, 104)
SUNK_COLOR = (255, 197, 97)


def cell_rect(grid, row, col):
    return pygame.Rect(
        grid.left + col * CELL_SIZE,
        grid.top + row * CELL_SIZE,
        CELL_SIZE,
        CELL_SIZE,
    )


def load_shot_frames(filename, frame_count):
    path = ASSET_DIR / "graphics" / "effects" / filename
    strip = pygame.image.load(str(path)).convert_alpha()
    expected_size = (frame_count * CELL_SIZE, CELL_SIZE)
    if strip.get_size() != expected_size:
        raise ValueError(f"Expected a {expected_size} sprite strip in {path}")

    return [
        strip.subsurface((index * CELL_SIZE, 0, CELL_SIZE, CELL_SIZE))
        for index in range(frame_count)
    ]


def build_board_surface():
    path = ASSET_DIR / "graphics" / "boards" / "ocean" / "water_tile.png"
    tile = pygame.image.load(str(path)).convert()

    board = pygame.Surface((GRID_SIZE, GRID_SIZE)).convert()
    board.fill(WATER_COLOR)

    for row in range(BOARD_SIZE):
        for col in range(BOARD_SIZE):
            rect = pygame.Rect(col * CELL_SIZE, row * CELL_SIZE, CELL_SIZE, CELL_SIZE)
            board.blit(tile, rect)
            pygame.draw.rect(board, GRID_COLOR, rect, width=1)

    return board


def ships_remaining(shot_history):
    return len(FLEET) - sum(outcome == "sunk" for _, outcome, _ in shot_history)


def fleet_count_label(shot_history):
    count = ships_remaining(shot_history)
    noun = "ship" if count == 1 else "ships"
    return f"{count} {noun} left"


def draw_grid(
    screen, heading_font, hud_font, board_surface, grid, title, fleet_status="", *, status_inset=0
):
    screen.blit(board_surface, grid.topleft)

    label = heading_font.render(title, False, TEXT_COLOR)
    screen.blit(label, label.get_rect(bottomleft=(grid.left, grid.top - 23)))
    if fleet_status:
        count = hud_font.render(fleet_status, False, TEXT_COLOR)
        screen.blit(count, count.get_rect(bottomright=(grid.right - status_inset, grid.top - 23)))

    for index in range(BOARD_SIZE):
        offset = index * CELL_SIZE + CELL_SIZE // 2

        column = hud_font.render(str(index + 1), False, TEXT_COLOR)
        screen.blit(
            column,
            column.get_rect(midbottom=(grid.left + offset, grid.top - 3)),
        )

        row = hud_font.render(chr(ord("A") + index), False, TEXT_COLOR)
        screen.blit(row, row.get_rect(midright=(grid.left - 5, grid.top + offset)))


def cell_at(grid, position):
    if not grid.collidepoint(position):
        return None

    x, y = position
    return (y - grid.top) // CELL_SIZE, (x - grid.left) // CELL_SIZE


def draw_turn_focus(screen, match, player_shots, mouse_position, keyboard_target=None):
    if match.winner is not None:
        return

    active_grid = TARGET_GRID if match.turn == 0 else FLEET_GRID
    accent = presentation.TEAL if match.turn == 0 else SUNK_COLOR
    pygame.draw.rect(screen, accent, active_grid.inflate(4, 4), width=2)

    if match.turn != 0:
        return

    cell = keyboard_target if keyboard_target is not None else cell_at(TARGET_GRID, mouse_position)
    if cell is None:
        return

    tried = any(shot_cell == cell for shot_cell, _, _ in player_shots)
    if tried and keyboard_target is None:
        return

    rect = cell_rect(TARGET_GRID, *cell).inflate(-4, -4)
    pygame.draw.rect(screen, GRID_COLOR if tried else accent, rect, width=2)


def draw_shot_marker(screen, center, outcome):
    x, y = center
    if outcome == "miss":
        pygame.draw.circle(screen, BACKGROUND_COLOR, center, 5)
        pygame.draw.circle(screen, MISS_COLOR, center, 4, width=1)
    elif outcome == "hit":
        pygame.draw.line(screen, BACKGROUND_COLOR, (x - 6, y - 6), (x + 6, y + 6), 5)
        pygame.draw.line(screen, BACKGROUND_COLOR, (x + 6, y - 6), (x - 6, y + 6), 5)
        pygame.draw.line(screen, HIT_COLOR, (x - 5, y - 5), (x + 5, y + 5), 2)
        pygame.draw.line(screen, HIT_COLOR, (x + 5, y - 5), (x - 5, y + 5), 2)
    else:
        diamond = ((x, y - 8), (x + 8, y), (x, y + 8), (x - 8, y))
        pygame.draw.polygon(screen, BACKGROUND_COLOR, diamond)
        pygame.draw.polygon(screen, SUNK_COLOR, diamond, width=2)


def draw_shots(screen, grid, history):
    for (row, col), outcome, _ in history:
        draw_shot_marker(screen, cell_rect(grid, row, col).center, outcome)


def describe_shot(player, cell, outcome, sunk_length):
    actor = "You" if player == 0 else "Computer"
    row, col = cell
    coordinate = f"{chr(ord('A') + row)}{col + 1}"
    result = f"sank a length-{sunk_length} ship" if outcome == "sunk" else outcome
    return f"{actor} fired at {coordinate} — {result}."


DEBUG_TIMING = os.environ.get("BATTLEMAX_DEBUG_TIMING") == "1"


LOGGER = logging.getLogger("desktop")


def timed_policy(policy, history, rng):
    start = perf_counter()
    cell = policy(history, rng)
    if DEBUG_TIMING:
        elapsed = perf_counter() - start
        print(f"expectimax_decision_seconds={elapsed:.6f}", flush=True)
    return cell


def resolve_ai_shot(future, history, rng):
    """Retrieve a worker AI shot, logging and falling back to density on error."""
    try:
        return future.result()
    except Exception as error:  # a policy bug must not end the match
        LOGGER.error("Opponent policy failed (%r); falling back to density.", error)
        return choose_density_shot(history, rng)


def play_music(path, volume, *, loops=-1):
    if pygame.mixer.get_init() is None:
        return
    pygame.mixer.music.load(str(path))
    pygame.mixer.music.set_volume(volume)
    pygame.mixer.music.play(loops=loops)


def play_result_audio(result, music_volume, sfx_volume):
    if pygame.mixer.get_init() is None:
        return

    theme = RESULT_MUSIC[result]
    try:
        play_music(theme, music_volume, loops=0)
        return
    except (OSError, pygame.error) as error:
        print(f"Could not play result theme {theme}: {error}", flush=True)

    pygame.mixer.music.set_volume(music_volume * 0.35)
    fallback = ASSET_DIR / "audio" / "sfx" / "battle" / f"{result}.wav"
    try:
        sound = pygame.mixer.Sound(str(fallback))
    except (OSError, pygame.error) as error:
        print(f"Could not play result cue {fallback}: {error}", flush=True)
        return

    sound.set_volume(sfx_volume)
    channel = pygame.mixer.find_channel(force=False)
    if channel is not None:
        channel.play(sound)


def make_menu_button(atlas, tile_x, size):
    tile = atlas.subsurface((tile_x, 0, 32, 32))
    button = pygame.Surface(size, pygame.SRCALPHA)
    border = 6

    source_edges = (0, border, 32 - border, 32)
    width, height = size
    target_x = (0, border, width - border, width)
    target_y = (0, border, height - border, height)

    for row in range(3):
        for col in range(3):
            source = pygame.Rect(
                source_edges[col],
                source_edges[row],
                source_edges[col + 1] - source_edges[col],
                source_edges[row + 1] - source_edges[row],
            )
            destination = pygame.Rect(
                target_x[col],
                target_y[row],
                target_x[col + 1] - target_x[col],
                target_y[row + 1] - target_y[row],
            )
            piece = tile.subsurface(source)
            for y in range(destination.y, destination.bottom, source.height):
                for x in range(destination.x, destination.right, source.width):
                    area = pygame.Rect(
                        0, 0, min(source.width, destination.right - x),
                        min(source.height, destination.bottom - y),
                    )
                    button.blit(piece, (x, y), area)

    return button


def draw_menu(
    screen, title_font, button_font, hud_font, buttons, button_images, selected,
    heading, backdrop, *, enabled=None,
):
    screen.blit(backdrop, (0, 0))
    title = title_font.render(heading, False, TEXT_COLOR)
    screen.blit(title, (28, 65))
    pygame.draw.line(screen, presentation.TEAL, (29, 123), (232, 123), width=2)
    if heading == "Opponent":
        presentation.draw_opponent_details(screen, button_font, hud_font, buttons[selected][0])

    for index, (label, rect) in enumerate(buttons):
        available = enabled is None or enabled[index]
        focused = available and index == selected
        screen.blit(button_images[1 if focused else 0], rect)
        if focused:
            pygame.draw.rect(screen, SUNK_COLOR, rect.inflate(6, 6), width=2)

        label_color = BACKGROUND_COLOR if focused or not available else TEXT_COLOR
        text = button_font.render(label, False, label_color)
        screen.blit(text, text.get_rect(center=rect.center))


def draw_how_to_play(screen, title_font, heading_font, hud_font, back_button, back_image):
    screen.fill(BACKGROUND_COLOR)
    center_x = screen.get_width() // 2
    title = title_font.render("How to Play", False, TEXT_COLOR)
    screen.blit(title, title.get_rect(center=(center_x, 65)))

    sections = (
        ("Place your fleet", (
            "Click your grid to place each ship. Space rotates it.",
            "Use Randomize for a full fleet, then select Start Battle.",
        )),
        ("Fire at the enemy", (
            "Click an untried cell on the targeting grid.",
            "A hit or sink earns another shot. A miss passes the turn.",
        )),
        ("Win the battle", (
            "Sink every enemy ship before your opponent sinks yours.",
            "Enemy ships are revealed when they sink.",
        )),
    )
    for index, (heading, lines) in enumerate(sections):
        panel = pygame.Rect(0, 112 + index * 96, 590, 83)
        panel.centerx = center_x
        pygame.draw.rect(screen, WATER_COLOR, panel)
        pygame.draw.rect(screen, GRID_COLOR, panel, width=1)
        title = heading_font.render(heading, False, SUNK_COLOR)
        screen.blit(title, (panel.left + 54, panel.top + 9))
        icon = pygame.Rect(panel.left + 12, panel.centery - 15, 30, 30)
        pygame.draw.rect(screen, presentation.INSET, icon)
        pygame.draw.rect(screen, presentation.EDGE, icon, width=1)
        if index == 0:
            pygame.draw.polygon(screen, presentation.TEAL, (
                (icon.x + 6, icon.y + 11), (icon.x + 18, icon.y + 11),
                (icon.x + 24, icon.y + 15), (icon.x + 18, icon.y + 19),
                (icon.x + 6, icon.y + 19),
            ))
        else:
            draw_shot_marker(screen, icon.center, ("hit", "sunk")[index - 1])
        for line_index, line in enumerate(lines):
            text = hud_font.render(line, False, TEXT_COLOR)
            screen.blit(text, (panel.left + 54, panel.top + 36 + line_index * 19))

    for index, (outcome, name) in enumerate((("miss", "Miss"), ("hit", "Hit"), ("sunk", "Sunk"))):
        x = center_x - 118 + 86 * index
        draw_shot_marker(screen, (x, 398), outcome)
        text = hud_font.render(name, False, TEXT_COLOR)
        screen.blit(text, text.get_rect(midleft=(x + 12, 398)))

    screen.blit(back_image, back_button)
    pygame.draw.rect(screen, SUNK_COLOR, back_button.inflate(6, 6), width=2)
    text = heading_font.render("Back", False, BACKGROUND_COLOR)
    screen.blit(text, text.get_rect(center=back_button.center))


CREDITS_PER_PAGE = 4


def load_credits(path):
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError as error:
        print(f"Could not read credits: {error}", flush=True)
        return ()

    entries = []
    for line in lines:
        if not line.lstrip().startswith("|"):
            continue
        fields = tuple(field.strip() for field in line.strip().strip("|").split("|"))
        if len(fields) != 5 or fields[0].lower() == "asset path" or fields[0].startswith("---"):
            continue

        asset, creator, source, license_name, _ = fields
        link = re.fullmatch(r"\[([^\]]+)\]\([^)]+\)", source)
        if link:
            title = link.group(1)
        elif source and "://" not in source:
            title = source
        else:
            title = asset.replace("`", "").rstrip("/").rsplit("/", 1)[-1]
        license_name = re.sub(r"\[([^\]]+)\](?:\([^)]+\))?", r"\1", license_name)
        entry = (title, creator.replace("`", ""), license_name)
        if entry not in entries:
            entries.append(entry)
    return tuple(entries)


def fit_credit_text(font, text, width):
    if font.size(text)[0] <= width:
        return text
    while text and font.size(text + "...")[0] > width:
        text = text[:-1]
    return text.rstrip() + "..."


def draw_credits(
    screen, title_font, heading_font, hud_font, entries, page, buttons, images,
    backdrop, mouse_position,
):
    page_count = max(1, (len(entries) + CREDITS_PER_PAGE - 1) // CREDITS_PER_PAGE)
    enabled = (True, page > 0, page + 1 < page_count)
    selected = next(
        (index for index, (_, rect) in enumerate(buttons)
         if enabled[index] and rect.collidepoint(mouse_position)),
        0,
    )
    draw_menu(
        screen, title_font, heading_font, hud_font, buttons, images, selected,
        "Credits", backdrop, enabled=enabled,
    )

    panel = pygame.Rect(294, 65, screen.get_width() - 332, 390)
    pygame.draw.rect(screen, presentation.PANEL, panel)
    pygame.draw.rect(screen, presentation.EDGE, panel, width=1)
    pygame.draw.rect(screen, presentation.TEAL, (panel.x, panel.y, panel.width, 2))
    header = heading_font.render("Asset credits", False, TEXT_COLOR)
    screen.blit(header, (panel.x + 16, panel.y + 13))
    page_label = hud_font.render(f"{page + 1} / {page_count}", False, presentation.MUTED)
    screen.blit(page_label, page_label.get_rect(topright=(panel.right - 16, panel.y + 18)))

    if entries:
        start = page * CREDITS_PER_PAGE
        for index, (name, creator, license_name) in enumerate(entries[start:start + CREDITS_PER_PAGE]):
            row = pygame.Rect(panel.x + 13, panel.y + 54 + index * 77, panel.width - 26, 69)
            pygame.draw.rect(screen, presentation.INSET, row)
            pygame.draw.rect(screen, presentation.EDGE, row, width=1)
            for offset, font, text, color in (
                (6, heading_font, name, TEXT_COLOR),
                (32, hud_font, creator, presentation.MUTED),
                (49, hud_font, license_name, presentation.TEAL),
            ):
                text = fit_credit_text(font, text, row.width - 24)
                screen.blit(font.render(text, False, color), (row.x + 12, row.y + offset))
    else:
        text = hud_font.render("No asset credits found.", False, presentation.MUTED)
        screen.blit(text, (panel.x + 16, panel.y + 62))

    for y, hint in ((347, "Left / Right: Page"), (373, "Esc / Enter: Back"), (421, "assets/CREDITS.md")):
        screen.blit(hud_font.render(hint, False, presentation.MUTED), (28, y))


DEFAULT_VOLUMES = {"music": 35, "sfx": 100}


def settings_file_path():
    return _user_settings_file_path()


def load_settings(path):
    volumes = DEFAULT_VOLUMES.copy()
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return volumes, False, "Windowed"
    except (OSError, ValueError) as error:
        print(f"Could not read settings: {error}", flush=True)
        return volumes, False, "Windowed"

    if isinstance(saved, dict):
        for name in volumes:
            value = saved.get(name)
            if type(value) is int:
                volumes[name] = max(0, min(100, value))
        mode = saved.get("display_mode")
        if mode not in DISPLAY_MODES:
            mode = "Windowed"
        return volumes, saved.get("reduced_motion") is True, mode
    return volumes, False, "Windowed"


def save_settings(path, volumes, reduced_motion, display_mode):
    temporary_path = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as output:
            temporary_path = Path(output.name)
            json.dump(
                {**volumes, "reduced_motion": reduced_motion, "display_mode": display_mode},
                output,
            )
            output.write("\n")
        temporary_path.replace(path)
    except OSError as error:
        print(f"Could not save settings: {error}", flush=True)
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass


def main(
    opponent: str = "random",
    *,
    depth: int = 2,
    sample_size: int = 32,
    candidate_limit: int = 6,
):
    configure_windows_dpi()
    pygame.mixer.pre_init(frequency=44100, size=-16, channels=2, buffer=1024)
    pygame.init()
    executor = ThreadPoolExecutor(max_workers=1)
    try:
        settings_path = settings_file_path()
        genetic_store = GeneticStateStore(settings_path.with_name("genetic_state.json"))
        evolution_lock = threading.Lock()
        volumes, reduced_motion, display_mode = load_settings(settings_path)
        display = GameDisplay(WINDOW_SIZE, display_mode)
        screen = display.canvas
        board_surface = build_board_surface()
        hud_font = pygame.font.Font(
            str(ASSET_DIR / "fonts" / "PixelOperatorMono.ttf"), 16
        )
        fleet_visuals = FleetVisuals(ASSET_DIR / "graphics" / "ships", CELL_SIZE, FLEET)
        clock = pygame.time.Clock()
        shot_frames = {}
        shot_sounds = {}
        fleet_visuals.reduced_motion = reduced_motion
        mixer_format = pygame.mixer.get_init()
        audio_available = mixer_format is not None
        if audio_available:
            pygame.mixer.set_num_channels(16)
            sample_rate, sample_format, output_channels = mixer_format
            if sample_format == -16:
                # Keep the audio output awake between short effects.
                tone = bytearray()
                for frame in range(sample_rate // 10):
                    sample = round(16 * sin(tau * 180 * frame / sample_rate))
                    tone.extend(
                        sample.to_bytes(2, byteorder="little", signed=True)
                        * output_channels
                    )

                keepalive_sound = pygame.mixer.Sound(buffer=bytes(tone))
                pygame.mixer.set_reserved(1)
                pygame.mixer.Channel(0).play(keepalive_sound, loops=-1)
        for outcome, (sprite_name, frame_count, _, sound_name, _) in SHOT_EFFECTS.items():
            shot_frames[outcome] = load_shot_frames(sprite_name, frame_count)
            if audio_available:
                path = ASSET_DIR / "audio" / "sfx" / "battle" / sound_name
                sound = pygame.mixer.Sound(str(path))
                sound.set_volume(volumes["sfx"] / 100)
                shot_sounds[outcome] = sound

        ui_sounds = {}
        if audio_available:
            ui_sfx = ASSET_DIR / "audio" / "sfx" / "ui"
            for name in ("select", "confirm", "back", "error"):
                sound = pygame.mixer.Sound(str(ui_sfx / f"{name}.wav"))
                sound.set_volume(0.55 * volumes["sfx"] / 100)
                ui_sounds[name] = sound

        def play_ui_sound(name):
            sound = ui_sounds.get(name)
            if sound is not None:
                channel = pygame.mixer.find_channel(force=False)
                if channel is not None:
                    channel.play(sound)

        active_effects = []
        last_shot_marker = None
        next_shot_at = 0
        result_at = None
        result_announced = False
        show_opponent_stats = False

        paused_at = None
        paused_total = 0

        def battle_ticks():
            now = paused_at if paused_at is not None else pygame.time.get_ticks()
            return now - paused_total

        def start_shot_effect(grid, cell, outcome):
            nonlocal next_shot_at, result_at, last_shot_marker
            nonlocal next_shot_at, result_at, last_shot_marker
            last_shot_marker = (grid, cell)
            started_at = battle_ticks()
            if not fleet_visuals.reduced_motion:
                active_effects.append((grid, cell, outcome, started_at))
            sound = shot_sounds.get(outcome)
            effect_delay_ms = SHOT_EFFECTS[outcome][4]
            sound_duration_ms = (
                round(sound.get_length() * 1000) if sound is not None else 0
            )
            next_shot_at = started_at + max(effect_delay_ms, sound_duration_ms) + 80
            if match.winner is not None:
                result_at = started_at + max(1000, sound_duration_ms)

            if sound is not None:
                channel = pygame.mixer.find_channel(force=False)
                if channel is not None:
                    channel.play(sound)

        bold_font_path = str(ASSET_DIR / "fonts" / "PixelOperator-Bold.ttf")
        title_font = pygame.font.Font(bold_font_path, 48)
        # Pixel Operator's native glyph grid is 16 px. Use whole multiples.
        button_font = pygame.font.Font(bold_font_path, 16)
        menu_font = pygame.font.Font(bold_font_path, 32)

        button_left = (WINDOW_SIZE[0] - 200) // 2
        ocean_tile = pygame.image.load(
            str(ASSET_DIR / "graphics" / "boards" / "ocean" / "water_tile.png")
        ).convert()
        display.set_backdrop_tile(ocean_tile)
        menu_backdrop = presentation.make_backdrop(
            WINDOW_SIZE, ocean_tile, fleet_visuals.frames[0][0].idle[0],
        )
        opponent_backdrop = presentation.make_backdrop(WINDOW_SIZE, ocean_tile)
        menu_buttons = tuple(
            (label, pygame.Rect(28, 151 + index * 60, 200, 44))
            for index, label in enumerate(("Play", "How to Play", "Settings", "Credits", "Quit"))
        )
        help_back_button = pygame.Rect(button_left, 426, 200, 44)
        credit_entries = load_credits(ASSET_DIR / "CREDITS.md")
        credit_page = 0
        credit_last_page = max(0, (len(credit_entries) - 1) // CREDITS_PER_PAGE)
        credit_buttons = tuple(
            (label, pygame.Rect(28, 151 + index * 60, 200, 44))
            for index, label in enumerate(("Back", "Previous", "Next"))
        )
        settings_rows = presentation.settings_layout(WINDOW_SIZE)
        game_options_rows = presentation.settings_layout(WINDOW_SIZE, overlay=True)
        settings_selected = 0
        game_options_background = None

        def adjust_volume(index, amount):
            name = ("music", "sfx")[index]
            value = max(0, min(100, volumes[name] + amount))
            if value == volumes[name]:
                return
            volumes[name] = value
            if audio_available:
                if name == "music":
                    pygame.mixer.music.set_volume(value / 100)
                else:
                    for sound in shot_sounds.values():
                        sound.set_volume(value / 100)
                    for sound in ui_sounds.values():
                        sound.set_volume(0.55 * value / 100)
            play_ui_sound("select")
            save_settings(settings_path, volumes, fleet_visuals.reduced_motion, display.mode)

        def toggle_motion():
            fleet_visuals.reduced_motion = not fleet_visuals.reduced_motion
            save_settings(settings_path, volumes, fleet_visuals.reduced_motion, display.mode)
            play_ui_sound("confirm")

        def cycle_display_mode(step):
            index = DISPLAY_MODES.index(display.mode)
            display.set_mode(DISPLAY_MODES[(index + step) % len(DISPLAY_MODES)])
            save_settings(settings_path, volumes, fleet_visuals.reduced_motion, display.mode)
            play_ui_sound("confirm")

        ui_atlas_path = ASSET_DIR / "graphics" / "ui" / "large-tilemap.png"
        ui_atlas = pygame.image.load(str(ui_atlas_path)).convert_alpha()
        button_size = menu_buttons[0][1].size
        button_images = (
            make_menu_button(ui_atlas, 99, button_size),  # Idle
            make_menu_button(ui_atlas, 66, button_size),  # Selected
        )
        opponent_names = ("random", "greedy", "expectimax", "genetic")
        opponent_buttons = tuple(
            (label, pygame.Rect(28, 130 + index * 54, 200, 44))
            for index, label in enumerate(("Random", "Greedy", "Expectimax", "Genetic", "Back"))
        )
        setup_actions = (
            ("Rotate", pygame.K_SPACE),
            ("Randomize", pygame.K_r),
            ("Clear", pygame.K_c),
            ("Start Battle", pygame.K_RETURN),
        )
        setup_gap = 8
        setup_width = WINDOW_SIZE[0] - 2 * MARGIN - setup_gap * (len(setup_actions) - 1)
        setup_buttons = tuple(
            (
                label, key,
                pygame.Rect(
                    MARGIN + setup_width * index // len(setup_actions) + setup_gap * index,
                    FLEET_GRID.bottom + 79,
                    setup_width * (index + 1) // len(setup_actions)
                    - setup_width * index // len(setup_actions),
                    36,
                ),
            )
            for index, (label, key) in enumerate(setup_actions)
        )
        menu_control = (
            "Menu", pygame.K_ESCAPE,
            pygame.Rect(TARGET_GRID.right - 32, 14, 32, 32),
        )
        result_button_left = (WINDOW_SIZE[0] - (4 * 149 + 3 * 12)) // 2
        result_buttons = tuple(
            (
                label,
                key,
                pygame.Rect(result_button_left + index * 161, FLEET_GRID.bottom + 79, 149, 36),
            )
            for index, (label, key) in enumerate((
                ("Rematch", pygame.K_RETURN),
                ("Reposition Fleet", pygame.K_p),
                ("Main Menu", pygame.K_ESCAPE),
                ("Opponent Stats", pygame.K_TAB),
            ))
        )
        control_font = pygame.font.Font(bold_font_path, 16)
        control_sizes = {rect.size for _, _, rect in (*setup_buttons, menu_control)}
        control_sizes.update(((149, 36), game_options_rows[-1].size))
        control_images = {
            size: (make_menu_button(ui_atlas, 99, size), make_menu_button(ui_atlas, 66, size))
            for size in control_sizes
        }

        def draw_control(label, rect, *, disabled=False):
            hovered = not disabled and rect.collidepoint(display.pointer())
            screen.blit(control_images[rect.size][hovered], rect)
            color = BACKGROUND_COLOR if hovered or disabled else TEXT_COLOR
            if label == "Menu":
                presentation.draw_menu_icon(screen, rect, color)
            else:
                text = control_font.render(label, False, color)
                screen.blit(text, text.get_rect(center=rect.center))

        def current_controls():
            if match is None:
                return (*setup_buttons, menu_control)
            if result_announced:
                return result_buttons
            return (menu_control,) if match.winner is None else ()

        menu_screen = "main"
        selected_button = 0
        play_music(MENU_MUSIC, volumes["music"] / 100)

        placement_rng = Random()
        targeting_rng = Random()
        player_board = Board()
        selected_ship = player_board.next_unplaced_ship()
        direction = "H"
        placement_error = ""
        match = None
        last_shot = ""
        pending_shot = None
        keyboard_target = None

        genetic_recorded = False

        def launch_genetic_update(completed_match):
            def _worker():
                with evolution_lock:
                    try:
                        genetic_store.record_match_and_evolve(completed_match)
                    except Exception as error:
                        LOGGER.warning("Online genetic update failed: %s", error)

            thread = threading.Thread(
                target=_worker, name="genetic-online-update", daemon=True
            )
            thread.start()

        def reset_match():
            nonlocal match, player_board, selected_ship, direction, placement_error, last_shot
            nonlocal pending_shot, targeting_rng, next_shot_at, result_at, result_announced
            nonlocal paused_at, paused_total, last_shot_marker
            nonlocal show_opponent_stats, genetic_recorded

            if pending_shot is not None:
                pending_shot.cancel()
            pending_shot = None
            targeting_rng = Random()
            match = None
            player_board = Board()
            selected_ship = player_board.next_unplaced_ship()
            direction = "H"
            placement_error = ""
            last_shot = ""
            active_effects.clear()
            last_shot_marker = None
            fleet_visuals.reset()
            next_shot_at = 0
            result_at = None
            result_announced = False
            genetic_recorded = False
            paused_at = None
            paused_total = 0
            show_opponent_stats = False
            play_music(MENU_MUSIC, volumes["music"] / 100)

        computer_board = None
        shot_policy = None

        def start_match():
            nonlocal match, computer_board, shot_policy, keyboard_target, genetic_recorded
            keyboard_target = None
            genetic_recorded = False
            computer_board = build_random_board(placement_rng)
            match = Match(player_board, computer_board)

            if opponent == "expectimax":
                shot_policy = ExpectimaxPolicy(
                    depth=depth, sample_size=sample_size, candidate_limit=candidate_limit
                    depth=depth, sample_size=sample_size, candidate_limit=candidate_limit
                )
            elif opponent == "greedy":
                shot_policy = GreedyPolicy(sample_size=sample_size)
            elif opponent == "genetic":
                shot_policy = genetic_store.make_policy()
            else:
                shot_policy = choose_random_shot

            play_music(BATTLE_MUSIC, volumes["music"] / 100)
            play_ui_sound("confirm")

        while True:
            for event in pygame.event.get():
                if event.type in (pygame.QUIT, pygame.WINDOWCLOSE):
                    return
                if event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
                    event.pos = display.to_canvas(event.pos)

                if menu_screen == "credits":
                    action = None
                    if event.type == pygame.KEYDOWN:
                        action = {
                            pygame.K_LEFT: "Previous",
                            pygame.K_RIGHT: "Next",
                            pygame.K_RETURN: "Back",
                            pygame.K_ESCAPE: "Back",
                        }.get(event.key)
                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        action = next(
                            (label for label, rect in credit_buttons if rect.collidepoint(event.pos)),
                            None,
                        )
                    if action == "Back":
                        play_ui_sound("back")
                        menu_screen = "main"
                    elif action == "Previous" and credit_page > 0:
                        credit_page -= 1
                        play_ui_sound("select")
                    elif action == "Next" and credit_page < credit_last_page:
                        credit_page += 1
                        play_ui_sound("select")
                    continue

                if menu_screen == "help":
                    back_key = event.type == pygame.KEYDOWN and event.key in (
                        pygame.K_ESCAPE,
                        pygame.K_RETURN,
                    )
                    back_click = (
                        event.type == pygame.MOUSEBUTTONDOWN
                        and event.button == 1
                        and help_back_button.collidepoint(event.pos)
                    )
                    if back_key or back_click:
                        play_ui_sound("back")
                        menu_screen = "main"
                    continue

                if menu_screen in ("settings", "game-options"):
                    in_game_options = menu_screen == "game-options"
                    rows = game_options_rows if in_game_options else settings_rows
                    action = None
                    if event.type == pygame.KEYDOWN:
                        if event.key == pygame.K_ESCAPE:
                            action = "close"
                        elif event.key in (pygame.K_UP, pygame.K_DOWN):
                            offset = 1 if event.key == pygame.K_DOWN else -1
                            settings_selected = (settings_selected + offset) % len(rows)
                            play_ui_sound("select")
                        elif event.key == pygame.K_RETURN and settings_selected >= 4:
                            action = settings_selected
                        elif settings_selected == 2 and event.key in (
                            pygame.K_RETURN, pygame.K_LEFT, pygame.K_RIGHT
                        ):
                            toggle_motion()
                        elif settings_selected == 3 and event.key in (
                            pygame.K_RETURN, pygame.K_LEFT, pygame.K_RIGHT
                        ):
                            cycle_display_mode(-1 if event.key == pygame.K_LEFT else 1)
                        elif settings_selected < 2 and event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                            adjust_volume(settings_selected, 5 if event.key == pygame.K_RIGHT else -5)
                    elif event.type == pygame.MOUSEMOTION:
                        for index, rect in enumerate(rows):
                            if rect.collidepoint(event.pos):
                                if settings_selected != index:
                                    play_ui_sound("select")
                                settings_selected = index
                                break
                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        if in_game_options and menu_control[2].collidepoint(event.pos):
                            action = "close"
                        else:
                            for index, rect in enumerate(rows):
                                if not rect.collidepoint(event.pos):
                                    continue
                                settings_selected = index
                                if index >= 4:
                                    action = index
                                    break

                                left, right = presentation.setting_arrows(rect)
                                step = (
                                    -1 if left.collidepoint(event.pos)
                                    else 1 if right.collidepoint(event.pos)
                                    else 0
                                )
                                if index == 3 and step:
                                    cycle_display_mode(step)
                                elif index == 2 and step:
                                    toggle_motion()
                                elif index < 2:
                                    track = presentation.volume_track(rect)
                                    if track.inflate(0, 14).collidepoint(event.pos):
                                        name = ("music", "sfx")[index]
                                        value = round((event.pos[0] - track.left) / track.width * 20) * 5
                                        adjust_volume(index, value - volumes[name])
                                    elif step:
                                        adjust_volume(index, step * 5)
                                break
                    if in_game_options and action == 6:
                        return
                    if action == "close" or action == 4 or (in_game_options and action == 5):
                        play_ui_sound("back")
                        if in_game_options and action != 5:
                            if paused_at is not None:
                                paused_total += pygame.time.get_ticks() - paused_at
                                paused_at = None
                            menu_screen = None
                        else:
                            if in_game_options:
                                if match is not None:
                                    reset_match()
                                selected_button = 0
                            menu_screen = "main"
                        game_options_background = None
                    continue

                if menu_screen is not None:
                    buttons = menu_buttons if menu_screen == "main" else opponent_buttons
                    previous_button = selected_button
                    activated = None
                    if event.type == pygame.KEYDOWN:
                        if event.key == pygame.K_UP:
                            selected_button = (selected_button - 1) % len(buttons)
                        elif event.key == pygame.K_DOWN:
                            selected_button = (selected_button + 1) % len(buttons)
                        elif event.key == pygame.K_RETURN:
                            activated = selected_button
                        elif event.key == pygame.K_ESCAPE and menu_screen == "opponent":
                            activated = len(opponent_buttons) - 1
                    elif event.type == pygame.MOUSEMOTION:
                        for index, (_, rect) in enumerate(buttons):
                            if rect.collidepoint(event.pos):
                                selected_button = index
                                break
                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        for index, (_, rect) in enumerate(buttons):
                            if rect.collidepoint(event.pos):
                                activated = index
                                break

                    if activated is None and selected_button != previous_button:
                        play_ui_sound("select")

                    if activated is not None:
                        if menu_screen == "main":
                            label = menu_buttons[activated][0]
                            if label == "Quit":
                                return
                            play_ui_sound("confirm")
                            if label == "Settings":
                                menu_screen = "settings"
                                selected_button = activated
                                settings_selected = 0
                            elif label == "How to Play":
                                menu_screen = "help"
                                selected_button = activated
                            elif label == "Credits":
                                menu_screen = "credits"
                                selected_button = activated
                                credit_page = 0
                            else:
                                menu_screen = "opponent"
                                selected_button = opponent_names.index(opponent)
                        elif activated == len(opponent_buttons) - 1:
                            play_ui_sound("back")
                            menu_screen = "main"
                            selected_button = 0
                        else:
                            play_ui_sound("confirm")
                            opponent = opponent_names[activated]
                            menu_screen = None
                    continue

                action_key = event.key if event.type == pygame.KEYDOWN else None
                controls = current_controls()
                clicked_control = False
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    for _, key, rect in controls:
                        if rect.collidepoint(event.pos):
                            action_key = key
                            clicked_control = True
                            break

                if action_key == pygame.K_ESCAPE and (match is None or match.winner is None):
                    play_ui_sound("select")
                    menu_screen = "game-options"
                    settings_selected = 0
                    game_options_background = screen.copy()
                    if match is not None:
                        paused_at = pygame.time.get_ticks()
                    continue

                if action_key is not None:
                    if match is None:
                        if action_key == pygame.K_RETURN and player_board.fleet_ready:
                            start_match()
                        elif action_key == pygame.K_SPACE and not player_board.fleet_ready:
                            direction = "V" if direction == "H" else "H"
                            placement_error = ""
                            play_ui_sound("select")
                        elif action_key == pygame.K_r:
                            player_board = build_random_board(placement_rng)
                            selected_ship = None
                            placement_error = ""
                            play_ui_sound("confirm")
                        elif action_key == pygame.K_c:
                            player_board = Board()
                            selected_ship = player_board.next_unplaced_ship()
                            direction = "H"
                            placement_error = ""
                            play_ui_sound("back")
                    elif result_announced and action_key == pygame.K_TAB:
                        show_opponent_stats = not show_opponent_stats
                        play_ui_sound("select")
                    elif result_announced and action_key in (
                        pygame.K_RETURN, pygame.K_p, pygame.K_ESCAPE
                    ):
                        previous_fleet = tuple(player_board.placements.items())
                        reset_match()

                        if action_key == pygame.K_ESCAPE:
                            play_ui_sound("back")
                            menu_screen = "main"
                            selected_button = 0
                        else:
                            for index, cells in previous_fleet:
                                facing = "H" if cells[0][0] == cells[-1][0] else "V"
                                player_board.place_ship(cells[0], facing, index)
                            selected_ship = player_board.next_unplaced_ship()

                            if action_key == pygame.K_RETURN:
                                start_match()
                            else:
                                play_ui_sound("confirm")

                if clicked_control:
                    continue

                mouse_click = event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                if match is None and not mouse_click:
                    continue

                shot_target = None
                if match is not None and match.winner is None and match.turn == 0:
                    if event.type == pygame.MOUSEMOTION:
                        if cell_at(TARGET_GRID, event.pos) is not None:
                            keyboard_target = None
                    elif mouse_click:
                        shot_target = cell_at(TARGET_GRID, event.pos)
                        if shot_target is not None:
                            keyboard_target = None
                    elif event.type == pygame.KEYDOWN:
                        offsets = {
                            pygame.K_UP: (-1, 0),
                            pygame.K_DOWN: (1, 0),
                            pygame.K_LEFT: (0, -1),
                            pygame.K_RIGHT: (0, 1),
                        }
                        if event.key in offsets:
                            row, col = keyboard_target or (0, 0)
                            dr, dc = offsets[event.key]
                            keyboard_target = (
                                max(0, min(BOARD_SIZE - 1, row + dr)),
                                max(0, min(BOARD_SIZE - 1, col + dc)),
                            )
                        elif event.key == pygame.K_RETURN:
                            keyboard_target = keyboard_target or (0, 0)
                            shot_target = keyboard_target

                if match is None:
                    roster_index = next(
                        (index for index, row in enumerate(presentation.fleet_roster_rows(TARGET_GRID))
                         if row.collidepoint(event.pos)),
                        None,
                    )
                    if roster_index is not None:
                        removed = player_board.retrieve_ship(roster_index)
                        selected_ship = roster_index
                        placement_error = ""
                        if removed is not None:
                            direction = "H" if removed[0][0] == removed[-1][0] else "V"
                        play_ui_sound("back" if removed is not None else "select")
                        continue

                    cell = cell_at(FLEET_GRID, event.pos)
                    if cell is not None and selected_ship is not None:
                        if player_board.place_ship(cell, direction, selected_ship):
                            selected_ship = player_board.next_unplaced_ship(after=selected_ship)
                            placement_error = ""
                            play_ui_sound("confirm")
                        else:
                            placement_error = "Keep the ship on the grid and clear of other ships."
                            play_ui_sound("error")
                elif (
                    match.winner is None
                    and match.turn == 0
                    and battle_ticks() >= next_shot_at
                ):
                    cell = shot_target
                    tried = {shot_cell for shot_cell, _, _ in match.shot_history(0)}
                    if cell is not None and cell not in tried:
                        outcome, sunk_length = match.fire(0, cell)
                        last_shot = describe_shot(0, cell, outcome, sunk_length)
                        fleet_visuals.record_shot(
                            0, computer_board, cell, outcome, battle_ticks()
                        )
                        start_shot_effect(TARGET_GRID, cell, outcome)

            if menu_screen is not None:
                is_main_menu = menu_screen == "main"
                if menu_screen == "credits":
                    draw_credits(
                        screen, title_font, button_font, hud_font,
                        credit_entries, credit_page, credit_buttons, button_images,
                        opponent_backdrop, display.pointer(),
                    )
                elif menu_screen == "help":
                    draw_how_to_play(
                        screen, title_font, button_font, hud_font,
                        help_back_button, button_images[1],
                    )
                elif menu_screen in ("settings", "game-options"):
                    in_game_options = menu_screen == "game-options"
                    rows = game_options_rows if in_game_options else settings_rows
                    images = control_images[rows[-1].size]
                    presentation.draw_settings(
                        screen, title_font, hud_font, button_font, rows,
                        settings_selected, volumes, fleet_visuals.reduced_motion, images,
                        display.mode, backdrop=game_options_background,
                    )
                    if in_game_options:
                        draw_control("Menu", menu_control[2])
                else:
                    draw_menu(
                        screen, title_font, menu_font, hud_font,
                        menu_buttons if is_main_menu else opponent_buttons,
                        button_images, selected_button,
                        "BattleMAX" if is_main_menu else "Opponent",
                        menu_backdrop if is_main_menu else opponent_backdrop,
                    )
                display.present()
                clock.tick(60)
                continue

            if (
                match is not None
                and match.winner is None
                and match.turn == 1
                and battle_ticks() >= next_shot_at
            ):
                if pending_shot is None:
                    history = match.shot_history(1)
                    if opponent == "expectimax":
                        pending_shot = executor.submit(
                            timed_policy, shot_policy, history, targeting_rng
                        )
                    else:
                        pending_shot = executor.submit(
                            shot_policy, history, targeting_rng
                        )
                    if opponent == "expectimax":
                        pending_shot = executor.submit(
                            timed_policy, shot_policy, history, targeting_rng
                        )
                    else:
                        pending_shot = executor.submit(
                            shot_policy, history, targeting_rng
                        )
                elif pending_shot.done():
                    cell = resolve_ai_shot(
                        pending_shot, match.shot_history(1), targeting_rng
                    )
                    pending_shot = None
                    outcome, sunk_length = match.fire(1, cell)
                    last_shot = describe_shot(1, cell, outcome, sunk_length)
                    fleet_visuals.record_shot(
                        1, player_board, cell, outcome, battle_ticks()
                    )
                    start_shot_effect(FLEET_GRID, cell, outcome)

            player_shots = ()
            computer_shots = ()
            if match is None:
                fleet_status = f"{len(player_board.placements)}/{len(FLEET)} placed"
            else:
                player_shots = match.shot_history(0)
                computer_shots = match.shot_history(1)
                fleet_status = fleet_count_label(computer_shots)
                target_status = fleet_count_label(player_shots)

            screen.fill(BACKGROUND_COLOR)
            draw_grid(
                screen, button_font, hud_font, board_surface, FLEET_GRID,
                "Your fleet", fleet_status,
            )
            if match is None:
                presentation.draw_manifest(
                    screen, TARGET_GRID, menu_font, hud_font,
                    player_board.placements, selected_ship, opponent, display.pointer(),
                )
            else:
                draw_grid(
                    screen, button_font, hud_font, board_surface, TARGET_GRID,
                    "Targeting grid", target_status,
                    status_inset=40 if match.winner is None else 0,
                )
            now = battle_ticks()
            fleet_visuals.draw_player(screen, FLEET_GRID, player_board.placements, now)
            fleet_visuals.draw_enemy(screen, TARGET_GRID, now)
            if match is None and selected_ship is not None:
                start = cell_at(FLEET_GRID, display.pointer())
                if start is not None:
                    length = FLEET[selected_ship]
                    cells = ship_cells(start, length, direction)
                    valid = can_place_ship(
                        start, length, direction, player_board.occupied_cells
                    )
                    outline = (117, 213, 202) if valid else HIT_COLOR

                    fleet_visuals.draw_placement_preview(
                        screen, FLEET_GRID, selected_ship, cells
                    )
                    for row, col in cells:
                        if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE:
                            rect = cell_rect(FLEET_GRID, row, col)
                            pygame.draw.rect(screen, outline, rect, width=2)

            accent = presentation.TEAL
            if match is None:
                detail = "Click a placed ship in the roster to retrieve it."
                if player_board.fleet_ready:
                    status = "Fleet ready. Press Enter to start."
                elif placement_error:
                    status = "Placement blocked"
                    detail = placement_error
                    accent = presentation.CORAL
                else:
                    ship_name = presentation.SHIP_LABELS[selected_ship]
                    orientation = "horizontal" if direction == "H" else "vertical"
                    status = f"Place {ship_name.lower()}"
                    detail = f"Orientation: {orientation}  |  Select or retrieve ships in the roster."
            else:
                draw_shots(screen, FLEET_GRID, computer_shots)
                draw_shots(screen, TARGET_GRID, player_shots)
                draw_turn_focus(
                    screen, match, player_shots, display.pointer(), keyboard_target
                )
                visible_effects = []
                for effect in active_effects:
                    grid, cell, outcome, started_at = effect
                    frame_ms = SHOT_EFFECTS[outcome][2]
                    frame_index = (now - started_at) // frame_ms
                    frames = shot_frames[outcome]
                    if frame_index < len(frames):
                        screen.blit(frames[frame_index], cell_rect(grid, *cell))
                        visible_effects.append(effect)
                active_effects[:] = visible_effects
                if last_shot_marker is not None:
                    grid, (row, col) = last_shot_marker
                    rect = cell_rect(grid, row, col).inflate(-4, -4)
                    for x, dx in ((rect.left, 1), (rect.right - 1, -1)):
                        for y, dy in ((rect.top, 1), (rect.bottom - 1, -1)):
                            pygame.draw.lines(
                                screen, TEXT_COLOR, False,
                                [(x + 5 * dx, y), (x, y), (x, y + 5 * dy)],
                                width=2,
                            )
                detail = last_shot

                if match.winner is not None:
                    if opponent == "genetic" and not genetic_recorded:
                        genetic_recorded = True
                        launch_genetic_update(match)
                    if result_at is not None and now < result_at:
                        status = "Final ship sinking..."
                    else:
                        result = "victory" if match.winner == 0 else "defeat"
                        status = "Victory" if result == "victory" else "Defeat"
                        accent = presentation.TEAL if result == "victory" else presentation.CORAL
                        history = computer_shots if show_opponent_stats else player_shots
                        side = opponent.title() if show_opponent_stats else "You"
                        side = opponent.title() if show_opponent_stats else "You"
                        shots = len(history)
                        hits = sum(outcome in ("hit", "sunk") for _, outcome, _ in history)
                        accuracy = hits / shots if shots else 0
                        detail = f"{side}  |  Shots: {shots}  |  Accuracy: {accuracy:.0%}"
                        if not result_announced:
                            result_announced = True
                            play_result_audio(
                                result, volumes["music"] / 100, volumes["sfx"] / 100
                            )
                else:
                    status = "Your turn" if match.turn == 0 else "Computer's turn"
                    accent = presentation.TEAL if match.turn == 0 else SUNK_COLOR
                    history = player_shots if match.turn == 0 else computer_shots
                    if history and history[-1][1] in ("hit", "sunk"):
                        status += " Shoot again." if match.turn == 0 else " Computer shoots again."

            status_panel = pygame.Rect(MARGIN, FLEET_GRID.bottom + 10, WINDOW_SIZE[0] - 2 * MARGIN, 59)
            presentation.draw_battle_status(
                screen, status_panel, menu_font, hud_font, status, detail, accent
            )
            controls = current_controls()
            if controls:
                for label, key, rect in controls:
                    disabled = match is None and (
                        (key == pygame.K_RETURN and not player_board.fleet_ready)
                        or (key == pygame.K_SPACE and player_board.fleet_ready)
                    )
                    if key == pygame.K_TAB:
                        label = "Your Stats" if show_opponent_stats else "Opponent Stats"
                    draw_control(label, rect, disabled=disabled)

            display.present()
            clock.tick(60)
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
        pygame.quit()


if __name__ == "__main__":
    parser = ArgumentParser(description="Launch BattleMAX.")
    parser.add_argument(
        "--opponent",
        choices=("random", "greedy", "expectimax", "genetic"),
        default="random",
    )
    parser.add_argument("--depth", type=int, default=2)
    parser.add_argument("--sample-size", type=int, default=32)
    parser.add_argument("--candidate-limit", type=int, default=6)
    args = parser.parse_args()
    if min(args.depth, args.sample_size, args.candidate_limit) < 1:
        parser.error("--depth, --sample-size, and --candidate-limit must be positive")
    main(
        args.opponent,
        depth=args.depth,
        sample_size=args.sample_size,
        candidate_limit=args.candidate_limit,
    )