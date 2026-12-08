#!/usr/bin/env python3
"""专辑规范化四命令骨架 —— 每批专辑复制一份，只改 CONFIG 与 TRACKS。

用法：
    python3 <本脚本副本>.py dryrun     # 只打印「当前 -> 建议」，不动文件
    python3 <本脚本副本>.py apply      # 记痕迹 -> 写标签 -> 嵌封面 -> 重命名
    python3 <本脚本副本>.py verify     # 逐文件比对期望值
    python3 <本脚本副本>.py restore    # 按 _traces.json 反向写回标签并改回文件名

约定：
    · FLAC 用 Vorbis comment 小写键；DSF 用 ID3 帧名。
    · 多艺人写成多值数组，不要拼成字符串。
    · 年份只写 YYYY。
    · **不复制音频做备份**：apply 只在 `traces` 目录写 `_traces.json` / `_manifest.txt`，
      restore 靠这份痕迹反向写回。整目录复制 GB 级音频的旧做法已废弃。
    · 通用逻辑不要改，只改下面两块配置。
"""
import glob
import json
import os
import re
import sys

# ============================ 配置区（每批改这里） ============================

CONFIG = {
    "dir": "/path/to/album",
    "album": "",
    "albumartist": [],            # ["齊豫"] / ["香港群星"]
    "artist_default": [],         # 未在 TRACKS 指定 artist 时用
    "year": "",                   # "1987"，只写年份
    "genre": "",
    "label": "",
    "catalognumber": "",
    "barcode": None,
    "version": None,
    "composer": None,
    "cover": None,                # "/tmp/cover.jpg"；None = 不动封面
    "traces": "",                 # 空 = 专辑同级 _traces/；只记字段级痕迹，不复制音频
    "rename": True,               # 是否按 "NN - 曲名.ext" 重命名
    "drop_keys": [],              # 要删除的键，如 ["date"] 单独清理
}

# 单碟：{1: {"title": "...", "artist": ["..."]}, ...}
# 多碟：{"1-01": {...}, "2-01": {...}}
TRACKS = {
    1: {"title": "示例曲名"},
}

# 可选：用 --config batch.json 覆盖上面两块（不必改脚本本体）
#   {"dir": "...", "album": "...", "tracks": {"1": {"title": "..."}, ...}, ...}
_cfg_path = None
if "--config" in sys.argv:
    _i = sys.argv.index("--config")
    _cfg_path = sys.argv[_i + 1]
    del sys.argv[_i:_i + 2]
if _cfg_path:
    _j = json.load(open(_cfg_path, encoding="utf-8"))
    _t = _j.pop("tracks", {})
    TRACKS = {(int(k) if str(k).isdigit() else k): v for k, v in _t.items()}
    CONFIG.update(_j)

# ============================== 以下为通用逻辑 ==============================

AUDIO_EXT = (".flac", ".dsf", ".dff")
BAD_CHARS = {":": "：", "/": "／", "\\": "＼", '"': "＂", "*": "＊",
             "?": "？", "<": "＜", ">": "＞", "|": "｜"}
FIELDS = ("album", "albumartist", "artist", "title", "tracknumber", "tracktotal",
          "discnumber", "date", "genre", "label", "catalognumber", "barcode",
          "version", "composer")

FLAC_KEYS = {"album": "album", "albumartist": "albumartist", "artist": "artist",
             "title": "title", "tracknumber": "tracknumber", "tracktotal": "tracktotal",
             "discnumber": "discnumber", "date": "date", "genre": "genre",
             "label": "label", "catalognumber": "catalognumber", "barcode": "barcode",
             "version": "version", "composer": "composer"}

# ID3 帧名 -> 统一字段名（读 DSF 时归一，便于与 FLAC 用同一套比较逻辑）
ID3_TO_FIELD = {"TALB": "album", "TPE2": "albumartist", "TPE1": "artist",
                "TIT2": "title", "TRCK": "tracknumber", "TPOS": "discnumber",
                "TDRC": "date", "TCON": "genre", "TPUB": "label", "TCOM": "composer",
                "TXXX:CATALOGNUMBER": "catalognumber", "TXXX:BARCODE": "barcode",
                "TXXX:VERSION": "version"}


def safe_name(s):
    s = s.strip()
    for k, v in BAD_CHARS.items():
        s = s.replace(k, v)
    return re.sub(r"\s+", " ", s)


def as_list(v):
    if v is None:
        return []
    if isinstance(v, str):
        return [v]
    try:
        return [str(x) for x in v]
    except TypeError:
        return [str(v)]


