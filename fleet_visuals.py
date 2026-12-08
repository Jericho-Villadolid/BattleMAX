from dataclasses import dataclass

import pygame


SHIP_NAMES = ("aircraft-carrier", "battleship", "cruiser", "submarine", "patrol-boat")
IDLE_FRAME_MS = 260
HIT_MS = 115
SINK_FRAME_MS = 90


@dataclass(frozen=True)
class ShipFrames:
    idle: tuple
    hit: pygame.Surface
    sink: tuple


class FleetVisuals:
    def __init__(self, asset_dir, cell_size, fleet):
        self.cell_size = cell_size
        self.reduced_motion = False
        self.frames = []
        for name, length in zip(SHIP_NAMES, fleet, strict=True):
            width = length * cell_size
            idle = self._load_strip(asset_dir / f"{name}-idle.png", width, 4)
            hit, = self._load_strip(asset_dir / f"{name}-hit.png", width, 1)
            sink = self._load_strip(asset_dir / f"{name}-sink.png", width, 10)
            wreck = sink[-1].copy()
            outline = pygame.mask.from_surface(wreck).outline()
            if len(outline) >= 3:
                pygame.draw.lines(wreck, (98, 137, 150), True, outline)
            sink = (*sink[:-1], wreck)
            self.frames.append((
                ShipFrames(idle, hit, sink),
                ShipFrames(
                    tuple(pygame.transform.rotate(frame, -90) for frame in idle),
                    pygame.transform.rotate(hit, -90),
                    tuple(pygame.transform.rotate(frame, -90) for frame in sink),
                ),
            ))
        self.reset()

    def _load_strip(self, path, width, count):
        sheet = pygame.image.load(str(path)).convert_alpha()
        expected = (width * count, self.cell_size)
        if sheet.get_size() != expected:
            raise ValueError(f"Expected {path.name} to be {expected}, got {sheet.get_size()}")
        return tuple(
            sheet.subsurface((width * index, 0, width, self.cell_size))
            for index in range(count)
        )

    def reset(self):
        self.player_hits = {}
        self.player_sinks = {}
        self.enemy_sinks = {}

    def record_shot(self, shooter, defender, cell, outcome, now):
        if outcome != "sunk" and (shooter == 0 or outcome != "hit"):
            return

        for index, cells in defender.placements.items():
            if cell in cells:
                if shooter == 0:
                    self.enemy_sinks[index] = (tuple(cells), now)
                elif outcome == "sunk":
                    self.player_sinks[index] = now
                    self.player_hits.pop(index, None)
                else:
                    self.player_hits[index] = now
                return

    def _frames(self, index, cells):
        vertical = cells[0][0] != cells[-1][0]
        return self.frames[index][vertical]

    def _sink_frame(self, frames, elapsed):
        if self.reduced_motion:
            return frames.sink[-1]
        if elapsed < HIT_MS:
            return frames.hit
        index = min((elapsed - HIT_MS) // SINK_FRAME_MS, len(frames.sink) - 1)
        return frames.sink[index]

    def _blit(self, screen, grid, cells, frame):
        row, col = cells[0]
        screen.blit(frame, (grid.left + col * self.cell_size, grid.top + row * self.cell_size))

    def draw_player(self, screen, grid, placements, now):
        for index, cells in placements.items():
            frames = self._frames(index, cells)
            if index in self.player_sinks:
                elapsed = now - self.player_sinks[index]
                frame = self._sink_frame(frames, elapsed)
            elif self.reduced_motion:
                frame = frames.idle[0]
            elif index in self.player_hits and now - self.player_hits[index] < HIT_MS:
                frame = frames.hit
            else:
                phase = (now // IDLE_FRAME_MS + index) % len(frames.idle)
                frame = frames.idle[phase]
            self._blit(screen, grid, cells, frame)

    def draw_enemy(self, screen, grid, now):
        for index, (cells, started_at) in self.enemy_sinks.items():
            frames = self._frames(index, cells)
            elapsed = now - started_at
            frame = self._sink_frame(frames, elapsed)
            self._blit(screen, grid, cells, frame)

    def draw_placement_preview(self, screen, grid, ship_index, cells):
        frame = self._frames(ship_index, cells).idle[0].copy()
        frame.set_alpha(150)

        previous_clip = screen.get_clip()
        screen.set_clip(previous_clip.clip(grid))
        try:
            self._blit(screen, grid, cells, frame)
        finally:
            screen.set_clip(previous_clip)
