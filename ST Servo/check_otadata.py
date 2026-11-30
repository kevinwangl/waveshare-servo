#!/usr/bin/env python3
"""解析 ESP32 otadata 分区，输出 bootloader 下次会启动的应用分区子类型。

用法：check_otadata.py <otadata.bin> <OTA 分区个数> <是否有 factory 分区: 0|1>
输出：ota_0 / ota_1 / ... / factory，退出码 0；数据无法解析时退出码 2。

规则与 ESP-IDF bootloader 一致：
- otadata 有两条记录，分别在偏移 0x0 和 0x1000，每条 32 字节：
  ota_seq(u32) + seq_label[20] + ota_state(u32) + crc(u32)
- 记录有效：ota_seq 不是 0xFFFFFFFF，crc == crc32_le(0xFFFFFFFF, ota_seq)，
  且 ota_state 不是 INVALID(3) 或 ABORTED(4)
- 两条都无效：有 factory 启动 factory，否则启动 ota_0
- 否则取 ota_seq 较大的一条，启动 ota_((ota_seq - 1) % OTA 分区个数)
"""

import binascii
import struct
import sys

SECTOR = 0x1000
ENTRY = struct.Struct("<I20sII")
STATE_INVALID = 3
STATE_ABORTED = 4


def valid_seq(raw):
    seq, _label, state, crc = ENTRY.unpack_from(raw)
    if seq == 0xFFFFFFFF:
        return None
    if crc != binascii.crc32(struct.pack("<I", seq), 0xFFFFFFFF):
        return None
    if state in (STATE_INVALID, STATE_ABORTED):
        return None
    return seq


def boot_target(data, ota_count, has_factory):
    if len(data) < SECTOR + ENTRY.size:
        raise ValueError(f"otadata 只有 {len(data)} 字节")
    seqs = [s for s in (valid_seq(data[0:]), valid_seq(data[SECTOR:])) if s is not None]
    if not seqs:
        return "factory" if has_factory else "ota_0"
    if ota_count < 1:
        raise ValueError("分区表里没有 OTA 应用分区")
    return f"ota_{(max(seqs) - 1) % ota_count}"


def main(argv):
    if len(argv) != 4:
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        return 2
    try:
        with open(argv[1], "rb") as handle:
            data = handle.read()
        print(boot_target(data, int(argv[2]), argv[3] == "1"))
    except (OSError, ValueError) as exc:
        print(f"无法解析 otadata：{exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
