#!/usr/bin/env python3
"""
ascii_eyes.py
=============

Play a close-up eye video (or a still image) as a crisp, true-colour ASCII
art player.

    python ascii_eyes.py

Dependencies: pygame, opencv-python, numpy   (see requirements.txt)

Controls
--------
    ESC / close window : quit
    SPACE              : pause / resume
    R                  : replay the reveal-in intro
"""

from __future__ import annotations

import math
import os
import sys

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEO_CENTERED", "1")

import cv2
import numpy as np
import pygame

# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #
SOURCE_PATH = "Acii Eye.JPEG"   # .mp4 / .mov / .avi  or  .jpg / .jpeg / .png

COLS = 336                      # ASCII grid width in characters (high detail)
FONT_SIZE = 10                  # preferred px font size (auto-shrinks to fit)
MIN_FONT_SIZE = 4
VIDEO_MAX_COLS = 220            # videos use a coarser grid so playback stays smooth
COLOR_MODE = "rgb"              # "rgb" (true colour) or "mono" (warm skin tone)
HIDE_BLACKOUTS = True           # hold the previous frame when one goes dark

# 69 glyphs ordered from least to most ink. MAX_GLYPH below leaves the two
# densest ("@" / "$") unused, so bright areas never collapse into a solid
# near-white block; they keep visible glyph texture instead.
RAMP = " .'`^\",:;Il!i><~+_-?][}{1)(|/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$"

# Cell width / glyph height. choose_layout() measures the real font metrics at
# startup (5 px / 9 px = 0.56 for the 9 px cell, 6 / 10 = 0.60 at 10 px) so the
# picture is never stretched; this is only the nominal / fallback value.
CHAR_ASPECT = 0.58

BG_COLOR = (5, 5, 16)           # dark navy
MONO_COLOR = (240, 220, 205)    # warm skin tone

# Glyph palette: 16 levels per channel (16^3 colours) keeps gradients smooth
# while the cache stays small enough for 8 GB laptops. COLOR_GAMMA < 1 lifts
# the ink and COLOR_SATURATION restores (and deepens) the warm colour after
# the lift, so the glyphs read as brightly as the source photo instead of
# washing out. Keep the lift mild (0.76): a stronger lift turns bright skin
# into flat near-white patches that look blown out next to the dark hair.
COLOR_LEVELS = 16
COLOR_GAMMA = 0.76
COLOR_SATURATION = 1.55          # 1.0 = untouched, higher = warmer/deeper colour
GLYPH_ANTIALIAS = False         # crisp 1-bit glyphs (small text stays sharp)
# Synthetic bold: each glyph is stamped at (0,0), (1,0), (0,1), (1,1), i.e. one
# extra pixel right and down. At 12 px the stock bold outline is still only
# ~1 px wide, leaving most of each cell dark; this makes the strokes ~2 px and
# roughly doubles ink coverage, which is what turns the grid from sparse dots
# into a dense photographic image. Set 0 for stock weights.
GLYPH_BOLD = 1
BOLD_KEY = (1, 2, 3)            # transparent colour for composed 1-bit glyphs

# Tone mapping: stretch the 5th-95th percentile band to 0..1, lift the mids
# with GAMMA < 1, then add CONTRAST around mid-grey with a soft S-curve.
# CONTRAST stays close to 1 so highlights keep their texture instead of
# jumping to the densest glyphs, and MAX_GLYPH caps the top of the ramp so
# bright forehead / nose-bridge areas stay warm and grainy, not solid pale.
PCT_LOW, PCT_HIGH = 5.0, 95.0
GAMMA = 0.62
CONTRAST = 1.15                 # slope at mid-grey (a straight alpha=1.1 clips)
MAX_GLYPH = 66                  # densest glyph used ("B"); "@" and "$" unused

# Unsharp mask on the small grid before tone mapping (radius in cells). More
# cells give finer detail; sharpening the downscaled frame restores the local
# contrast that resizing softens, so lashes, iris rings, brows and lips read
# clearly instead of smudging together. 0.0 disables it.
SHARPEN = 0.8
SHARPEN_RADIUS = 1.2