def files_of(d):
    out = []
    for ext in AUDIO_EXT:
        out += glob.glob(os.path.join(glob.escape(d), "**", "*" + ext), recursive=True)
    return sorted(set(out))


def guess_position(path, tags):
    """返回 (disc, track)：优先标签，其次文件名。"""
    disc = as_list(tags.get("discnumber") or tags.get("TPOS"))
    num = as_list(tags.get("tracknumber") or tags.get("TRCK"))
    d = re.sub(r"\D.*$", "", disc[0]) if disc else ""
    m = re.match(r"\s*(\d+)", num[0]) if num else None
    if not m:
        base = os.path.basename(path)
        m2 = re.match(r"^(\d+)[-.](\d+)", base) or re.match(r"^(\d+)", base)
        if m2:
            groups = m2.groups()
            if len(groups) == 2:
                return groups[0].lstrip("0") or "1", groups[1].lstrip("0")
            return d or "1", groups[0].lstrip("0")
        return d or "1", ""
    return d or "1", m.group(1)


def key_for(disc, track, multi):
    if multi:
        return "%s-%s" % (disc, track.zfill(2))
    return str(int(track)) if track.isdigit() else track


def load(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".flac":
        from mutagen.flac import FLAC
        t = FLAC(path)
        tags = {k.lower(): as_list(t.get(k)) for k in t.keys()}
        return t, tags
    from mutagen.dsf import DSF
    t = DSF(path)
    tags = {}
    if t.tags:
        for k in t.tags.keys():
            if k.startswith("APIC"):
                continue
            field = ID3_TO_FIELD.get(k)
            if field:
                tags[field] = as_list(t.tags[k])
    return t, tags


def desired_for(entry, multi, total):
    a = CONFIG
    artist = entry.get("artist") or a["artist_default"] or a["albumartist"]
    d = {
        "album": a["album"],
        "albumartist": a["albumartist"],
        "artist": artist,
        "title": entry["title"],
        "date": a["year"],
        "genre": a["genre"],
        "label": a["label"],
        "catalognumber": a["catalognumber"],
        "barcode": a["barcode"],
        "version": a["version"],
        "composer": a["composer"],
        "tracktotal": str(total),
    }
    return {k: v for k, v in d.items() if v not in (None, "", [])}


def write_tags(path, t, tags, want, pos):
    ext = os.path.splitext(path)[1].lower()
    disc, track = pos
    if ext == ".flac":
        for field, val in want.items():
            key = FLAC_KEYS.get(field)
            if not key:
                continue
            if val is None:                       # 原本没有这个键：删掉，不要写成 "None"
                if key in t:
                    del t[key]
                continue
            t[key] = val if isinstance(val, list) else [str(val)]
        t["tracknumber"] = str(int(track)) if track.isdigit() else track
        if CONFIG["rename"] or len(CONFIG.get("_discs") or []) > 1:
            t["discnumber"] = str(int(disc))
        for k in CONFIG["drop_keys"]:
            if k in t:
                del t[k]
        t.save()
        return
    from mutagen.id3 import (TALB, TPE1, TPE2, TIT2, TRCK, TPOS, TDRC, TDOR, TCON,
                             TPUB, TCOM, TXXX)
    if t.tags is None:
        t.add_tags()
    id3 = t.tags
    for frame in ("TALB", "TPE1", "TPE2", "TIT2", "TRCK", "TPOS", "TDRC", "TDOR",
                  "TCON", "TPUB", "TCOM"):
        id3.delall(frame)
    if want.get("album"):
        id3.add(TALB(encoding=3, text=[want["album"]]))
    if want.get("albumartist"):
        id3.add(TPE2(encoding=3, text=want["albumartist"]))
    if want.get("artist"):
        id3.add(TPE1(encoding=3, text=want["artist"]))
    id3.add(TIT2(encoding=3, text=[want["title"]]))
    id3.add(TRCK(encoding=3, text=["%s/%s" % (int(track), want.get("tracktotal") or total_hint())]))
    id3.add(TPOS(encoding=3, text=[str(int(disc))]))
    if want.get("date"):
        id3.add(TDRC(encoding=3, text=[want["date"]]))
        id3.add(TDOR(encoding=3, text=[want["date"]]))
    if want.get("genre"):
        id3.add(TCON(encoding=3, text=[want["genre"]]))
    if want.get("label"):
        id3.add(TPUB(encoding=3, text=[want["label"]]))
    if want.get("composer"):
        id3.add(TCOM(encoding=3, text=want["composer"]))
    if want.get("catalognumber"):
        id3.add(TXXX(encoding=3, desc="CATALOGNUMBER", text=[want["catalognumber"]]))
    for k in CONFIG["drop_keys"]:
        id3.delall(k.upper())
    t.save()


def total_hint():
    return str(len(TRACKS))


def embed_cover(path, t):
    data = open(CONFIG["cover"], "rb").read()
    ext = os.path.splitext(path)[1].lower()
    if ext == ".flac":
        from mutagen.flac import Picture
        pic = Picture()
        pic.data = data
        pic.type = 3
        pic.mime = "image/jpeg"
        pic.desc = "Cover"
        t.clear_pictures()
        t.add_picture(pic)
        t.save()
    else:
        from mutagen.id3 import APIC
        t.tags.delall("APIC")
        t.tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=data))
        t.save()


