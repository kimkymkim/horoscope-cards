# ─────────────────────────────────────────────
# 1. SETUP
# Load the tools, your settings, and the screen's measurements.
# ─────────────────────────────────────────────

import requests                               # visits web addresses
from PIL import Image, ImageDraw, ImageFont   # make images, draw on them, measure text
from pathlib import Path                      # handles folders and file paths
from datetime import date                     # turns "2026-12-18" into "Dec 18"
import subprocess                             # lets the script open files in Preview
import os                                     # reads settings GitHub passes in
import struct                                 # packs numbers into bytes for the board

# Your settings. On GitHub they come from the locked "Secrets" section;
# on your Mac they come from config.py (which never gets uploaded).
try:
    from config import API_NINJAS_KEY, SIGN
except ImportError:
    API_NINJAS_KEY = os.environ["API_NINJAS_KEY"]
    SIGN = os.environ.get("SIGN", "cancer")
ON_GITHUB = "GITHUB_ACTIONS" in os.environ

# The screen's size and layout, in pixels.
SCREEN_W = 200          # screen width
SCREEN_H = 200          # screen height
MARGIN = 4              # empty space around the edges (your setting)
HEADER_H = 29           # room at the top for the crab, date and page number
LINE_HEIGHT = 16        # distance from one line of text to the next (10 lines per page)

# Fonts live in the "fonts" folder next to this script.
FONTS = Path(__file__).parent / "fonts"
HEADER_FONT = ImageFont.truetype(str(FONTS / "UnifrakturMaguntia-Book.ttf"), 20)  # gothic blackletter
TITLE_FONT = ImageFont.truetype(str(FONTS / "UnifrakturMaguntia-Book.ttf"), 22)   # "Cancer" on the intro card

# Artwork lives in the "art" folder next to this script.
ART = Path(__file__).parent / "art"

FONT = ImageFont.truetype(str(FONTS / "IMFellEnglish-Regular.ttf"), 16)           # old-print serif for the reading

# Work out how much text fits, from the numbers above.
TEXT_W = SCREEN_W - 2 * MARGIN                                      # usable width
LINES_PER_PAGE = (SCREEN_H - HEADER_H - 2 * MARGIN) // LINE_HEIGHT  # lines per page


# ─────────────────────────────────────────────
# PIXEL ICONS
# Each icon is a grid: X = black pixel, . = white pixel.
# Edit the grid to change the drawing.
# ─────────────────────────────────────────────

CRAB = [
    ".XX.........XX.",
    "X..X.......X..X",
    "XX.X.......X.XX",
    ".XX.........XX.",
    "..X..XXXXX..X..",
    "...XXXXXXXXX...",
    ".XXXX.XXX.XXXX.",   # the two gaps here are the eyes
    "X.XXXXXXXXXXX.X",
    ".X.XX.XXX.XX.X.",   # the gaps here shape the smile
    "X..X.X...X.X..X",
]
ICON_SCALE = 2   # draw each grid pixel as a 2×2 block on screen

# The same crab with its claws snapped shut, for the intro animation.
CRAB_CLOSED = [
    "..X.........X..",
    ".XXX.......XXX.",
    ".XXX.......XXX.",
    "..X.........X..",
] + CRAB[4:]

# Pointy four-point stars in three sizes (large, medium, small).
SPARKLES = {
    "L": [".....X.....", ".....X.....", "....XXX....", "....XXX....", "...XXXXX...",
          "XXXXXXXXXXX",
          "...XXXXX...", "....XXX....", "....XXX....", ".....X.....", ".....X....."],
    "M": ["...X...", "...X...", "..XXX..", "XXXXXXX", "..XXX..", "...X...", "...X..."],
    "S": ["..X..", "..X..", ".XXX.", "..X..", "..X.."],
}

# The crab mid-blink: its two eye gaps filled in.
CRAB_BLINK = CRAB[:6] + [".XXXXXXXXXXXXX."] + CRAB[7:]

