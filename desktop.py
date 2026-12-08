from math import sin, tau
from pathlib import Path
from random import Random
from time import perf_counter
from concurrent.futures import ThreadPoolExecutor

import pygame

from config import BOARD_SIZE, FLEET
from game.board import Board
from game.placement import build_random_board
from ai.random_policy import choose_random_shot
from game.engine import Match
from argparse import ArgumentParser
from ai.greedy_policy import GreedyPolicy
from ai.expectimax_policy import ExpectimaxPolicy

CELL_SIZE = 32
ASSET_DIR = Path(__file__).resolve().parent / "assets"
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
WINDOW_SIZE = (TARGET_GRID.right + MARGIN, FLEET_GRID.bottom + 88)
SHIP_COLOR = (54, 146, 123)
BACKGROUND_COLOR = (17, 27, 43)
WATER_COLOR = (28, 57, 79)
GRID_COLOR = (79, 112, 135)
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


def draw_grid(screen, font, grid, title, occupied_cells=frozenset()):
    label = font.render(title, True, TEXT_COLOR)
    screen.blit(label, (grid.left, grid.top - label.get_height() - 12))

    for row in range(BOARD_SIZE):
        for col in range(BOARD_SIZE):
            rect = cell_rect(grid, row, col)
            color = SHIP_COLOR if (row, col) in occupied_cells else WATER_COLOR
            pygame.draw.rect(screen, color, rect)
            pygame.draw.rect(screen, GRID_COLOR, rect, width=1)


def cell_at(grid, position):
    if not grid.collidepoint(position):
        return None

    x, y = position
    return (y - grid.top) // CELL_SIZE, (x - grid.left) // CELL_SIZE


def draw_shots(screen, grid, history):
    for (row, col), outcome, _ in history:
        center = cell_rect(grid, row, col).center
        if outcome == "miss":
            pygame.draw.circle(screen, MISS_COLOR, center, 4)
        elif outcome == "hit":
            pygame.draw.circle(screen, HIT_COLOR, center, 8)
        else:
            pygame.draw.circle(screen, SUNK_COLOR, center, 9, width=3)


def describe_shot(player, cell, outcome, sunk_length):
    actor = "You" if player == 0 else "Computer"
    row, col = cell
    coordinate = f"{chr(ord('A') + row)}{col + 1}"
    result = f"sank a length-{sunk_length} ship" if outcome == "sunk" else outcome
    return f"{actor} fired at {coordinate} — {result}."


def timed_policy(policy, history, rng):
    start = perf_counter()
    cell = policy(history, rng)
    elapsed = perf_counter() - start
    print(f"expectimax_decision_seconds={elapsed:.6f}", flush=True)
    return cell


