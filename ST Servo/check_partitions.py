#!/usr/bin/env python3
"""比较板上分区表和新编译的分区表，判断刷写时要不要一起写 0x8000。

用法：check_partitions.py <板上分区表.bin> <新分区表.bin>
输出两行，退出码 0；文件无法解析时退出码 2：
  board_md5=0|1      板上分区表有没有 MD5 校验项
  layout_match=0|1   nvs、otadata 和所有应用分区的位置、大小是否一致

esp32 核心 2.x 编出的固件要求分区表带 MD5。板上没有 MD5 时，只写 0x10000
固件会开机断言失败并不停重启，必须连新分区表一起写。layout_match=1 时
nvs、otadata、应用分区都不动位置，写新分区表不影响已有数据和启动分区。
"""

import struct
import sys

ENTRY = struct.Struct("<2sBBII16sI")
MAGIC_ENTRY = b"\xaa\x50"
MAGIC_MD5 = b"\xeb\xeb"
TYPE_APP = 0x00
TYPE_DATA = 0x01
SUBTYPE_OTA = 0x00
SUBTYPE_NVS = 0x02


def parse(data):
    entries = []
    has_md5 = False
    for start in range(0, len(data) - ENTRY.size + 1, ENTRY.size):
        chunk = data[start : start + ENTRY.size]
        magic = chunk[:2]
        if magic == MAGIC_ENTRY:
            _, ptype, subtype, offset, size, _label, _flags = ENTRY.unpack(chunk)
            entries.append((ptype, subtype, offset, size))
        elif magic == MAGIC_MD5:
            has_md5 = True
        else:
            break
    if not entries:
        raise ValueError("没有分区记录")
    return entries, has_md5


def key_entries(entries):
    keep = set()
    for ptype, subtype, offset, size in entries:
        if ptype == TYPE_APP or (ptype == TYPE_DATA and subtype in (SUBTYPE_OTA, SUBTYPE_NVS)):
            keep.add((ptype, subtype, offset, size))
    return keep


def compare(board, new):
    board_entries, board_md5 = parse(board)
    new_entries, _ = parse(new)
    return board_md5, key_entries(board_entries) == key_entries(new_entries)


def main(argv):
    if len(argv) != 3:
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        return 2
    try:
        with open(argv[1], "rb") as handle:
            board = handle.read()
        with open(argv[2], "rb") as handle:
            new = handle.read()
        board_md5, match = compare(board, new)
    except (OSError, ValueError) as exc:
        print(f"无法解析分区表：{exc}", file=sys.stderr)
        return 2
    print(f"board_md5={int(board_md5)}")
    print(f"layout_match={int(match)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
