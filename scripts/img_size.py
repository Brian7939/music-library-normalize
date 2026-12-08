#!/usr/bin/env python3
"""无 Pillow 环境下的图片尺寸探测（JPEG / PNG）。

用法：
    python3 img_size.py a.jpg b.png ...
输出：
    a.jpg  1800x1800  387 KB
"""
import os
import struct
import sys


def jpeg_size(data):
    i = 2
    n = len(data)
    while i < n - 9:
        if data[i] != 0xFF:
            i += 1
            continue
        m = data[i + 1]
        if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return w, h
        if m in (0xD8, 0xD9) or 0xD0 <= m <= 0xD7:
            i += 2
            continue
        seg = struct.unpack(">H", data[i + 2:i + 4])[0]
        if seg <= 0:
            break
        i += 2 + seg
    return None


def png_size(data):
    if len(data) < 24:
        return None
    w, h = struct.unpack(">II", data[16:24])
    return w, h


def size_of(path):
    with open(path, "rb") as f:
        head = f.read(32)
        data = head
        if head[:2] == b"\xff\xd8":
            f.seek(0)
            data = f.read()
            return jpeg_size(data)
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            return png_size(data)
    return None


def main(args):
    if not args:
        print(__doc__.strip())
        return 1
    for p in args:
        if not os.path.isfile(p):
            print("%-46s (not a file)" % p)
            continue
        try:
            wh = size_of(p)
        except Exception as e:
            print("%-46s ERR %s" % (os.path.basename(p), e))
            continue
        dim = "%dx%d" % wh if wh else "unknown"
        print("%-46s %-10s %d KB" % (os.path.basename(p), dim, os.path.getsize(p) // 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
