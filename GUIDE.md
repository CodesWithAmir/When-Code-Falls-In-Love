# ASCII Eyes — Simple Tuning Guide

Sab settings `ascii_eyes.py` ke top par **Configuration** section (line ~35-110) me hain.
File ko Notepad/VS Code me kholo, value badlo, save karo, phir dobara chalao:

```
cd E:\ASCII
venv\Scripts\python.exe ascii_eyes.py
```

Chalne ke baad: `R` = reveal intro dobara dekho, `SPACE` = pause, `ESC` = band.
Har setting badalne ke baad **ek hi cheez** badlo — phir pata chalta hai kya asar hua.
Neeche jo "Default" likha hai wahi abhi file me hai, kuch bigad jaye to wapas wahi daal do.

---

## 1. Sabse Zyada Kaam Ke 6 Knobs (pehle yehi try karo)

| Setting | Default | Kya karta hai | Badhane se | Ghatane se |
|---|---|---|---|---|
| `COLS` | `336` | Grid ki width (particles ki sankhya) | Zyada detail, sharper picture; slow | Coarser, fast; zyada "ASCII" look |
| `SHARPEN` | `0.8` | Detail sharpening (unsharp mask) | Aur crisp lashes/iris/brows; zyada ho to halo/busy | Soft/clean look; `0.0` = band |
| `SHARPEN_RADIUS` | `1.2` | Sharpening ka area (cells me) | Mota/bara sharpening, zyada halo risk | Bareek sharpening, sirf edges |
| `COLOR_SATURATION` | `1.55` | Colour ki depth/warmth | Zyada golden/orange skin | Halka/neutral; `1.0` = original |
| `COLOR_GAMMA` | `0.76` | Ink ki brightness (colour) | Dark/rich, highlights safe | Bright, par zyada neeche white patches |
| `MAX_GLYPH` | `66` | Ramp ka sabse dense glyph | Denser highlights (`67` = `%`, `68` = `$`... max `68`) | Highlight halke/grainy; blown-white se bachne ke liye |

> `MAX_GLYPH` limit: ramp me 69 glyphs hain (index `0..68`). `66` = `B`, `67` = `@`, `68` = `$`.
> `68` par highlights solid pale block ban sakte hain — isliye default `66` hai.

---

## 2. Picture Ki Clarity / Tone

| Setting | Default | Kya karta hai | Tip |
|---|---|---|---|
| `GAMMA` | `0.62` | Grayscale tone lift (mid-tones) | Ghatao (`0.55`) = bright/airy; badhao (`0.70`) = dark/moody contrast |
| `CONTRAST` | `1.15` | Soft S-curve ka mid-grey slope | `1.05` = soft, `1.25` = punchy (zyada par highlights jump karenge) |
| `PCT_LOW`, `PCT_HIGH` | `5.0, 95.0` | Kaunsa brightness band `0..1` me stretch hoga | Chhota band (`3, 97`) = zyada contrast, bara band (`8, 92`) = safe/flat. Hamesha `PCT_LOW < PCT_HIGH` |
| `COLOR_LEVELS` | `16` | Per-channel colour steps (`16^3` colours) | **Power of two** rakho: `8`, `16`, `32`. Zyada = smooth gradients, par cache bara |
| `GLYPH_BOLD` | `1` | Synthetic bold (glyph 1px right+down stamp) | `0` = patle glyphs, zyada dark/sparse |
| `GLYPH_ANTIALIAS` | `False` | Smooth vs crisp glyph edges | Default crisp hi behtar hai; `True` thoda soft par blurry |

**Clarity badhani ho:**
- `SHARPEN = 1.0`, `SHARPEN_RADIUS = 1.0–1.2`
- `COLS = 380–420` (window ka font auto shrink hoga)
- `FONT_SIZE = 11–12` (agar screen allow kare; 1080p par 336 cols ke liye 9 hi fit hota hai)

**Zyada soft / clean chahiye:**
- `SHARPEN = 0.5`, `SHARPEN_RADIUS = 1.0`
- `COLOR_LEVELS = 32`

---

## 3. Colour

| Setting | Default | Kya karta hai |
|---|---|---|
| `COLOR_MODE` | `"rgb"` | `"rgb"` = true colour, `"mono"` = single warm tone |
| `BG_COLOR` | `(5, 5, 16)` | Background (dark navy) |
| `MONO_COLOR` | `(240, 220, 205)` | Mono mode ka ink colour |

Colour tune karne ka simple tarika:
- **Aur warm/golden:** `COLOR_SATURATION = 1.65–1.70` ya `COLOR_GAMMA = 0.74`
- **Highlight blown lag rahe hain:** `COLOR_GAMMA` badhao (`0.78–0.80`) ya `MAX_GLYPH = 64`
- **Bleak/peach lag raha hai:** `COLOR_SATURATION = 1.40–1.45`
- **Overall bright chahiye:** `COLOR_GAMMA = 0.70` (thoda `SHARPEN`/`CONTRAST` ke saath balance karo)

---

## 4. Window Size / Speed

| Setting | Default | Kya karta hai |
|---|---|---|
| `FONT_SIZE` | `10` | Preferred font px; window fit na ho to apne aap chhota hota hai (`MIN_FONT_SIZE = 4` tak) |
| `MIN_FONT_SIZE` | `4` | Font isse chhota nahi hoga |
| `VIDEO_MAX_COLS` | `220` | Videos ke liye max columns (smooth playback ke liye) — `COLS` se bara asar nahi karta |
| `FPS_CAP` | `30.0` | Max frames per second (videos) |
| `GLYPH_CACHE_LIMIT` | `80000` | Glyph cache limit; memory kam ho to ghatao (`30000`), warna chhodo |
| `CHAR_ASPECT` | `0.58` | Sirf fallback aspect (real metrics font se liye jate hain) |

