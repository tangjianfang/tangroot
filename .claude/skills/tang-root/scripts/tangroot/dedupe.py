"""近似去重：感知哈希分组并选正本。只做标记，合并与否由复核确认。"""
from __future__ import annotations

import re

from tangroot.hashing import hamming

NEAR_THRESHOLD = 6
COPY_SUFFIX = re.compile(r"\s*\(\d+\)(?=\.[^.]*$)")  # 文件名末尾的 (1)、(2) 等副本后缀


def near_duplicate_groups(hashes: dict[str, int], threshold: int = NEAR_THRESHOLD) -> list[list[str]]:
    """hashes：{file_id: 感知哈希}。返回若干组，每组是 ≥2 个疑似同页的 file_id。"""
    ids = sorted(hashes)
    parent = {i: i for i in ids}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for index, a in enumerate(ids):
        for b in ids[index + 1:]:
            if hamming(hashes[a], hashes[b]) <= threshold:
                parent[find(b)] = find(a)
    groups: dict[str, list[str]] = {}
    for i in ids:
        groups.setdefault(find(i), []).append(i)
    return [group for group in groups.values() if len(group) > 1]


def choose_canonical(members: list[dict]) -> dict:
    """正本：像素面积最大者；并列取不带副本后缀的文件名；再并列取文件名字典序最小者。"""
    def key(rec):
        area = (rec.get("width") or 0) * (rec.get("height") or 0)
        name = rec["names"][0]["name"]
        return (-area, bool(COPY_SUFFIX.search(name)), name)

    return sorted(members, key=key)[0]


def mark_suspects(cat: dict, hashes: dict[str, int], lookup: dict[str, dict]) -> int:
    """在清单里标记疑似重复：非正本的 suspect_dup_of 指向正本。返回本次标记的数量。"""
    marked = 0
    for group in near_duplicate_groups(hashes):
        members = [lookup[i] for i in group]
        canonical = choose_canonical(members)
        for rec in members:
            if rec.get("dup_rejected_of") == canonical["file_id"]:
                continue  # 该记录只驳回过与「这个正本」的重复；新正本仍会标记
            if rec is not canonical and not rec["near_dup_of"]:
                rec["suspect_dup_of"] = canonical["file_id"]
                rec["classify"]["needs_ai"] = True
                marked += 1
    return marked
