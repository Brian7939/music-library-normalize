#!/usr/bin/env python3
"""专辑只读侦察：目录、标签、封面、时长一次性看清楚，不改任何文件。

用法：
    python3 probe_album.py "/path/to/album"            # 人类可读
    python3 probe_album.py "/path/to/album" --json     # 机器可读

支持 FLAC / DSF / DFF(有限) / M4A / MP3 / WAV。中文与方括号路径用 glob.escape 处理。
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys

AUDIO_EXT = (".flac", ".dsf", ".dff", ".m4a", ".mp3", ".wav", ".aiff", ".aif")
IMG_EXT = (".jpg", ".jpeg", ".png")

ALBUM_KEYS_FLAC = ("album", "albumartist", "artist", "date", "genre", "label",
                   "catalognumber", "barcode", "version", "composer", "tracktotal")
ALBUM_KEYS_DSF = ("TALB", "TPE2", "TPE1", "TDRC", "TDOR", "TCON", "TPUB",
                  "TCOM", "TXXX:CATALOGNUMBER", "TRCK")


def img_size(path):
    try:
        with open(path, "rb") as f:
            data = f.read()
    except Exception:
        return None
    i, n = 2, len(data)
    if data[:2] != b"\xff\xd8":
        if data[:8] == b"\x89PNG\r\n\x1a\n" and n >= 24:
            w, h = int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
            return w, h
        return None
    while i < n - 9:
        if data[i] != 0xFF:
            i += 1
            continue
        m = data[i + 1]
        if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            h, w = int.from_bytes(data[i + 5:i + 7], "big"), int.from_bytes(data[i + 7:i + 9], "big")
            return w, h
        if m in (0xD8, 0xD9) or 0xD0 <= m <= 0xD7:
            i += 2
            continue
        seg = int.from_bytes(data[i + 2:i + 4], "big")
        if seg <= 0:
            break
        i += 2 + seg
    return None


def as_list(v):
    """FLAC 单值字段可能返回 str，直接 list() 会拆成单字符。"""
    if v is None:
        return []
    if isinstance(v, str):
        return [v]
    try:
        return [str(x) for x in v]
    except TypeError:
        return [str(v)]


def read_file(path):
    ext = os.path.splitext(path)[1].lower()
    out = {"file": path, "ext": ext, "tags": {}, "pictures": [], "duration": None, "error": None}
    try:
        if ext == ".flac":
            from mutagen.flac import FLAC
            t = FLAC(path)
            for k in t.keys():
                out["tags"][k.lower()] = as_list(t.get(k))
            out["pictures"] = [(p.type, p.mime, len(p.data), getattr(p, "width", None),
                                getattr(p, "height", None)) for p in t.pictures]
            out["duration"] = t.info.length
        elif ext in (".dsf", ".dff"):
            from mutagen.dsf import DSF
            t = DSF(path)
            for k, v in (t.tags or {}).items():
                out["tags"][k] = as_list(v)
            if getattr(t, "tags", None):
                for k in list(t.tags.keys()):
                    if k.startswith("APIC"):
                        fr = t.tags[k]
                        out["pictures"].append((int(getattr(fr, "type", 0)), fr.mime,
                                                len(fr.data), None, None))
            out["duration"] = t.info.length
        elif ext in (".m4a", ".mp3"):
            import mutagen
            t = mutagen.File(path)
            if t is not None:
                for k, v in (t.tags or {}).items():
                    out["tags"][k.lower()] = as_list(v)
                out["duration"] = getattr(getattr(t, "info", None), "length", None)
        else:
            out["error"] = "unsupported ext"
    except Exception as e:
        out["error"] = "%s: %s" % (type(e).__name__, e)
    return out


def ffprobe_duration(path):
    if not shutil.which("ffprobe"):
        return None
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", path], capture_output=True, text=True, timeout=20)
        return float(r.stdout.strip())
    except Exception:
        return None


def first(tags, *keys):
    for k in keys:
        v = tags.get(k)
        if v:
            return v[0]
    return ""


def main(argv):
    if not argv:
        print(__doc__.strip())
        return 1
    target = argv[0]
    as_json = "--json" in argv
    if not os.path.isdir(target):
        print("not a directory:", target)
        return 2

    files = []
    for ext in AUDIO_EXT:
        files += glob.glob(os.path.join(glob.escape(target), "**", "*" + ext), recursive=True)
    files = sorted(set(files))

    tracks = []
    for f in files:
        info = read_file(f)
        if not info["duration"]:          # 部分 DSF 的 mutagen length 为 0，回落到 ffprobe
            info["duration"] = ffprobe_duration(f)
        info["rel"] = os.path.relpath(f, target)
        tracks.append(info)

    # 专辑级字段共识
    album_tags = {}
    keys = set()
    for t in tracks:
        keys.update(t["tags"].keys())
    for k in sorted(keys):
        values = {}
        for t in tracks:
            for v in t["tags"].get(k, []):
                values[v] = values.get(v, 0) + 1
        album_tags[k] = values

    images = []
    for ext in IMG_EXT:
        for p in sorted(glob.glob(os.path.join(glob.escape(target), "**", "*" + ext), recursive=True)):
            wh = img_size(p)
            images.append({"file": os.path.relpath(p, target),
                           "size": "%dx%d" % wh if wh else "?",
                           "kb": os.path.getsize(p) // 1024})

    result = {"dir": target, "count": len(tracks), "album_tags": album_tags,
              "tracks": tracks, "images": images}

    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    print("目录: %s" % target)
    print("音频文件: %d" % len(tracks))
    print()
    print("=== 专辑级字段（值 -> 出现次数）===")
    for k, vals in album_tags.items():
        shown = "; ".join("%s×%d" % (v, c) for v, c in sorted(vals.items(), key=lambda x: -x[1])[:6])
        flag = "" if len(vals) <= 1 else "   <-- 不一致"
        print("  %-16s %s%s" % (k, shown, flag))
    print()
    print("=== 逐轨 ===")
    for t in tracks:
        dur = "%6.1fs" % t["duration"] if t["duration"] else "     ?"
        disc = first(t["tags"], "discnumber", "TPOS")
        num = first(t["tags"], "tracknumber", "TRCK")
        if not num:
            m = re.match(r"^(?:(\d+)[-.](\d+)|(\d+))", os.path.basename(t["file"]))
            if m:
                if m.group(2):
                    disc = disc or m.group(1)
                    num = m.group(2)
                else:
                    num = m.group(3)
                num += " *"          # * = 来自文件名，标签里没有
        title = first(t["tags"], "title", "TIT2")
        artist = "; ".join(t["tags"].get("artist") or t["tags"].get("TPE1") or [])
        err = "  ERR %s" % t["error"] if t["error"] else ""
        print("  %-3s%-6s %s  %-40.40s | %s%s" % (disc, num, dur, title, artist, err))
    print()
    print("=== 内嵌封面 ===")
    pics = {}
    for t in tracks:
        for p in t["pictures"]:
            pics[tuple(p)] = pics.get(tuple(p), 0) + 1
    if not pics:
        print("  (无)")
    for p, c in pics.items():
        print("  type=%s %s %d KB ×%d" % (p[0], p[1], p[2] // 1024, c))
    print()
    print("=== 目录图片 ===")
    for im in images:
        print("  %-34s %-12s %d KB" % (im["file"], im["size"], im["kb"]))
    if not images:
        print("  (无)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