- Window **screen ke 94% width / 88% height** ke andar fit hota hai. Bara window chahiye to `COLS`/`FONT_SIZE` kam karo, ya chhoti screen par `FONT_SIZE` ghat jayega.
- **Speed** chahiye (video/laptop slow): `COLS = 260`, `SHARPEN_RADIUS = 1.0`, `COLOR_LEVELS = 8`, `VIDEO_MAX_COLS = 180`.
- Asli speed test karne ke liye terminal me output dekho; still image par cached frame ~1 ms me blit hota hai (breathing/blink bhi smooth).

---

## 5. Intro, Breathing, Blink (Animation)

| Setting | Default | Kya karta hai |
|---|---|---|
| `REVEAL_SECONDS` | `4.5` | Reveal intro ki total duration (seconds) |
| `REVEAL_SEED` | `20240607` | Intro ka random pattern; badlo to naya pattern, same rakho to repeatable |
| `REVEAL_FADE` | `0.25` | Intro ka kitna hissa fade me lage |
| `REVEAL_LEVELS` | `6` | Fade ke brightness steps |
| `STILL_BREATH_PERIOD` | `3.6` | Breathing cycle (seconds) |
| `STILL_BREATH_DEPTH` | `0.03` | Breathing ki brightness swing (±3%) — `0.0` = band |
| `BLINK_PERIOD` | `6.0` | Kitne second me ek blink (still image) |
| `BLINK_SECONDS` | `0.45` | Blink ki duration |
| `BLINK_SOFTNESS` | `0.12` | Eyelid edge ki softness |

Fast intro chahiye: `REVEAL_SECONDS = 2.5`. Blink band karna ho: `BLINK_PERIOD = 9999`.
Sirf still photo par blink/breathing lagta hai, video par nahi.

---

## 6. Source / Blackout

| Setting | Default | Kya karta hai |
|---|---|---|
| `SOURCE_PATH` | `"Acii Eye.JPEG"` | Photo ya video file (`.jpg/.jpeg/.png` ya `.mp4/.mov/.avi`) |
| `HIDE_BLACKOUTS` | `True` | Achanak aane wale dark frames par purana frame roke rakhta hai |
| `BLACKOUT_RATIO` | `0.55` | Kitna dark frame blackout maana jaye (reference mean ka ratio) |
| `DARK_LEVEL` | `18` | Auto-crop me border detect karne ki darkness (0-255) |
| `MAX_SAMPLES` | `48` | Analysis ke liye kitne frames sample ho |
| `THUMB_SIDE` | `320` | Analysis thumbnail size |

Source badalne par bas `SOURCE_PATH` me nayi file ka naam likho (same folder me rakho, ya poora path do).
Agar photo ke edges par patti aa rahi ho to `DARK_LEVEL` `18 → 28` karo; `HIDE_BLACKOUTS = False` video ke dark scenes dikhata hai.

---

## 7. Ready-Made Recipes (copy-paste)

**A. Maximum clarity (default se bhi zyada sharp):**
```python
COLS = 380
SHARPEN = 1.0
SHARPEN_RADIUS = 1.1
```

**B. Soft, clean, "premium" look:**
```python
COLS = 336
SHARPEN = 0.55
SHARPEN_RADIUS = 1.0
COLOR_LEVELS = 32
```

**C. Zyada warm / golden skin:**
```python
COLOR_SATURATION = 1.68
COLOR_GAMMA = 0.74
```

**D. Highlights thode aur safe (koi white patch nahi):**
```python
COLOR_GAMMA = 0.80
MAX_GLYPH = 64
CONTRAST = 1.10
```

**E. Fast / low-memory laptop:**
```python
COLS = 260
VIDEO_MAX_COLS = 180
COLOR_LEVELS = 8
GLYPH_CACHE_LIMIT = 40000
```

**F. Chhota window (screen par fit na ho):**
```python
COLS = 220
FONT_SIZE = 9
```

---

## 8. Testing Ke Tips

1. **Ek baar me ek setting** badlo → save → chalao → `R` dabao aur intro/full frame dekho.
2. **Default wapas:** upar table me diye default numbers hi likh do (ya file ki copy pehle bana lo: `copy ascii_eyes.py ascii_eyes_backup.py`).
3. **Turant output file me dekhna ho (optional):** kisi bhi change ke baad chala kar `SPACE` se pause karo aur screen par compare karo — ye sabse fast feedback hai.
4. **Video mode:** video file ka `SOURCE_PATH` do, `VIDEO_MAX_COLS` (default 220) se smooth rakho; bahut slow lage to `SHARPEN_RADIUS = 1.0` ya `VIDEO_MAX_COLS = 180`.
5. Koi setting galat type ho jaye (jaise `COLOR_MODE = "RBG"`) to script error ke saath band ho jayegi — value theek karke wapas chalao.
6. `COLOR_LEVELS` hamesha power of two (`8/16/32`) rakho; `PCT_LOW < PCT_HIGH`; `MAX_GLYPH` `0–68` ke beech.

---

## 9. Chhedne Ki Zaroorat Nahi (internal / advanced)

Ye aam taur par touch nahi karne:
`RAMP` (glyph order), `BOLD_KEY`, `REVEAL_SEED` (jab tak naya pattern na chahiye), `VIDEO_EXT`/`IMAGE_EXT`, aur functions (`frame_to_grid`, `choose_layout`, `Renderer`, `FrameStream`, `main`) — sirf upar ki config values se hi tuning karo.