# Where the stars sit on the intro card: (x, y, size), in the order they pop in.
STARS = [(132, 52, "L"), (70, 56, "M"), (150, 96, "M"), (50, 96, "S"), (72, 128, "S"), (128, 128, "S")]
# The same spots with sizes swapped, for a final twinkle.
STARS_TWINKLE = [(132, 52, "M"), (70, 56, "L"), (150, 96, "S"), (50, 96, "M"), (72, 128, "S"), (128, 128, "S")]

# A 4×4 pattern for fading: each pixel switches on at a different level.
BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]

# Moon phases: how far the "bite" is shifted. Bigger = fatter crescent. None = no moon yet.
MOON_THIN, MOON_MID, MOON_FULL = 2, 4, 6

# Shooting star positions, as (head x, head y), for a 3-frame streak.
SHOOTING = [(118, 30), (136, 38), (154, 46)]


def build_intro_sequence(title):
    # The whole intro as a list of frames. Each frame is a dict describing
    # what to draw; "ms" is how long to hold it. Read it top to bottom.
    seq = []
    base = dict(crab=CRAB, stars=[], moon=None, fade=0, shooting=None)

    def add(ms, **changes):
        base.update(changes)
        seq.append(dict(base, ms=ms))

    add(300)                                         # 1. border and crab alone
    add(150, stars=STARS[:3])                        # 2. stars pop in
    add(150, stars=STARS)
    add(150, moon=MOON_MID)                          # 3. the moon waxes
    add(200, moon=MOON_FULL)
    add(150, fade=0.25)                              # 4. the name fades in as a whole word
    add(150, fade=0.5)
    add(250, fade=1)
    add(150, crab=CRAB_BLINK)                        # 5. blink...
    add(150, crab=CRAB_CLOSED)                       #    ...and snap
    add(100, crab=CRAB, shooting=SHOOTING[0])        # 6. a shooting star
    add(100, shooting=SHOOTING[2])
    add(500, shooting=None)                          # 7. settle
    return seq

def build_home_loop(final):
    # The Home screen's gentle loop: the finished title card, with one small
    # moment about every 4 seconds. Each step is (frame, ms to hold it).
    def f(**changes):
        return dict(final, **changes)
    return [
        (f(), 4000),
        (f(stars=STARS_TWINKLE), 400),             # stars twinkle
        (f(), 4000),
        (f(crab=CRAB_BLINK), 350),                 # crab blinks
        (f(), 4000),
        (f(shooting=SHOOTING[0]), 350),            # a shooting star
        (f(shooting=SHOOTING[2]), 350),
        (f(), 4000),
        (f(crab=CRAB_CLOSED), 350),                # snap, snap
        (f(), 350),
        (f(crab=CRAB_CLOSED), 350),
    ]

# ─────────────────────────────────────────────
# 2. GET THE READING
# Ask API Ninjas for today's horoscope.
# ─────────────────────────────────────────────

def get_reading(sign):
    response = requests.get(
        "https://api.api-ninjas.com/v1/horoscope",
        params={"zodiac": sign},
        headers={"X-Api-Key": API_NINJAS_KEY},
        timeout=10,
    )
    response.raise_for_status()      # stop with a clear error if it failed
    return response.json()           # {'date': ..., 'sign': ..., 'horoscope': ...}


# ─────────────────────────────────────────────
# 3. SPLIT INTO PAGES
# Break the reading into lines that fit the screen's width,
# then group those lines into screen-sized pages.
# ─────────────────────────────────────────────

def wrap_text(text, font, max_width):
    # Build lines word by word, measuring each in real pixels.
    words = text.split()
    lines = []
    current = ""
    for word in words:
        test = word if not current else current + " " + word
        if font.getlength(test) <= max_width:
            current = test               # still fits: keep adding to this line
        else:
            lines.append(current)        # too wide: finish this line...
            current = word               # ...and start a new one with this word
    if current:
        lines.append(current)            # don't forget the last line
    return lines

def split_into_pages(lines, per_page):
    # Chop the list of lines into groups of per_page.
    return [lines[i:i + per_page] for i in range(0, len(lines), per_page)]


