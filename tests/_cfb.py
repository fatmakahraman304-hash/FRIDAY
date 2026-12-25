"""A compound file written by hand for the tests: {"name": bytes, "folder": {…}} → the bytes of a .msg, .rvt …"""
import struct

FREE, END, FATS = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD


def build(tree: dict) -> bytes:
    entries, blobs = [["Root Entry", 5, FREE, FREE, FREE, END, 0]], []

    def add(folder: dict, parent: int) -> None:
        last = None
        for name, value in folder.items():
            n = len(entries)
            entries.append([name, 1 if isinstance(value, dict) else 2, FREE, FREE, FREE, END, 0])
            if last is None:
                entries[parent][4] = n
            else:
                entries[last][3] = n
            last = n
            if isinstance(value, dict):
                add(value, n)
            else:
                blobs.append((n, value))
    add(tree, 0)
    sectors, fat = [], []

    def put(data: bytes) -> int:
        first, parts = len(sectors), [data[i:i + 512].ljust(512, b"\0") for i in range(0, len(data), 512)]
        for i, part in enumerate(parts):
            sectors.append(part)
            fat.append(first + i + 1 if i + 1 < len(parts) else END)
        return first
    for n, value in blobs:
        if value:
            entries[n][5], entries[n][6] = put(value), len(value)
    folder = b"".join(name.encode("utf-16-le").ljust(64, b"\0")[:64] + struct.pack("<HBBIII", len(name) * 2 + 2, kind, 1, left, right, child) + bytes(36) + struct.pack("<III", start, size, 0)
                      for name, kind, left, right, child, start, size in entries)
    first_dir = put(folder)
    n_fat = 1
    while (len(fat) + n_fat) * 4 > n_fat * 512:
        n_fat += 1
    where = list(range(len(sectors), len(sectors) + n_fat))
    fat += [FATS] * n_fat
    table = struct.pack(f"<{len(fat)}I", *fat).ljust(n_fat * 512, b"\xff")
    head = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(16) + struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6) + bytes(6) + struct.pack("<IIIIIIIII", 0, n_fat, first_dir, 0, 0, END, 0, END, 0)
    return head + struct.pack("<109I", *(where + [FREE] * (109 - n_fat))) + b"".join(sectors) + table
