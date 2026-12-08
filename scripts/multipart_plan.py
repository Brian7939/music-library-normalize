#!/usr/bin/env python3
"""古典多乐章分组（WORK / PART）规划与写回 —— 让 Roon 把散轨折叠成一个作品。

背景：Roon 的多乐章分组**只读 `WORK` + `PART`**，`grouping` 完全不读。
      同一作品在不同专辑/版本里必须共用**完全相同的 WORK 字符串**，否则 Roon 当成不同作品。

用法：
    # 1) 先看现状：抽出作品、检查分部是否齐整
    python3 multipart_plan.py "<专辑目录>" [--canon canon.json]

    # 2) 首次建立全库共用的作品名字典（人工过一遍再复用）
    python3 multipart_plan.py "<专辑目录>" --emit-canon /tmp/canon.json
    # 多张专辑一起建，字典更完整
    python3 multipart_plan.py "<目录A>" "<目录B>" --emit-canon /tmp/canon.json

    # 3) 用统一字典写回（建议两张版子一起跑，保证字符串一致）
    python3 multipart_plan.py "<目录A>" "<目录B>" --canon /tmp/canon.json \
        --apply --traces /mnt/vol5/_Inbox/_P2k_workpart_traces

    # 4) 回读校验
    python3 multipart_plan.py "<目录A>" "<目录B>" --canon /tmp/canon.json --verify

约定：
    · FLAC → Vorbis `work` / `part`（键名大小写 Roon 不敏感，小写即可）
    · DSF/DFF → `TXXX:WORK` / `TXXX:PART`
    · 原 `grouping` 与 `TIT2` 一律保留不动（PART 只是从 TIT2 抽出来，不改 TIT2）
    · 只写 work/part，不碰其它字段
"""
import glob
import json
import os
import re
import subprocess
import sys

AUDIO_EXT = (".flac", ".dsf", ".dff")

# ---------------------------------------------------------------- 取值

def as_list(v):
    if v is None:
        return []
    if isinstance(v, str):
        return [v]
    try:
        return [str(x) for x in v]
    except TypeError:
        return [str(v)]