# ─────────────────────────────────────────────
# 4. DRAW THE CARDS
# Turn each page of text into a 200×200 black-and-white image.
# ─────────────────────────────────────────────

def draw_icon(draw, grid, x, y, scale):
    # Paint every "X" in the grid as a black square of size scale×scale.
    for row, line in enumerate(grid):
        for col, ch in enumerate(line):
            if ch == "X":
                left = x + col * scale
                top = y + row * scale
                draw.rectangle([left, top, left + scale - 1, top + scale - 1], fill=0)

def draw_sparkle(draw, size, x, y):
    # Stamp a pointy star centred on (x, y).
    grid = SPARKLES[size]
    half = len(grid) // 2
    for row, line in enumerate(grid):
        for col, ch in enumerate(line):
            if ch == "X":
                draw.point((x - half + col, y - half + row), fill=0)

def draw_moon(draw, phase):
    # A crescent: a black disc with a white disc laid over it, shifted up-right.
    cx, cy, r = 100, 50, 10
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=0)
    ox, oy = phase, -phase * 0.8
    draw.ellipse([cx + ox - (r - 1), cy + oy - (r - 1), cx + ox + (r - 1), cy + oy + (r - 1)], fill=1)

def draw_shooting_star(draw, x, y):
    # A small star head with a straight tail trailing up and to the left.
    draw.line([(x - 12, y - 6), (x - 2, y - 1)], fill=0, width=1)
    draw_sparkle(draw, "M", x, y)

