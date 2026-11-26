from functools import lru_cache

import cairosvg
from PIL import Image, ImageDraw

from .core import atomic

INK = "#192935"
EXPRESSIONS = {
    "neutral": ("M110 99q10 5 20 0", 0),
    "happy": ("M106 97q14 22 28 0z", 0),
    "shocked": ("M111 99a9 11 0 1 0 18 0a9 11 0 1 0 -18 0", -6),
    "angry": ("M109 103q11-10 22 0", 7),
    "confused": ("M108 101q10-6 23 2", -3),
    "afraid": ("M108 105q13-22 26 0z", -4),
    "sad": ("M108 107q12-13 25 0", 3),
    "suspicious": ("M110 103l20-4", 3),
}
ARMS = {
    "pointing": "M89 145l-22 32m84-35l35-12 21-18",
    "standing": "M89 145l-21 37m83-37l24 38",
    "falling": "M89 145l-28-28m90 28l29-33",
    "walking": "M89 145l-25 24m87-24l25 31",
    "running": "M89 145l-31 9 8 20m85-29l26 17 8-15",
    "sitting": "M89 145l-15 34m77-34l17 32",
    "carrying": "M89 145l-13 29 24 0m51-29l10 29-25 0",
}
LEGS = {
    "standing": "M103 185l-9 47-23 3m62-50l9 47 23 3",
    "running": "M103 185l-19 18-32-6m81-12l19 25 24 3",
    "walking": "M103 185l-22 44-23 3m75-47l22 43 23 3",
    "falling": "M103 185l-15 30-24 11m69-41l21 26 21-8",
    "sitting": "M103 185l-21 22-5 23m56-45l26 19 4 26",
}


@lru_cache(maxsize=128)
def svg(expression="neutral", pose="standing", mouth=False, blink=False, costume="workshop"):
    smile, brow = EXPRESSIONS[expression]
    eyes = ('<path d="M94 79h10m32 0h10" stroke-width="4"/>' if blink else
            f'<g fill="{INK}" stroke="none"><ellipse cx="99" cy="77" rx="4" ry="7"/>'
            '<ellipse cx="141" cy="77" rx="4" ry="7"/></g>')
    mouth_shape = EXPRESSIONS["shocked"][0] if mouth else smile
    legs = LEGS.get(pose, LEGS["standing"])
    prop = '<rect x="98" y="158" width="38" height="32" rx="5" fill="#ffcb69"/>' if pose == "carrying" else ""
    workshop_hat = '<path d="M60 65q-3-37 55-43 46-5 62 35l-40-8-17 12-17-10-24 13z" fill="#55b9a8"/>'
    roman_hair = '<path d="M62 66q-5-38 49-44 50 0 65 34l-19 7-19-14-13 13-14-12-15 19-12-7-12 6z" fill="#704737"/>'
    workshop_panel = '<path d="M95 155q25 14 49 0v20q-24 16-49 0z" fill="#ffcb69" stroke-width="4"/>'
    roman_belt = '<path d="M91 157q30 15 58 0l3 10q-32 16-64 0z" fill="#8e4529" stroke-width="4"/>'
    body = "#e0b56a" if costume == "roman" else "#ee754a"
    headwear = roman_hair if costume == "roman" else workshop_hat
    clothing_detail = roman_belt if costume == "roman" else workshop_panel
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="240" height="256" viewBox="0 0 240 256">
    <g stroke="{INK}" stroke-linecap="round" stroke-linejoin="round" stroke-width="7">
      <path d="{legs}" fill="none" stroke-width="12"/>
      <path d="{ARMS[pose]}" fill="none" stroke-width="11"/>
      <path d="M94 126q26-15 52 0l13 62q-39 23-78 0z" fill="{body}"/>
      {clothing_detail}
      <path d="M63 74q-2-43 47-49 56-8 66 44 6 51-36 58-75 10-77-53z" fill="#fff6e7"/>
      {headwear}
      <path d="M89 63l18 {brow}m27 {-brow}l18 {brow}" fill="none" stroke-width="3.5"/>
      {eyes}
      <path d="{mouth_shape}" fill="none" stroke-width="4"/>
      {prop}
    </g></svg>"""


def character_assets(directory, scenes):
    costume = "roman" if any(scene["environment"].startswith("roman-") for scene in scenes) else "workshop"
    directory.mkdir(parents=True, exist_ok=True)
    combos = {(scene["expression"], scene.get("pose", "standing")) for scene in scenes}
    for expression, pose in sorted(combos):
        for state in ("rest", "talk", "blink"):
            name = f"milo-{expression}-{pose}-{state}"
            data = svg(expression, pose, state == "talk", state == "blink", costume).encode()
            atomic(directory / (name + ".svg"), data)
            atomic(directory / (name + ".png"), cairosvg.svg2png(bytestring=data))
    sheet = Image.new("RGB", (800, 470), "#f8efe0")
    draw = ImageDraw.Draw(sheet)
    for index, expression in enumerate(EXPRESSIONS):
        from io import BytesIO
        avatar = Image.open(BytesIO(cairosvg.svg2png(bytestring=svg(expression, costume=costume).encode()))).convert("RGBA")
        avatar.thumbnail((166, 185))
        x, y = (index % 4) * 200, (index // 4) * 235
        sheet.paste(avatar, (x + 17, y + 14), avatar)
        draw.text((x + 20, y + 211), f"MILO / {expression.upper()}", fill=INK)
    sheet.save(directory / "milo-design-sheet.png")
