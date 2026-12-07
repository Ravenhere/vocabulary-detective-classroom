#!/usr/bin/env python3
"""Replace the website's example pictures or export a standalone game."""

import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import re
import tempfile


TEMPLATE = Path(__file__).resolve().parents[1] / "index.html"
OFFLINE = TEMPLATE.with_name("offline.html")
ASSETS = TEMPLATE.parent / "assets" / "deck"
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


def website_picture(picture):
    if not picture.startswith("data:"):
        return picture
    header, encoded = picture.split(",", 1)
    media_type = header.split(";", 1)[0][5:]
    suffix = next(ext for ext, kind in IMAGE_TYPES.items() if kind == media_type)
    content = base64.b64decode(encoded)
    asset = ASSETS / (sha256(content).hexdigest()[:16] + suffix)
    if not asset.exists():
        ASSETS.mkdir(parents=True, exist_ok=True)
        asset.write_bytes(content)
    return asset.relative_to(TEMPLATE.parent).as_posix()


def write_html(html, match, deck, output):
    payload = json.dumps(deck, separators=(",", ":"))
    new_html = html[:match.start(2)] + payload + html[match.end(2):]
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False) as file:
            temporary_path = Path(file.name)
            file.write(new_html)
        temporary_path.chmod(TEMPLATE.stat().st_mode & 0o777)
        temporary_path.replace(output)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def write_deck(args):
    html = TEMPLATE.read_text(encoding="utf-8")
    match = DECK.search(html)
    if match is None:
        raise ValueError("找不到内置题库。")

    if args.export_offline:
        if args.images or args.replace or args.last is not None or args.before:
            raise ValueError("导出当前题库时仅使用 --export-offline 和可选的 --output。")
        deck = json.loads(match[2])
    elif args.replace:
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

    embedded = [
        picture if picture.startswith("data:") else encode_picture(TEMPLATE.parent / picture)
        for picture in deck["pictures"]
    ]
    if not args.export_offline and args.output is None:
        deck["pictures"] = [website_picture(picture) for picture in deck["pictures"]]
        write_html(html, match, deck, TEMPLATE)
        print(f"已更新网页及题库图片：{TEMPLATE}")
    output = args.output or OFFLINE
    if output.resolve() == TEMPLATE:
        raise ValueError("请为离线版指定不同于 index.html 的输出路径。")
    deck["pictures"] = embedded
    write_html(html, match, deck, output)
    print(f"已写入 {len(embedded)} 道题的离线版：{output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", nargs="*", type=Path, help="图片文件，或包含图片的文件夹")
    parser.add_argument("--replace", nargs=2, action="append", metavar=("题库编号", "新图片"), help="逐张替换，可重复指定")
    parser.add_argument("--last", type=int, metavar="编号", help="每轮最后出现的图片")
    parser.add_argument("--before", nargs=2, type=int, metavar=("先", "后"), help="指定两张图片的先后顺序")
    parser.add_argument("--export-offline", action="store_true", help="将现有题库导出为离线版")
    parser.add_argument("--output", type=Path, help="只另存离线 HTML，不更新网站")
    arguments = parser.parse_args()
    try:
        write_deck(arguments)
    except (OSError, ValueError) as error:
        parser.error(str(error))