def draw_intro(frame, title):
    # Start from the baroque border (drawn once, saved in art/).
    img = Image.open(ART / "intro_border.png").convert("1")
    draw = ImageDraw.Draw(img)
    draw.fontmode = "1"

    if frame["moon"] is not None:
        draw_moon(draw, frame["moon"])

    # The crab, big (4×) and centred.
    crab, scale = frame["crab"], 4
    crab_w = len(crab[0]) * scale
    crab_h = len(crab) * scale
    draw_icon(draw, crab, (SCREEN_W - crab_w) // 2, 92 - crab_h // 2, scale)

    # The sign's name in blackletter, faded in. E-ink has no grey, so a
    # "fade" shows only some of the letter's pixels in an even pattern:
    # a quarter of them, then half, then all.
    if frame["fade"]:
        title_w = TITLE_FONT.getlength(title)
        word = Image.new("1", (SCREEN_W, SCREEN_H), 1)
        ImageDraw.Draw(word).text(((SCREEN_W - title_w) / 2, 136), title, font=TITLE_FONT, fill=0)
        wp, ip = word.load(), img.load()
        for y in range(SCREEN_H):
            for x in range(SCREEN_W):
                if wp[x, y] == 0 and BAYER[y % 4][x % 4] < frame["fade"] * 16:
                    ip[x, y] = 0

    for x, y, size in frame["stars"]:
        draw_sparkle(draw, size, x, y)

    if frame["shooting"]:
        draw_shooting_star(draw, *frame["shooting"])

    return img

def draw_page(lines, number, total, header):
    # A blank white canvas. Mode "1" means pure black and white,
    # exactly like the e-ink screen (1 = white, 0 = black).
    img = Image.new("1", (SCREEN_W, SCREEN_H), 1)
    draw = ImageDraw.Draw(img)
    draw.fontmode = "1"            # no smoothing: crisp pixels, like the screen

    # Header: crab icon, then the date, on the left; "1/2" on the right.
    draw_icon(draw, CRAB, MARGIN, MARGIN, ICON_SCALE)
    icon_w = len(CRAB[0]) * ICON_SCALE
    icon_h = len(CRAB) * ICON_SCALE
    text_y = MARGIN + 1                      # centres the date on the crab
    draw.text((MARGIN + icon_w + 6, text_y), header, font=HEADER_FONT, fill=0)
    page_label = f"{number}/{total}"
    label_w = HEADER_FONT.getlength(page_label)
    draw.text((SCREEN_W - MARGIN - label_w, text_y), page_label, font=HEADER_FONT, fill=0)

    # A thin rule just under the crab.
    rule_y = MARGIN + icon_h + 3
    draw.line([(MARGIN, rule_y), (SCREEN_W - MARGIN, rule_y)], fill=0, width=1)

    # The reading, one line at a time.
    top = MARGIN + HEADER_H
    for i, line in enumerate(lines):
        draw.text((MARGIN, top + i * LINE_HEIGHT), line, font=FONT, fill=0)

    return img


# ─────────────────────────────────────────────
# 5. PACK FOR THE BOARD
# The board can't open PNGs easily, so we also save every card as raw
# pixels: 200×200, 1 bit per pixel (1 = black), 5000 bytes per card.
# Everything for the day goes into ONE file, today.bin, so the board
# downloads once:
#   "HORO" | date (10 letters) | number of intro frames | number of pages
#   | how long to hold each intro frame (ms) | intro frames | pages
#   | "LOOP" | number of home-loop steps | how long to hold each (ms) | loop frames
# ─────────────────────────────────────────────

def to_bits(img):
    px = img.convert("1").load()
    data = bytearray()
    for y in range(SCREEN_H):
        for xb in range(0, SCREEN_W, 8):
            b = 0
            for i in range(8):
                if px[xb + i, y] == 0:       # black pixel
                    b |= 0x80 >> i
            data.append(b)
    return bytes(data)


# ─────────────────────────────────────────────
# 6. RUN IT
# ─────────────────────────────────────────────

reading = get_reading(SIGN)
text = reading["horoscope"]

# "2026-12-18" → "December 18", for the header. The crab replaces the sign name.
header = date.fromisoformat(reading["date"]).strftime("%B %-d")

lines = wrap_text(text, FONT, TEXT_W)
pages = split_into_pages(lines, LINES_PER_PAGE)

# On GitHub, cards go in the "cards" folder; on your Mac, in "output".
out = Path("cards" if ON_GITHUB else "output")
out.mkdir(exist_ok=True)
previews = []

# The intro card: one image per animation frame, plus a GIF preview.
intro = build_intro_sequence(reading["sign"])
intro_imgs = [draw_intro(frame, reading["sign"]) for frame in intro]
gif = [img.resize((SCREEN_W * 3, SCREEN_H * 3), Image.NEAREST).convert("P") for img in intro_imgs]
gif[0].save(out / "intro_preview.gif", save_all=True, append_images=gif[1:],
            duration=[frame["ms"] for frame in intro], loop=0)
previews.append(str(out / "intro_preview.gif"))

page_imgs = []
for number, page in enumerate(pages, start=1):
    img = draw_page(page, number, len(pages), header)
    page_imgs.append(img)
    big = img.resize((SCREEN_W * 3, SCREEN_H * 3), Image.NEAREST)
    big.save(out / f"page_{number}_preview.png")      # 3× copy, easy to look at
    previews.append(str(out / f"page_{number}_preview.png"))

# The one file the board downloads.
packed = bytearray(b"HORO")
packed += reading["date"][:10].encode("ascii")
packed += bytes([len(intro_imgs), len(page_imgs)])
packed += b"".join(struct.pack("<H", frame["ms"]) for frame in intro)
packed += b"".join(to_bits(img) for img in intro_imgs)
packed += b"".join(to_bits(img) for img in page_imgs)
home_loop = build_home_loop(intro[-1])
packed += b"LOOP" + bytes([len(home_loop)])
packed += b"".join(struct.pack("<H", ms) for _, ms in home_loop)
packed += b"".join(to_bits(draw_intro(frame, reading["sign"])) for frame, _ in home_loop)
(out / "today.bin").write_bytes(packed)

print(f"Saved {len(intro_imgs)} intro frames and {len(page_imgs)} pages "
      f"({len(packed)} bytes) to the {out} folder")

# On your Mac, open the previews in Preview automatically.
if not ON_GITHUB:
    subprocess.run(["open", *previews])