def load(path):
    """返回 (obj, {字段: 值列表})，字段名统一成小写 work/part/title。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".flac":
        from mutagen.flac import FLAC
        a = FLAC(path)
        g = lambda k: as_list(a.get(k))
        return a, {"title": g("title"), "work": g("work"), "part": g("part"),
                   "grouping": g("grouping"), "genre": g("genre"),
                   "disc": g("discnumber"), "track": g("tracknumber")}
    from mutagen.dsf import DSF
    a = DSF(path)
    t = a.tags

    def g(frame):
        if t is None:
            return []
        fr = t.get(frame)
        return as_list(getattr(fr, "text", None)) if fr is not None else []

    return a, {"title": g("TIT2"), "work": g("TXXX:WORK"), "part": g("TXXX:PART"),
               "grouping": g("TXXX:GROUPING"), "genre": g("TCON"),
               "disc": g("TPOS"), "track": g("TRCK")}


def position(path, path_tags=None):
    """从文件名或标签猜 (disc, track)。"""
    base = os.path.basename(path)
    t = path_tags or {}
    disc = (t.get("disc") or [""])[0]
    trk = (t.get("track") or [""])[0]
    d = re.match(r"\s*(\d+)", disc)
    m = re.match(r"\s*(\d+)", trk)
    if m:
        return (int(d.group(1)) if d else 1), int(m.group(1))
    m = re.match(r"^(\d+)[-.](\d+)", base)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.match(r"^(\d+)", base)
    return 1, int(m.group(1)) if m else 0


# ---------------------------------------------------------------- 作品名清洗

PUNCT = re.compile(r"[^0-9a-z\u3400-\u9fff]+")


def loose(s):
    """折叠比较用的键：小写、去标点空格、去重音符号的近似（NFKD）。"""
    import unicodedata
    s = unicodedata.normalize("NFKD", (s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return PUNCT.sub("", s)


def tidy(s):
    """把同一作品的不同写法收敛成一种排版（只动排版，不动词）。"""
    s = re.sub(r"\s+", " ", (s or "").strip())
    s = s.replace("\u2013", "-").replace("\u2014", "-").replace("\u2015", "-")
    s = re.sub(r"[\u201c\u201d\u201e\u00ab\u00bb]", '"', s)
    s = re.sub(r"\bOp\s*\.\s*", "Op.", s)
    s = re.sub(r"\bNo\s*\.\s*", "No.", s)
    s = re.sub(r"\s*-\s*(?=[\"'])", " ", s)          # Op.13 -"Pathétique" -> Op.13 "Pathétique"
    s = re.sub(r"\s+,\s*", ", ", s)
    s = re.sub(r"(?<=[a-z])\s+(?=in\b)", " ", s)
    s = re.sub(r"\bIn\b", "in", s)
    # 调名：E Flat Major / E flat major -> E flat ; C Minor -> C minor
    s = re.sub(r"\b([A-G])\s+(Flat|Sharp)\b", lambda m: "%s %s" % (m.group(1), m.group(2).lower()), s)
    s = re.sub(r"([A-G])\s+(Major|Minor)\b", lambda m: "%s %s" % (m.group(1), m.group(2).lower()), s)
    s = re.sub(r"\b(Major|Minor)\b", lambda m: m.group(1).lower(), s)
    return s.strip(" ,;-")


def split_title(title):
    """TIT2 形如 `Piano Sonata No.1 in F minor, Op.2 No.1: 1. Allegro`
    -> (作品名, 乐章)。也吃掉 ` - `、` : ` 的变体。"""
    t = (title or "").strip()
    m = re.match(r"^(.+?)\s*[:\uff1a]\s*(.+)$", t)
    if m and len(m.group(2)) > 1:
        return tidy(m.group(1)), m.group(2).strip()
    # `Work - Movement` 只在后半段像乐章（数字/罗马数字/速度术语开头）时切
    m = re.match(r"^(.+?)\s+-\s+((?:\d+\.|[IVX]+\.|Allegro|Adagio|Andante|Largo|Presto|Scherzo|Grave|Molto|Vivace|Menuetto|Rondo|Finale|Marcia|Introduzione|Tema).*)$", t)
    if m:
        return tidy(m.group(1)), m.group(2).strip()
    return tidy(t), ""


# ---------------------------------------------------------------- 扫描

def scan(dirs):
    """-> [{"path","disc","track","title","work","part","grouping","genre"}]
    同一 dir 下按 (disc, track) 排序；dirs 顺序保留。"""
    out = []
    for d in dirs:
        files = []
        for ext in AUDIO_EXT:
            files += glob.glob(os.path.join(glob.escape(d), "**", "*" + ext), recursive=True)
        items = []
        for f in sorted(set(files)):
            a, tg = load(f)
            title = (tg["title"] or [""])[0]
            w = (tg["work"] or [""])[0].strip()
            p = (tg["part"] or [""])[0].strip()
            tw, tp = split_title(title)
            items.append({"path": f, "title": title,
                          "work": w or tw, "part": p or tp,
                          "work_auto": not w,
                          "grouping": (tg["grouping"] or [""])[0],
                          "genre": (tg["genre"] or [""])[0],
                          "_pos": {"disc": tg["disc"], "track": tg["track"]}})
        # 位置：优先标签，其次文件名
        for it in items:
            it["disc"], it["track"] = position(it["path"], it["_pos"])
            del it["_pos"]
        items.sort(key=lambda x: (x["disc"], x["track"]))
        out += items
    return out


def build_canon(items):
    """按 loose 键分组，取出现最多的写法（平票取 tidy 后更长/更规整的）。"""
    bag = {}
    for it in items:
        k = loose(it["work"])
        if not k:
            continue
        bag.setdefault(k, {})
        disp = tidy(it["work"])
        bag[k][disp] = bag[k].get(disp, 0) + 1
    canon = {}
    for k, cnt in bag.items():
        canon[k] = sorted(cnt.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))[0][0]
    return canon


def resolve(it, canon, retidy=False):
    """决定这轨该写什么作品名。

    优先级：canon 命中 > 文件里已有的原值 > 从 TITLE 抽出后 tidy。
    **默认不改写已有值**——统一排版是拆库的高危动作，必须由 canon 显式指定，
    否则「只处理了一张专辑」就会让同一作品在两个版本间字符串不一致，Roon 直接拆成两个作品。
    """
    k = loose(it["work"])
    if k and k in canon:
        return canon[k]
    raw = (it["work"] or "").strip()
    if raw and not retidy:
        return raw
    return tidy(it["work"])


# ---------------------------------------------------------------- 报告

def report(items, canon, retidy=False, show_tracks=True):
    works = {}
    for it in items:
        works.setdefault(resolve(it, canon, retidy), []).append(it)
    print("共 %d 档 / %d 个作品\n" % (len(items), len(works)))

    if show_tracks:
        print("%-4s %-4s %s" % ("碟", "轨", "PART"))
        for it in items:
            print("%-4d %-4d %s" % (it["disc"], it["track"], it["part"] or "(空)"))
        print()

    print("作品清单（按出现顺序）：")
    for w, its in works.items():
        parts = [i["part"] for i in its]
        flag = "" if all(parts) else "   <-- 有轨缺 PART"
        discs = sorted({i["disc"] for i in its})
        print("  %2d 轨  碟%-10s %s%s"
              % (len(its), ",".join(map(str, discs)) + " " * (8 - len(",".join(map(str, discs)))),
                 w, flag))

    # 现在的值 vs 将要写的值
    diff = {}
    for it in items:
        cur = (it["work"] or "").strip()
        new = resolve(it, canon, retidy)
        if cur != new:
            diff.setdefault((cur, new), []).append(it)
    if diff:
        print("\n会改 WORK：%d 档 / %d 种写法" % (sum(len(v) for v in diff.values()), len(diff)))
        for (cur, new), its in diff.items():
            print("  %3d 档  %r\n         -> %r" % (len(its), cur or "(空)", new))
    else:
        print("\nWORK 无需改动")

    miss = [i for i in items if not i["part"]]
    nog = [i for i in items if not resolve(i, canon, retidy)]
    if miss:
        print("\n!! %d 轨抽不出 PART（TITLE 无冒号分隔），需人工补" % len(miss))
        for i in miss[:10]:
            print("   ", i["path"])
    if nog:
        print("\n!! %d 轨作品名为空" % len(nog))
    genre = {i["genre"] for i in items if i["genre"]}
    if genre and not any("classical" in g.lower() for g in genre):
        print("\n!! genre = %s，不是 Classical —— Roon 不会启用多乐章分组" % (genre,))
    return works


def plan_of(items, canon, retidy=False):
    return [{"path": i["path"], "work": resolve(i, canon, retidy), "part": i["part"]}
            for i in items]


# ---------------------------------------------------------------- 写回

def write_one(path, work, part):
    if path.lower().endswith(".flac"):
        from mutagen.flac import FLAC
        a = FLAC(path)
        a["work"] = [work]
        a["part"] = [part]
        a.save()
        return
    from mutagen.id3 import TXXX
    from mutagen.dsf import DSF
    a = DSF(path)
    if a.tags is None:
        a.add_tags()
    a.tags.add(TXXX(encoding=3, desc="WORK", text=[work]))
    a.tags.add(TXXX(encoding=3, desc="PART", text=[part]))
    a.save()


def current_of(path):
    _, tg = load(path)
    return ((tg["work"] or [""])[0].strip(), (tg["part"] or [""])[0].strip())


def do_apply(plan, trace_dir):
    os.makedirs(trace_dir, exist_ok=True)
    traces, manifest, fails = [], [], []
    for e in plan:
        if not e["work"] or not e["part"]:
            continue
        try:
            cur_w, cur_p = current_of(e["path"])
            if cur_w == e["work"] and cur_p == e["part"]:
                continue
            write_one(e["path"], e["work"], e["part"])
            traces.append({"path": e["path"],
                           "changes": [{"field": "work", "old": [cur_w], "new": [e["work"]]},
                                       {"field": "part", "old": [cur_p], "new": [e["part"]]}]})
            manifest.append("%s\n    work: %r -> %r\n    part: %r -> %r"
                            % (e["path"], cur_w, e["work"], cur_p, e["part"]))
        except Exception as ex:
            fails.append({"path": e["path"], "err": "%s: %s" % (type(ex).__name__, ex)})

    json.dump({"batch": os.path.basename(trace_dir.rstrip("/")), "changes": traces,
               "fails": fails},
              open(os.path.join(trace_dir, "_traces.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    open(os.path.join(trace_dir, "_manifest.txt"), "w", encoding="utf-8").write(
        "\n\n".join(manifest) + "\n")
    json.dump({"written": len(traces), "fails": len(fails)},
              open(os.path.join(trace_dir, "_result.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("written %d  fails %d  -> %s" % (len(traces), len(fails), trace_dir))
    for f in fails[:5]:
        print("   !! %s  %s" % (f["path"], f["err"]))
    if fails:
        print("\n提示：他人属主文件需 sudo 补写，且 root 下可能缺 opencc：\n"
              "  sudo PYTHONPATH=$HOME/.local/lib/python3.12/site-packages python3 本脚本 ... --apply")
    return fails


def do_verify(plan):
    bad = 0
    for e in plan:
        cur_w, cur_p = current_of(e["path"])
        if cur_w != e["work"] or cur_p != e["part"]:
            bad += 1
            print("!! %s\n    期望 %r / %r\n    实际 %r / %r"
                  % (os.path.basename(e["path"])[:44], e["work"], e["part"], cur_w, cur_p))
    print("verify：不符 %d" % bad)
    return bad


# ---------------------------------------------------------------- main

def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 1
    dirs, opt = [], {}
    i = 0
    while i < len(argv):
        a = argv[i]
        if not a.startswith("--"):
            dirs.append(a)
            i += 1
            continue
        k = a[2:]
        if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
            opt[k] = argv[i + 1]
            i += 2
        else:
            opt[k] = True
            i += 1

    canon = {}
    if isinstance(opt.get("canon"), str) and os.path.isfile(opt["canon"]):
        canon = json.load(open(opt["canon"], encoding="utf-8"))
        print("载入 canon：%d 个作品名\n" % len(canon))

    items = scan(dirs)
    if not items:
        print("没有音频文件：", dirs)
        return 2

    if "emit-canon" in opt:
        c = build_canon(items)
        old = {}
        if os.path.isfile(opt["emit-canon"]):
            old = json.load(open(opt["emit-canon"], encoding="utf-8"))
        added = len([k for k in c if k not in old])
        old.update(c)
        json.dump(dict(sorted(old.items())), open(opt["emit-canon"], "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print("canon -> %s   共 %d 条（新增 %d，本条目录贡献 %d）"
              % (opt["emit-canon"], len(old), added, len(c)))
        for v in list(c.values())[:10]:
            print("   ", v)
        if len(c) > 10:
            print("    ...")
        print("\n请人工过一遍这个字典：同一作品的跨专辑写法必须收敛成同一行，改完再用 --canon 复用。")
        return 0

    if not canon:
        canon = build_canon(items)

    retidy = "tidy" in opt
    plan = None
    if isinstance(opt.get("plan"), str):
        plan = json.load(open(opt["plan"], encoding="utf-8"))["plan"]
        print("载入 plan：%d 档\n" % len(plan))

    if "verify" in opt:
        if plan is None:
            if not canon:
                print("--verify 需要 --plan 或 --canon（否则无从比对）")
                return 2
            plan = plan_of(items, canon, retidy)
        return 0 if do_verify(plan) == 0 else 4

    if "apply" in opt:
        trace = opt.get("traces")
        if not trace:
            print("--apply 必须给 --traces 目录")
            return 2
        if plan is None:
            plan = plan_of(items, canon, retidy)
        fails = do_apply(plan, trace)
        if fails:
            return 3
        return 0 if do_verify(plan) == 0 else 4

    report(items, canon, retidy, show_tracks="quiet" not in opt)
    if isinstance(opt.get("out"), str):
        json.dump({"canon": canon, "plan": plan_of(items, canon, retidy)},
                  open(opt["out"], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("\nplan -> %s" % opt["out"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