def main(
    opponent: str = "random",
    *,
    depth: int = 2,
    sample_size: int = 32,
    candidate_limit: int = 6,
):
    pygame.mixer.pre_init(frequency=44100, size=-16, channels=2, buffer=1024)
    pygame.init()
    executor = ThreadPoolExecutor(max_workers=1)
    try:
        screen = pygame.display.set_mode(WINDOW_SIZE)
        pygame.display.set_caption("BattleMAX")
        font = pygame.font.Font(None, 30)
        clock = pygame.time.Clock()
        shot_frames = {}
        shot_sounds = {}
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
                shot_sounds[outcome] = pygame.mixer.Sound(str(path))

        active_effects = []
        next_shot_at = 0

        def start_shot_effect(grid, cell, outcome):
            nonlocal next_shot_at
            started_at = pygame.time.get_ticks()
            active_effects.append((grid, cell, outcome, started_at))
            sound = shot_sounds.get(outcome)
            effect_delay_ms = SHOT_EFFECTS[outcome][4]
            sound_duration_ms = (
                round(sound.get_length() * 1000) if sound is not None else 0
            )
            next_shot_at = started_at + max(effect_delay_ms, sound_duration_ms) + 80

            if sound is not None:
                channel = pygame.mixer.find_channel(force=False)
                if channel is not None:
                    channel.play(sound)

        placement_rng = Random()
        targeting_rng = Random()
        player_board = Board()
        direction = "H"
        placement_error = ""
        match = None
        last_shot = ""
        pending_shot = None

        while True:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return

                if event.type == pygame.KEYDOWN:
                    if match is None:
                        if event.key == pygame.K_RETURN and player_board.fleet_ready:
                            computer_board = build_random_board(placement_rng)
                            match = Match(player_board, computer_board)
                            if opponent == "expectimax":
                                shot_policy = ExpectimaxPolicy(
                                    depth=depth,
                                    sample_size=sample_size,
                                    candidate_limit=candidate_limit,
                                )
                            elif opponent == "greedy":
                                shot_policy = GreedyPolicy()
                            else:
                                shot_policy = choose_random_shot
                        elif event.key == pygame.K_SPACE and not player_board.fleet_ready:
                            direction = "V" if direction == "H" else "H"
                            placement_error = ""
                        elif event.key == pygame.K_r:
                            player_board = build_random_board(placement_rng)
                            placement_error = ""
                        elif event.key == pygame.K_c:
                            player_board = Board()
                            direction = "H"
                            placement_error = ""
                    elif match.winner is not None and event.key == pygame.K_RETURN:
                        player_board = Board()
                        direction = "H"
                        placement_error = ""
                        match = None
                        last_shot = ""
                        active_effects.clear()
                        next_shot_at = 0

                if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
                    continue

                if match is None:
                    cell = cell_at(FLEET_GRID, event.pos)
                    if cell is not None and not player_board.fleet_ready:
                        if player_board.place_ship(cell, direction):
                            placement_error = ""
                        else:
                            placement_error = "Keep the ship on the grid and clear of other ships."
                elif match.winner is None and match.turn == 0:
                    cell = cell_at(TARGET_GRID, event.pos)
                    tried = {shot_cell for shot_cell, _, _ in match.shot_history(0)}
                    if cell is not None and cell not in tried:
                        outcome, sunk_length = match.fire(0, cell)
                        last_shot = describe_shot(0, cell, outcome, sunk_length)
                        start_shot_effect(TARGET_GRID, cell, outcome)

            if (
                match is not None
                and match.winner is None
                and match.turn == 1
                and pygame.time.get_ticks() >= next_shot_at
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
                elif pending_shot.done():
                    cell = pending_shot.result()
                    pending_shot = None
                    outcome, sunk_length = match.fire(1, cell)
                    last_shot = describe_shot(1, cell, outcome, sunk_length)
                    start_shot_effect(FLEET_GRID, cell, outcome)

            screen.fill(BACKGROUND_COLOR)
            draw_grid(screen, font, FLEET_GRID, "Your fleet", player_board.occupied_cells)
            draw_grid(screen, font, TARGET_GRID, "Targeting grid")

            if match is None:
                detail = "Space to rotate   |   R to randomize   |   C to clear"
                if player_board.fleet_ready:
                    status = "Fleet ready. Press Enter to start."
                elif placement_error:
                    status = placement_error
                else:
                    length = FLEET[len(player_board.ships)]
                    orientation = "horizontal" if direction == "H" else "vertical"
                    status = f"Click to place a length-{length} ship ({orientation})."
            else:
                draw_shots(screen, FLEET_GRID, match.shot_history(1))
                draw_shots(screen, TARGET_GRID, match.shot_history(0))
                now = pygame.time.get_ticks()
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
                detail = last_shot

                if match.winner is not None:
                    winner = "You win!" if match.winner == 0 else "Computer wins!"
                    status = f"{winner} Press Enter to place a new fleet."
                else:
                    status = "Your turn." if match.turn == 0 else "Computer's turn."
                    history = match.shot_history(match.turn)
                    if history and history[-1][1] in ("hit", "sunk"):
                        status += " Shoot again." if match.turn == 0 else " Computer shoots again."

            screen.blit(
                font.render(status, True, TEXT_COLOR),
                (MARGIN, FLEET_GRID.bottom + 16),
            )
            screen.blit(
                font.render(detail, True, TEXT_COLOR),
                (MARGIN, FLEET_GRID.bottom + 48),
            )
            pygame.display.flip()
            clock.tick(60)
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
        pygame.quit()

if __name__ == "__main__":
    parser = ArgumentParser(description="Launch BattleMAX.")
    parser.add_argument(
        "--opponent", choices=("random", "greedy", "expectimax"), default="random"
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