def target_name(disc, track, title, ext, multi):
    nn = "%02d" % int(track) if track.isdigit() else track
    name = "%s - %s%s" % (nn, safe_name(title), ext)
    return os.path.join("CD%s" % int(disc), name) if multi else name


def plan():
    d = CONFIG["dir"]
    files = files_of(d)
    items = []
    for f in files:
        t, tags = load(f)
        disc, track = guess_position(f, tags)
        items.append({"path": f, "disc": disc, "track": track, "tags": tags})
    multi = len({i["disc"] for i in items}) > 1
    for i in items:
        k = key_for(i["disc"], i["track"], multi)
        entry = TRACKS.get(k)
        if entry is None and str(i["track"]).isdigit():
            entry = TRACKS.get(int(i["track"]))
        i["entry"] = entry
        i["key"] = k
    CONFIG["_discs"] = [i["disc"] for i in items]
    return items, multi


def do_dryrun(items, multi):
    changes = 0
    for i in items:
        if not i["entry"]:
            print("!! 未在 TRACKS 中找到 %s（文件 %s）" % (i["key"], os.path.basename(i["path"])))
            continue
        want = desired_for(i["entry"], multi, len(items))
        print("---- %s  [%s]" % (os.path.basename(i["path"]), i["key"]))
        for field, val in want.items():
            cur = "/".join(current_of(i["tags"], field))
            new = "/".join(val if isinstance(val, list) else [str(val)])
            if cur != new:
                changes += 1
                print("   %-14s %-34s -> %s" % (field, cur[:34] or "(空)", new))
        if CONFIG["rename"]:
            newname = target_name(i["disc"], i["track"], i["entry"]["title"],
                                  os.path.splitext(i["path"])[1], multi)
            cur = os.path.relpath(i["path"], CONFIG["dir"])
            if cur != newname:
                changes += 1
                print("   %-14s %-34s -> %s" % ("文件名", cur[-34:], newname))
    print("\n共 %d 处改动（dry-run，未写入）" % changes)
    return changes