REVEAL_SECONDS = 4.5            # randomized cell reveal-in duration
REVEAL_SEED = 20240607          # fixed seed -> the same intro every time
REVEAL_FADE = 0.25              # fraction of the intro each cell spends fading in
REVEAL_LEVELS = 6               # brightness steps used while a cell fades in

BLACKOUT_RATIO = 0.55           # frame mean below this * reference mean = blackout
FPS_CAP = 30.0
MAX_SAMPLES = 48                # frames sampled for auto-crop + percentiles
THUMB_SIDE = 320                # analysis thumbnails are scaled to this
DARK_LEVEL = 18                 # 0-255, pixels darker than this count as border
GLYPH_CACHE_LIMIT = 80000       # glyph surfaces kept before the cache is reset

STILL_BREATH_PERIOD = 3.6       # seconds per breathing cycle (still images)
STILL_BREATH_DEPTH = 0.03       # brightness swing of the breathing pulse (+/-3%)
BLINK_PERIOD = 6.0              # still-image blink cadence (seconds)
BLINK_SECONDS = 0.45            # still-image blink duration (seconds)
BLINK_SOFTNESS = 0.12           # soft edge of the closing eyelids

VIDEO_EXT = {".mp4", ".mov", ".avi"}
IMAGE_EXT = {".jpg", ".jpeg", ".png"}


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
def die(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def _channel_lut(bright: float):
    """0..255 -> quantised palette value scaled by `bright` (keeps cache small)."""
    step = 256 // COLOR_LEVELS
    lut = []
    for v in range(256):
        lut.append(min(255, (int(round(v * bright)) // step) * step + step // 2))
    return lut


def _s_curve_steepness(contrast: float) -> float:
    """k for 0.5 + 0.5*tanh(k*(x-0.5))/tanh(k/2) with mid-grey slope `contrast`.

    A straight (x - 0.5) * 1.25 + 0.5 pushes bright skin past 1.0, so whole
    regions collapse into the densest glyph. tanh has the same contrast at
    mid-grey but smooth shoulders, keeping the highlights spread over the
    top of the ramp.
    """
    k = contrast
    for _ in range(24):  # fixed-point iteration: slope = k / (2 * tanh(k / 2))
        slope = k / (2.0 * math.tanh(k / 2.0))
        k *= contrast / slope
    return k


S_CURVE = _s_curve_steepness(CONTRAST)


# --------------------------------------------------------------------------- #
# Source analysis: auto-crop box, global percentiles, crop aspect
# --------------------------------------------------------------------------- #
def _thumb(frame, max_side: int = THUMB_SIDE):
    h, w = frame.shape[:2]
    scale = max_side / max(h, w)
    if scale < 1.0:
        frame = cv2.resize(
            frame,
            (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
            interpolation=cv2.INTER_AREA,
        )
    return frame


def _bbox(gray):
    """Normalised (x0, y0, x1, y1) of everything that is not near-black."""
    h, w = gray.shape[:2]
    mask = gray > DARK_LEVEL
    col_hits = mask.sum(axis=0)
    row_hits = mask.sum(axis=1)
    # A row/column only counts as content if at least 1% of it is lit, so a few
    # stray bright pixels (film grain, subtitles) cannot inflate the crop.
    xs = np.flatnonzero(col_hits > max(1, int(0.01 * h)))
    ys = np.flatnonzero(row_hits > max(1, int(0.01 * w)))
    if xs.size == 0 or ys.size == 0:
        return None
    return (xs[0] / w, ys[0] / h, (xs[-1] + 1) / w, (ys[-1] + 1) / h)


def _sanitize(box):
    """Add a hair of padding and refuse degenerate crops."""
    x0, y0, x1, y1 = box
    x0, y0 = max(0.0, x0 - 0.01), max(0.0, y0 - 0.01)
    x1, y1 = min(1.0, x1 + 0.01), min(1.0, y1 + 0.01)
    if x1 - x0 < 0.15 or y1 - y0 < 0.15:
        return (0.0, 0.0, 1.0, 1.0)
    return (x0, y0, x1, y1)


def _median_box(boxes):
    boxes = [b for b in boxes if b is not None]
    if not boxes:
        return (0.0, 0.0, 1.0, 1.0)
    return tuple(float(v) for v in np.median(np.asarray(boxes, dtype=np.float64), axis=0))


def analyze(path: str) -> dict:
    """Sample the source once to derive the crop box and global tone range."""
    ext = os.path.splitext(path)[1].lower()
    is_video = ext in VIDEO_EXT
    thumbs = []  # only downscaled copies are kept, so long clips stay cheap
    fps = FPS_CAP

    if is_video:
        cap = cv2.VideoCapture(path)
        if not cap.isOpened():
            die(f"OpenCV could not open {path!r}")
        fps = cap.get(cv2.CAP_PROP_FPS) or FPS_CAP
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if total > 1:
            picks = np.unique(
                np.linspace(0, total - 1, min(MAX_SAMPLES, total)).astype(int)
            )
            for pos in picks:
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(pos))
                ok, frame = cap.read()
                if ok and frame is not None:
                    thumbs.append(_thumb(frame))
        if not thumbs:  # some containers lie about frame counts
            while len(thumbs) < MAX_SAMPLES:
                ok, frame = cap.read()
                if not ok:
                    break
                thumbs.append(_thumb(frame))
        cap.release()
        if not thumbs:
            die(f"no frames could be decoded from {path!r}")
    else:
        image = cv2.imread(path, cv2.IMREAD_COLOR)
        if image is None:
            die(f"could not read image {path!r}")
        thumbs = [_thumb(image)]

    box = _sanitize(_median_box([_bbox(cv2.cvtColor(t, cv2.COLOR_BGR2GRAY)) for t in thumbs]))

    # Global 5th-95th percentile over every sampled frame. Because the range is
    # fixed for the whole clip, a cell's glyph only changes when its actual
    # brightness changes -- no per-frame re-normalisation, no flicker.
    samples = []
    for thumb in thumbs:
        h, w = thumb.shape[:2]
        x0, x1 = int(box[0] * w), max(int(box[0] * w) + 1, int(round(box[2] * w)))
        y0, y1 = int(box[1] * h), max(int(box[1] * h) + 1, int(round(box[3] * h)))
        gray = cv2.cvtColor(thumb[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
        samples.append(gray.ravel()[::2])

    values = np.concatenate(samples)
    lo, hi = (float(v) for v in np.percentile(values, (PCT_LOW, PCT_HIGH)))
    if hi - lo < 1e-3:
        lo, hi = 0.0, 1.0
    ref_mean = float(values.mean())

    h0, w0 = thumbs[0].shape[:2]
    crop_w = max(1.0, (box[2] - box[0]) * w0)
    crop_h = max(1.0, (box[3] - box[1]) * h0)

    return {
        "is_video": is_video,
        "fps": fps,
        "box": box,
        "lo": lo,
        "hi": hi,
        "ref_mean": ref_mean,
        "aspect": crop_h / crop_w,   # height / width of the cropped picture
    }


# --------------------------------------------------------------------------- #
# Frame access
# --------------------------------------------------------------------------- #
class FrameStream:
    """Yields BGR frames and loops videos forever; images return themselves."""

    def __init__(self, path: str, is_video: bool):
        self.is_video = is_video
        self.fps = FPS_CAP
        self.cap = None
        self.image = None
        if is_video:
            self.cap = cv2.VideoCapture(path)
            fps = self.cap.get(cv2.CAP_PROP_FPS) or FPS_CAP
            self.fps = fps if 1.0 < fps <= 240.0 else FPS_CAP
        else:
            self.image = cv2.imread(path, cv2.IMREAD_COLOR)

    def read(self):
        if not self.is_video:
            return self.image
        ok, frame = self.cap.read()
        if not ok:  # loop
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = self.cap.read()
            if not ok:
                return None
        return frame

    def release(self):
        if self.cap is not None:
            self.cap.release()
            self.cap = None


# --------------------------------------------------------------------------- #
# Frame -> ASCII grid
# --------------------------------------------------------------------------- #
def frame_to_grid(frame, box, lo, hi, rows, cols=None):
    """Crop, resize to the grid, sharpen, tone-map; keep display RGB colour."""
    if cols is None:
        cols = COLS
    h, w = frame.shape[:2]
    x0, y0 = max(0, int(box[0] * w)), max(0, int(box[1] * h))
    x1, y1 = min(w, int(round(box[2] * w))), min(h, int(round(box[3] * h)))
    x1, y1 = max(x0 + 1, x1), max(y0 + 1, y1)
    crop = frame[y0:y1, x0:x1]
    if crop.size == 0:
        crop = frame

    # Resize straight to the grid: choose_layout() already made the grid's
    # on-screen proportions match the crop's pixel aspect ratio.
    small = cv2.resize(crop, (cols, rows), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0

    # Detail enhancement: unsharp mask on the grid's luminance (the colour
    # plane is kept as-is so colours don't ring). Works in every mode and per
    # frame without any cross-frame state, so video does not flicker.
    if SHARPEN > 0.0 and SHARPEN_RADIUS > 0.0:
        blur = cv2.GaussianBlur(gray, (0, 0), sigmaX=SHARPEN_RADIUS)
        gray = np.clip(gray + SHARPEN * (gray - blur), 0.0, 1.0)

    # Tone curve (lo/hi fixed for the whole clip, so no flicker):
    #   1. stretch [lo, hi] -> [0, 1]      (5th..95th percentile band)
    #   2. lift the mids with GAMMA < 1    (shadows separate from the glyphs)
    #   3. S-curve with CONTRAST slope at mid-grey and soft shoulders, so
    #      highlights stay spread instead of merging into the densest glyph
    norm = np.clip((gray - lo) / (hi - lo), 0.0, 1.0)
    norm = np.power(norm, GAMMA)
    norm = 0.5 + 0.5 * np.tanh(S_CURVE * (norm - 0.5)) / math.tanh(S_CURVE / 2.0)

    colors = None
    if COLOR_MODE == "rgb":
        # Display colours: lift the ink (COLOR_GAMMA < 1) so thin strokes look
        # bright, then restore saturation so the lift does not wash the warm
        # skin / gold tikka / blue sclera out into pastel grey. Done once on
        # the tiny grid, never per screen pixel.
        rgb = np.power(cv2.cvtColor(small, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0,
                       COLOR_GAMMA)
        lum = (rgb * np.array([0.299, 0.587, 0.114], np.float32)).sum(axis=2, keepdims=True)
        rgb = np.clip(lum + (rgb - lum) * COLOR_SATURATION, 0.0, 1.0)
        colors = np.rint(rgb * 255.0).astype(np.uint8)
    return norm, colors, float(gray.mean())


def grid_indices(norm):
    """Grayscale -> ramp index.

    Each cell's luminance L in [0, 1] is quantised into len(RAMP) buckets:

        level = round(L * (len(RAMP) - 1))

    RAMP is ordered from least ink (" ") to most ink ("$"). MAX_GLYPH stops
    short of the very densest glyphs: on a dark canvas a wall of "$"/"@"
    reads as a solid pale block, so the top of the ramp is left unused and
    bright skin keeps visible glyph texture.
    """
    idx = np.rint(norm * (len(RAMP) - 1)).astype(np.int32)
    return np.minimum(idx, MAX_GLYPH)


def build_rank(rows: int, cols: int, seed: int = REVEAL_SEED):
    """Random reveal order, normalised to 0..1 (fixed seed -> repeatable intro)."""
    rng = np.random.default_rng(seed)
    order = rng.permutation(rows * cols)
    rank = np.empty(rows * cols, dtype=np.float32)
    rank[order] = np.linspace(0.0, 1.0, rows * cols, endpoint=False, dtype=np.float32)
    return rank.reshape(rows, cols)


def still_row_gain(t: float, rows: int):
    """Per-row brightness gain (0..255) for the still-image breathing + blink."""
    # 0.97 +/- 0.03 -> a gentle 0.94..1.00 swing (stays bright, never clips)
    pulse = 0.97 + STILL_BREATH_DEPTH * math.sin(2.0 * math.pi * t / STILL_BREATH_PERIOD)

    # First blink lands right as the reveal intro ends, then every BLINK_PERIOD.
    phase = (t - REVEAL_SECONDS) % BLINK_PERIOD
    if phase >= BLINK_SECONDS:
        return [min(255, int(round(255 * pulse)))] * rows

    # Eyelids close from the top and bottom towards the middle and reopen:
    # close goes 0 -> 0.9 -> 0, and only rows with |d| < band stay lit
    # (d = -1 at the top row, 0 at the centre, +1 at the bottom row).
    close = 0.9 * math.sin(math.pi * phase / BLINK_SECONDS)
    band = (1.0 + BLINK_SOFTNESS) * (1.0 - close)
    gains = []
    for r in range(rows):
        d = abs((r + 0.5) / rows * 2.0 - 1.0)
        mask = min(1.0, max(0.0, (band - d) / BLINK_SOFTNESS))
        gains.append(min(255, int(round(255 * pulse * mask))))
    return gains


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #
class Renderer:
    """Draws the ASCII grid with a quantised RGB glyph cache and frame reuse.

    The grid is rendered into an off-screen surface and cached; while the grid
    itself has not changed (every still image, and video ticks between new
    frames) the window is just one blit of that cache plus, for stills, a
    multiply-blend for the breathing / blink animation.
    """

    def __init__(self, screen, font, cols: int, rows: int, color_mode: str):
        self.screen = screen
        self.font = font
        self.cols = cols
        self.rows = rows
        self.color_mode = color_mode
        self.cell_w = font.size("M")[0]
        # Rows advance by the glyph height (tight leading, not the font's extra
        # line gap): ~25% more rows and ink for the same window height.
        self.line_h = font.get_height()
        self.width = cols * self.cell_w
        self.height = rows * self.line_h
        self.monospace = len({font.size(c)[0] for c in "MWil.@"}) == 1

        self._glyphs = {}
        self._frame = pygame.Surface((self.width, self.height)).convert()
        self._version = None
        self._mult = pygame.Surface((1, rows)).convert()

        # Normal palette LUT, and the reveal-in mask: one brightness byte per
        # cell (0 = not revealed yet), scaled up to the window and multiplied
        # over the cached frame.
        self._palette = _channel_lut(1.0)
        self._mask = pygame.Surface((cols, rows)).convert()
        self._mask_big = pygame.Surface((self.width, self.height)).convert()
        self._reveal_lut = np.rint(
            np.linspace(0.25, 1.0, REVEAL_LEVELS) * 255.0
        ).astype(np.uint8)

    def _glyph(self, char: str, color):
        """Cached glyph surface, optionally thickened with synthetic bold."""
        cache = self._glyphs
        key = (char, color)
        surf = cache.get(key)
        if surf is None:
            if len(cache) >= GLYPH_CACHE_LIMIT:
                cache.clear()
            base = self.font.render(char, GLYPH_ANTIALIAS, color)
            surf = base
            if GLYPH_BOLD > 0:
                w, h = base.get_size()
                size = (w + GLYPH_BOLD, h + GLYPH_BOLD)
                if GLYPH_ANTIALIAS:
                    surf = pygame.Surface(size, pygame.SRCALPHA)
                else:
                    surf = pygame.Surface(size)
                    surf.fill(BOLD_KEY)
                    surf.set_colorkey(BOLD_KEY)
                surf.blit(base, (0, 0))
                for dx in range(GLYPH_BOLD + 1):
                    for dy in range(GLYPH_BOLD + 1):
                        if dx or dy:
                            surf.blit(base, (dx, dy))
            cache[key] = surf
        return surf

    def _blit_bold(self, surface, image, pos):
        """Blit a rendered row and stamp the synthetic-bold offsets too."""
        surface.blit(image, pos)
        if GLYPH_BOLD > 0:
            x, y = pos
            for dx in range(GLYPH_BOLD + 1):
                for dy in range(GLYPH_BOLD + 1):
                    if dx or dy:
                        surface.blit(image, (x + dx, y + dy))

    def draw(self, idx, colors, version, rank=None, progress: float = 1.0, still_t=None):
        if version != self._version:
            self._render_frame(idx, colors)
            self._version = version
        self.screen.blit(self._frame, (0, 0))
        if rank is not None and progress < 1.0:
            self._apply_reveal(rank, progress)
        if still_t is not None:
            self._apply_still_light(self.screen, still_t)

    def _render_frame(self, idx, colors):
        surf = self._frame
        surf.fill(BG_COLOR)
        idx_rows = idx.tolist()
        line_h, cell_w = self.line_h, self.cell_w

        if self.color_mode != "rgb" and self.monospace:
            # Mono fast path: one string per row, stamped bold like the glyphs.
            for r, row in enumerate(idx_rows):
                text = "".join(RAMP[v] for v in row)
                if text.strip():
                    img = self.font.render(text, GLYPH_ANTIALIAS, MONO_COLOR)
                    self._blit_bold(surf, img, (0, r * line_h))
            return

        lut = self._palette
        glyph = self._glyph
        cols = range(self.cols)
        blits = []
        append = blits.append
        if self.color_mode == "rgb" and colors is not None:
            color_rows = colors.tolist()
            for r, row in enumerate(idx_rows):
                y = r * line_h
                crow = color_rows[r]
                for c in cols:
                    ch = RAMP[row[c]]
                    if ch == " ":
                        continue
                    cr, cg, cb = crow[c]
                    append((glyph(ch, (lut[cr], lut[cg], lut[cb])), (c * cell_w, y)))
        else:
            for r, row in enumerate(idx_rows):
                y = r * line_h
                for c in cols:
                    ch = RAMP[row[c]]
                    if ch == " ":
                        continue
                    append((glyph(ch, MONO_COLOR), (c * cell_w, y)))
        if blits:
            surf.blits(blits)

    def _apply_reveal(self, rank, progress):
        """Darken not-yet-revealed cells with one multiplied brightness mask.

        The full frame is already blitted; this builds a cols x rows mask
        (0 where hidden, 25%..100% while fading in), scales it up with
        nearest-neighbour so every cell stays a crisp block, and multiplies
        it over the window in a single blend. Two cheap blits regardless of
        grid size, so the reveal intro stays smooth on the dense grid.
        """
        fade = np.clip((progress - rank) / REVEAL_FADE, 0.0, 1.0)
        level = np.rint(fade * (REVEAL_LEVELS - 1)).astype(np.int32)
        vals = np.where(progress > rank, self._reveal_lut[level], 0).astype(np.uint8)
        rgb = np.ascontiguousarray(np.repeat(vals[:, :, None], 3, axis=2).transpose(1, 0, 2))
        pygame.surfarray.blit_array(self._mask, rgb)
        pygame.transform.scale(self._mask, (self.width, self.height), self._mask_big)
        self.screen.blit(self._mask_big, (0, 0), special_flags=pygame.BLEND_RGB_MULT)

    def _apply_still_light(self, surface, t: float):
        gains = still_row_gain(t, self.rows)
        if min(gains) == max(gains):
            v = gains[0]
            if v < 255:
                surface.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
            return

        small = self._mult
        for r, v in enumerate(gains):
            small.set_at((0, r), (v, v, v))
        big = pygame.transform.smoothscale(small, (self.width, self.height))
        surface.blit(big, (0, 0), special_flags=pygame.BLEND_RGB_MULT)


# --------------------------------------------------------------------------- #
# Window / font setup
# --------------------------------------------------------------------------- #
def load_font(size: int):
    """Prefer a bold monospace face: thicker strokes stay legible when small."""
    for name in ("consolas", "cascadiamono", "dejavusansmono", "liberationmono",
                 "couriernew", "menlo", "monaco"):
        path = pygame.font.match_font(name, bold=True) or pygame.font.match_font(name)
        if path:
            return pygame.font.Font(path, size)
    return pygame.font.Font(None, size)


def choose_layout(aspect: float, desktop, cols=None):
    """Pick the font (FONT_SIZE unless it would overflow) and the row count.

    rows = cols * aspect * (cell width / glyph height): the cell aspect is
    measured from the selected font so the picture is never stretched
    vertically (a monospace cell is taller than it is wide). Starts at
    FONT_SIZE and steps down only if the window would overflow the desktop;
    the height budget leaves room for the title bar and taskbar.
    """
    if cols is None:
        cols = COLS
    max_w = max(320, int(desktop.current_w * 0.94))
    max_h = max(240, int(desktop.current_h * 0.88))
    chosen = None
    for size in range(FONT_SIZE, MIN_FONT_SIZE - 1, -1):
        font = load_font(size)
        cell_w, cell_h = font.size("M")[0], font.get_height()
        cell_aspect = cell_w / cell_h if cell_h > 0 else CHAR_ASPECT
        rows = max(8, min(int(round(cols * aspect * cell_aspect)), 200))
        chosen = (font, rows)
        if cols * cell_w <= max_w and rows * cell_h <= max_h:
            break
    return chosen


# --------------------------------------------------------------------------- #
# Main loop
# --------------------------------------------------------------------------- #
def main() -> None:
    if not os.path.isfile(SOURCE_PATH):
        die(f"SOURCE_PATH not found: {SOURCE_PATH!r}")

    ext = os.path.splitext(SOURCE_PATH)[1].lower()
    if ext not in VIDEO_EXT and ext not in IMAGE_EXT:
        die("SOURCE_PATH must be .mp4/.mov/.avi or .jpg/.jpeg/.png")

    info = analyze(SOURCE_PATH)
    is_video = info["is_video"]

    pygame.init()
    pygame.display.set_caption(f"ASCII Eyes - {os.path.basename(SOURCE_PATH)}")
    # Stills use the full fine grid; videos are capped to a coarser one so
    # per-frame rendering keeps up with playback.
    cols = min(COLS, VIDEO_MAX_COLS) if is_video else COLS
    font, rows = choose_layout(info["aspect"], pygame.display.Info(), cols)
    screen = pygame.display.set_mode((cols * font.size("M")[0], rows * font.get_height()))
    renderer = Renderer(screen, font, cols, rows, COLOR_MODE)
    stream = FrameStream(SOURCE_PATH, is_video)
    rank = build_rank(rows, cols)
    clock = pygame.time.Clock()

    interval = 1.0 / min(FPS_CAP, max(6.0, stream.fps))
    version = 0

    first = stream.read()
    if first is None:
        die("the source produced no decodable frames")
    norm, colors, _ = frame_to_grid(first, info["box"], info["lo"], info["hi"], rows, cols)
    idx = grid_indices(norm)
    version += 1

    intro_elapsed = 0.0
    intro_active = True
    anim_t = 0.0
    acc = 0.0
    paused = False
    running = True

    try:
        while running:
            dt = min(clock.tick(60) / 1000.0, 0.1)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    elif event.key == pygame.K_SPACE:
                        paused = not paused
                    elif event.key == pygame.K_r:
                        intro_elapsed = 0.0
                        intro_active = True

            if not running:
                break

            if not paused:
                anim_t += dt
                if intro_active:
                    intro_elapsed += dt
                    if intro_elapsed >= REVEAL_SECONDS:
                        intro_elapsed = REVEAL_SECONDS
                        intro_active = False

                # A still image is converted once; only video needs new frames.
                if is_video:
                    acc += dt
                    if acc >= interval:
                        acc = 0.0
                        frame = stream.read()
                        if frame is not None:
                            nrm, rgb, brightness = frame_to_grid(
                                frame, info["box"], info["lo"], info["hi"], rows, cols
                            )
                            # Hold the last good grid through fades to black.
                            blackout = (
                                HIDE_BLACKOUTS
                                and version > 0
                                and brightness < info["ref_mean"] * BLACKOUT_RATIO
                            )
                            if not blackout:
                                idx = grid_indices(nrm)
                                colors = rgb
                                version += 1

            progress = min(1.0, intro_elapsed / REVEAL_SECONDS)
            renderer.draw(
                idx, colors, version,
                rank if intro_active else None, progress,
                None if is_video else anim_t,
            )
            pygame.display.flip()
    finally:
        stream.release()
        pygame.quit()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
