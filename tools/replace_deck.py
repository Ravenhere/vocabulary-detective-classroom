#!/usr/bin/env python3
"""Replace the built-in pictures in the standalone game."""

import argparse
import base64
import json
from pathlib import Path
import re
import tempfile


TEMPLATE = Path(__file__).resolve().parents[1] / "index.html"
DECK = re.compile(r'(<script type="application/json" id="default-deck">\s*)(.*?)(\s*</script>)', re.S)
IMAGE_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
    ".avif": "image/avif",
}


def encode_picture(path):
    media_type = IMAGE_TYPES.get(path.suffix.lower())
    if media_type is None:
        raise ValueError(f"不支持的图片格式：{path.name}")
    content = path.read_bytes()
    if not content:
        raise ValueError(f"图片文件为空：{path.name}")
    return f"data:{media_type};base64," + base64.b64encode(content).decode("ascii")


def picture_index(position, total):
    number = int(position)
    if not 1 <= number <= total:
        raise ValueError(f"图片编号须在 1 到 {total} 之间：{number}")
    return number - 1


def write_deck(args):
    html = TEMPLATE.read_text(encoding="utf-8")
    match = DECK.search(html)
    if match is None:
        raise ValueError("找不到内置题库。")

    if args.replace:
        if args.images or args.last is not None or args.before:
            raise ValueError("逐张替换时仅使用 --replace 和可选的 --output。")
        deck = json.loads(match[2])
        for position, filename in args.replace:
            index = picture_index(position, len(deck["pictures"]))
            deck["pictures"][index] = encode_picture(Path(filename))
    else:
        images = args.images
        if len(images) == 1 and images[0].is_dir():
            images = sorted(
                (path for path in images[0].iterdir()
                 if path.is_file() and path.suffix.lower() in IMAGE_TYPES and not path.name.startswith(".")),
                key=lambda path: path.name.casefold(),
            )
        if not images:
            raise ValueError("请提供至少一张图片，或一个包含图片的文件夹。")
        last = picture_index(args.last, len(images)) if args.last is not None else None
        before = [picture_index(n, len(images)) for n in args.before] if args.before else None
        if before and (before[0] == before[1] or before[0] == last):
            raise ValueError("两张有先后顺序的图片须不同，先出现的那张不能同时固定在最后。")
        deck = {"pictures": [encode_picture(path) for path in images], "last": last, "before": before}

    payload = json.dumps(deck, separators=(",", ":"))
    new_html = html[:match.start(2)] + payload + html[match.end(2):]
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.output.parent, delete=False) as file:
            temporary_path = Path(file.name)
            file.write(new_html)
        temporary_path.chmod(TEMPLATE.stat().st_mode & 0o777)
        temporary_path.replace(args.output)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    print(f"已写入 {len(deck['pictures'])} 道题：{args.output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", nargs="*", type=Path, help="图片文件，或包含图片的文件夹")
    parser.add_argument("--replace", nargs=2, action="append", metavar=("题库编号", "新图片"), help="逐张替换，可重复指定")
    parser.add_argument("--last", type=int, metavar="编号", help="每轮最后出现的图片")
    parser.add_argument("--before", nargs=2, type=int, metavar=("先", "后"), help="指定两张图片的先后顺序")
    parser.add_argument("--output", type=Path, default=TEMPLATE, help="输出 HTML，默认为仓库内的 index.html")
    arguments = parser.parse_args()
    try:
        write_deck(arguments)
    except (OSError, ValueError) as error:
        parser.error(str(error))