def do_apply(items, multi):
    d = CONFIG["dir"]
    trace_dir = CONFIG["traces"] or os.path.join(os.path.dirname(d), "_traces")
    os.makedirs(trace_dir, exist_ok=True)

    traces, manifest, fails = [], [], []
    for i in items:
        if not i["entry"]:
            print("!! 跳过（TRACKS 缺条目）：%s" % os.path.basename(i["path"]))
            fails.append({"path": i["path"], "err": "TRACKS 缺条目"})
            continue
        old_rel = os.path.relpath(i["path"], d)
        want = desired_for(i["entry"], multi, len(items))
        new_rel = (target_name(i["disc"], i["track"], i["entry"]["title"],
                               os.path.splitext(i["path"])[1], multi)
                   if CONFIG["rename"] else old_rel)
        changes = []
        for field, val in want.items():
            cur = current_of(i["tags"], field)
            new = val if isinstance(val, list) else [str(val)]
            if cur != new:
                changes.append({"field": field, "old": cur, "new": new})
        try:
            t, _ = load(i["path"])
            write_tags(i["path"], t, i["tags"], want, (i["disc"], i["track"]))
            if CONFIG["cover"]:
                t, _ = load(i["path"])
                embed_cover(i["path"], t)
            traces.append({"path": i["path"], "old_rel": old_rel, "new_rel": new_rel,
                           "pos": [i["disc"], i["track"]], "changes": changes})
            manifest.append("%s\n%s" % (old_rel, "\n".join(
                "    %-14s %r -> %r" % (c["field"], c["old"], c["new"]) for c in changes) or "    (无字段变化)"))
        except Exception as e:
            fails.append({"path": i["path"], "err": "%s: %s" % (type(e).__name__, e)})
            print("!! 写失败 %s: %s: %s" % (os.path.basename(i["path"]), type(e).__name__, e))
            break

    json.dump({"dir": d, "changes": traces, "fails": fails},
              open(os.path.join(trace_dir, "_traces.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    open(os.path.join(trace_dir, "_manifest.txt"), "w", encoding="utf-8").write(
        "\n\n".join(manifest) + "\n")
    print("写标签：成功 %d / 失败 %d   痕迹 -> %s" % (len(traces), len(fails), trace_dir))

    if CONFIG["rename"] and not fails:
        for i in items:
            if not i["entry"]:
                continue
            newrel = target_name(i["disc"], i["track"], i["entry"]["title"],
                                 os.path.splitext(i["path"])[1], multi)
            newpath = os.path.join(d, newrel)
            if os.path.abspath(newpath) != os.path.abspath(i["path"]):
                os.makedirs(os.path.dirname(newpath), exist_ok=True)
                os.replace(i["path"], newpath)
                print("   改名 -> %s" % newrel)
    return len(fails)


def current_of(tags, field):
    """取当前字段值；DSF 的曲目总数藏在 TRCK 的 n/total 里。"""
    cur = as_list(tags.get(field) or tags.get(field.upper()))
    if field == "tracktotal" and not cur:
        tr = (tags.get("tracknumber") or [""])[0]
        if "/" in tr:
            cur = [tr.split("/", 1)[1]]
    return cur


def do_verify(items, multi):
    bad = 0
    for i in items:
        if not i["entry"]:
            continue
        ext = os.path.splitext(i["path"])[1]
        p = os.path.join(CONFIG["dir"], target_name(i["disc"], i["track"], i["entry"]["title"], ext, multi))
        if not os.path.isfile(p):
            p = i["path"]
        t, tags = load(p)
        want = desired_for(i["entry"], multi, len(items))
        for field, val in want.items():
            cur = current_of(tags, field)
            new = val if isinstance(val, list) else [str(val)]
            if cur != new:
                bad += 1
                print("!! %-30s %-14s 期望 %s 实际 %s" % (os.path.basename(p)[:30], field, new, cur))
        if CONFIG["cover"]:
            if os.path.splitext(p)[1].lower() == ".flac":
                if not t.pictures:
                    bad += 1
                    print("!! %-30s 缺封面" % os.path.basename(p)[:30])
            elif not (t.tags and any(k.startswith("APIC") for k in t.tags.keys())):
                bad += 1
                print("!! %-30s 缺封面" % os.path.basename(p)[:30])
    print("verify：异常 %d" % bad)
    return bad


def do_restore():
    """按 `_traces.json` 反向写回旧值 + 把文件名改回去。"""
    d = CONFIG["dir"]
    trace_dir = CONFIG["traces"] or os.path.join(os.path.dirname(d), "_traces")
    tf = os.path.join(trace_dir, "_traces.json")
    if not os.path.isfile(tf):
        print("找不到痕迹:", tf)
        return 1
    tr = json.load(open(tf, encoding="utf-8"))
    n = back = 0
    for rec in tr["changes"]:
        base = tr.get("dir") or d
        cur = os.path.join(base, rec["new_rel"])
        dst = os.path.join(base, rec["old_rel"])
        if not os.path.isfile(cur):
            cur = dst                      # 已经回滚过
        if not os.path.isfile(cur):
            print("!! 文件不存在：%s" % rec["new_rel"])
            continue
        want = {c["field"]: (c["old"] if c["old"] else None) for c in rec["changes"]}
        t, tags = load(cur)
        if not want.get("title"):
            want["title"] = current_of(tags, "title")[0]
        write_tags(cur, t, tags, want, tuple(rec["pos"]))
        if os.path.abspath(cur) != os.path.abspath(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            os.replace(cur, dst)
            back += 1
        n += 1
    print("已回滚 %d 个文件的标签，改名还原 %d 个" % (n, back))
    return 0


def main(cmd):
    if cmd not in ("dryrun", "apply", "verify", "restore"):
        print(__doc__.strip())
        return 1
    if cmd == "restore":
        return do_restore()
    items, multi = plan()
    if not items:
        print("目录内没有音频文件:", CONFIG["dir"])
        return 2
    print("目录: %s   文件: %d   多碟: %s\n" % (CONFIG["dir"], len(items), multi))
    if cmd == "dryrun":
        do_dryrun(items, multi)
        return 0
    if cmd == "apply":
        fail = do_apply(items, multi)
        if fail:
            return 3
        items, multi = plan()
        return 0 if do_verify(items, multi) == 0 else 4
    return 0 if do_verify(items, multi) == 0 else 4


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else ""))
