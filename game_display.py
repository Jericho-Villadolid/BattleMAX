"""Window modes and input mapping for the fixed-size BattleMAX canvas."""

import os
import sys

import pygame


DISPLAY_MODES = ("Windowed", "Fullscreen", "Borderless")


def configure_windows_dpi():
    """Request physical pixels before SDL initializes its video subsystem."""
    if sys.platform != "win32":
        return

    os.environ["SDL_WINDOWS_DPI_AWARENESS"] = "permonitorv2"
    os.environ["SDL_WINDOWS_DPI_SCALING"] = "0"

    # SDL can request the process setting. The explicit thread setting also covers
    # launchers whose process DPI awareness was already set before BattleMAX starts.
    import ctypes

    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
    except OSError:
        return

    per_monitor_v2 = ctypes.c_void_p(-4)
    set_process_dpi = getattr(user32, "SetProcessDpiAwarenessContext", None)
    if set_process_dpi is not None:
        set_process_dpi.argtypes = (ctypes.c_void_p,)
        set_process_dpi.restype = ctypes.c_int
        set_process_dpi(per_monitor_v2)

    set_thread_dpi = getattr(user32, "SetThreadDpiAwarenessContext", None)
    if set_thread_dpi is not None:
        set_thread_dpi.argtypes = (ctypes.c_void_p,)
        set_thread_dpi.restype = ctypes.c_void_p
        set_thread_dpi(per_monitor_v2)


class GameDisplay:
    def __init__(self, canvas_size, mode):
        self.canvas_size = canvas_size
        self.mode = "Windowed"
        self.backdrop_tile = None
        self.backdrop = None
        self.window = pygame.Window(
            "BattleMAX", size=canvas_size, position=pygame.WINDOWPOS_CENTERED,
            allow_high_dpi=True,
        )
        self.window.get_surface()
        self.canvas = pygame.Surface(canvas_size).convert()
        self.set_mode(mode)

    def _configure_window(self, mode):
        self.window.set_windowed()
        if mode == "Fullscreen":
            self.window.size = pygame.display.get_desktop_sizes()[0]
            self.window.set_fullscreen()
        elif mode == "Borderless":
            self.window.set_fullscreen(desktop=True)
        else:
            self.window.size = self.canvas_size
            self.window.position = pygame.WINDOWPOS_CENTERED

    def set_mode(self, mode):
        if mode == self.mode:
            return
        try:
            self._configure_window(mode)
            if mode != "Windowed" and self._integer_scale(self.window.get_surface().get_size()) < 1:
                width, height = self.canvas_size
                raise pygame.error(f"Display is smaller than the native {width} × {height} canvas")
        except pygame.error as error:
            print(f"Could not switch to {mode}: {error}", flush=True)
            try:
                self._configure_window(self.mode)
            except pygame.error:
                self._configure_window("Windowed")
                self.mode = "Windowed"
        else:
            self.mode = mode
            if mode != "Windowed":
                width, height = self.window.get_surface().get_size()
                scale = self._integer_scale((width, height))
                print(f"{mode}: {width}x{height} framebuffer, {scale}x game scale", flush=True)

    def set_backdrop_tile(self, tile):
        self.backdrop_tile = tile.convert()
        self.backdrop_tile.fill((150, 165, 180), special_flags=pygame.BLEND_RGB_MULT)
        self.backdrop = None

    def _integer_scale(self, display_size):
        width, height = self.canvas_size
        display_width, display_height = display_size
        return min(display_width // width, display_height // height)

    def _viewport(self, display_size):
        width, height = self.canvas_size
        display_width, display_height = display_size
        scale = max(1, self._integer_scale(display_size))
        rect = pygame.Rect(0, 0, width * scale, height * scale)
        rect.center = (display_width // 2, display_height // 2)
        return rect

    def _get_backdrop(self, size):
        if self.backdrop is not None and self.backdrop.get_size() == size:
            return self.backdrop

        backdrop = pygame.Surface(size).convert()
        backdrop.fill((17, 27, 43))
        if self.backdrop_tile is not None:
            tile = self.backdrop_tile
            for y in range(0, size[1], tile.get_height()):
                for x in range(0, size[0], tile.get_width()):
                    backdrop.blit(tile, (x, y))
        self.backdrop = backdrop
        return backdrop

    def to_canvas(self, position):
        x, y = position
        window_width, window_height = self.window.size
        if not (0 <= x < window_width and 0 <= y < window_height):
            return (-1, -1)
        display_size = self.window.get_surface().get_size()
        x = x * display_size[0] / window_width
        y = y * display_size[1] / window_height
        viewport = self._viewport(display_size)
        if not (viewport.left <= x < viewport.right and viewport.top <= y < viewport.bottom):
            return (-1, -1)
        width, height = self.canvas_size
        return (
            int((x - viewport.left) * width / viewport.width),
            int((y - viewport.top) * height / viewport.height),
        )

    def pointer(self):
        return self.to_canvas(pygame.mouse.get_pos())

    def present(self):
        surface = self.window.get_surface()
        size = surface.get_size()
        viewport = self._viewport(size)
        if viewport.size != size:
            surface.blit(self._get_backdrop(size), (0, 0))
        frame = self.canvas
        if viewport.size != frame.get_size():
            frame = pygame.transform.scale(frame, viewport.size)
        surface.blit(frame, viewport.topleft)
        self.window.flip()
