"""Shatal's expanding shield pulse during line 4 of 397960801."""
from io import BytesIO

import numpy as np
from PIL import Image


SHEET = "guard796.png"
FRAMES = 27
STEP = 4
SIZE = 320, 350


def pulse(index):
    """Two advancing fronts and a short burst of streaks behind the fronts."""
    w, h = SIZE
    y, x = np.mgrid[:h, :w].astype(np.float32)
    x -= 160
    y -= 216
    radius = np.hypot(x, y)
    angle = np.arctan2(y, x)
    # Break up the rings as they cross the two sides of the screen.
    glow = np.zeros_like(x)
    for delay, width in ((0, 1.2), (2, 1.0), (5, .7)):
        age = index - delay
        if 0 <= age < 12:
            front = 98 + age * 11
            dist = np.abs(radius - front)
            edge = np.clip(1.3 - dist / width, 0, 1)
            halo = np.clip(1 - dist / (5 + .7 * age), 0, 1) ** 2
            arc = np.clip(1.2 - age * .06 + .3 * np.sin(11 * angle + age * .3), 0, 1)
            glow += arc * (110 * edge + 72 * halo)
    # The outer rays brighten as the waves hit the edges, then recede outward.
    strength = min(1, (index + 1) / 7, (FRAMES - index) / 9)
    rng = np.random.default_rng(796)
    rays = rng.uniform(.15, 1, 1080).astype(np.float32)
    bins = ((angle + np.pi) * len(rays) / (2 * np.pi)).astype(int) % len(rays)
    phase = rays[(bins + 11 * (index // 2)) % len(rays)]
    inner = 138 - 47 * phase + max(0, index - 14) * 5
    fringe = np.clip((radius - inner) / 63, 0, 1)
    glow += strength * fringe * (20 + 159 * phase ** 5)
    pixels = np.empty((h, w, 4), np.uint8)
    pixels[:, :, :3] = (255, 249, 221)
    pixels[:, :, 3] = np.minimum(glow, 223).astype(np.uint8)
    return Image.fromarray(pixels)


def guard(shatal_png):
    """Keep the existing shield pose at its original cell in a scene-local atlas."""
    pose = Image.open(BytesIO(shatal_png)).convert("RGBA")
    w, h = SIZE
    if pose.width > w or pose.height > h:
        raise ValueError("Unexpected Shatal pose sheet")
    sheet = Image.new("RGBA", (6 * (w + 2), 5 * (h + 2)))
    sheet.paste(pose, (0, 0))
    actors = []
    steps = [{"wait": 60}, {"swap_pose": ("shatal", "shatal_shield")}]
    for i in range(FRAMES):
        col, row = (i + 1) % 6, (i + 1) // 6
        x, y = col * (w + 2) + 1, row * (h + 2) + 1
        sheet.paste(pulse(i), (x, y))
        name = f"wave_{i}"
        actors.append(dict(name=name, event_id=200010 + i, image_id=30002,
                           image_x=x, image_y=y, size=SIZE, scale=200, pos=(57, 178),
                           layer=3, visible=False, dir="down"))
        # Retain the existing saber sound at 120 frames from the start of the line.
        if i * STEP == 60:
            steps.extend([{"se": 101}, {"swap_pose": ("hyoh", "hyoh_ready_left")}])
        steps.append({"show": name} if i == 0 else {"swap_pose": (f"wave_{i-1}", name)})
        steps.append({"wait": STEP})
    steps.append({"hide": name})
    data = BytesIO()
    sheet.save(data, format="PNG")
    return data.getvalue(), actors, steps
