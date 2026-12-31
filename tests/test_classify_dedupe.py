"""近似去重标记与规则分类。"""
from tangroot.classify import UNDETERMINED, classify_by_name, inherit_container
from tangroot.config import load_config
from tangroot.dedupe import COPY_SUFFIX, choose_canonical, mark_suspects, near_duplicate_groups

CFG = load_config()


def test_关键词规则判定类别地域支系层级():
    result = classify_by_name("湖南永州三庙唐氏与外迁后裔世系代次排行字辈对照1.doc", "document", CFG)
    assert (result["category"], result["region"], result["branch"], result["tier"]) == ("zibei", "零陵", "三庙", "T1")
    assert result["needs_ai"] is False

    result = classify_by_name("5359.上海唐氏族谱： 不分卷.pdf", "pdf", CFG)
    assert (result["category"], result["region"], result["tier"]) == ("qita", "其他", "T3")

    result = classify_by_name("荣昌县双河镇唐氏永俊公宗支家谱.zip", "archive", CFG)
    assert (result["category"], result["region"], result["tier"]) == ("zupu", "川渝", "T2")  # 他乡之谱，T1 降 T2

    result = classify_by_name("唐氏明宗家谱.pdf", "pdf", CFG)
    assert (result["category"], result["region"], result["needs_ai"]) == ("zupu", UNDETERMINED, True)

    result = classify_by_name("某某母亲生病情况图片集.doc", "document", CFG)
    assert (result["category"], result["tier"]) == ("wuguan", "T4")


def test_判不出的留未定并交给复核():
    result = classify_by_name("IMG_20140508_122456.jpg", "image", CFG)
    assert result["category"] == UNDETERMINED
    assert result["tier"] is None and result["needs_ai"] is True
    assert classify_by_name("即将进入村庄.mp4", "video", CFG)["category"] == "yingxiang"


def test_压缩包成员继承压缩包的类别():
    container = {"file_id": "f-aaaaaaaa", "category": "zupu", "region": "零陵", "branch": "枫塘", "tier": "T1"}
    member = {"category": UNDETERMINED, "region": UNDETERMINED, "branch": UNDETERMINED, "tier": None,
              "suspect_dup_of": None, "classify": {"by": None, "rule": None, "confidence": "low", "needs_ai": True}}
    assert inherit_container(member, container) is True
    assert (member["category"], member["branch"], member["tier"]) == ("zupu", "枫塘", "T1")
    assert member["classify"]["needs_ai"] is False  # 继承来的类别不必再复核


def test_继承来的类别不必复核但疑似重复仍要复核():
    container = {"file_id": "f-aaaaaaaa", "category": "zupu", "region": "川渝", "branch": UNDETERMINED, "tier": "T2"}
    member = {"category": UNDETERMINED, "region": UNDETERMINED, "branch": UNDETERMINED, "tier": None,
              "suspect_dup_of": "f-cccccccc", "classify": {"needs_ai": True}}
    assert inherit_container(member, container) is True
    assert member["classify"]["needs_ai"] is True


def test_自名判类但地域未定的谱牒_继承地域后降级并解除复核():
    container = {"file_id": "f-bbbbbbbb", "category": "zupu", "region": "川渝", "branch": UNDETERMINED, "tier": "T2"}
    member = {"category": "zupu", "region": UNDETERMINED, "branch": UNDETERMINED, "tier": "T1",
              "suspect_dup_of": None, "classify": {"by": "rule", "rule": "谱牒原件", "confidence": "high", "needs_ai": True}}
    assert inherit_container(member, container) is True
    assert (member["region"], member["tier"]) == ("川渝", "T2")  # 他乡谱牒降 T2
    assert member["classify"]["needs_ai"] is False  # 地域已定，解除复核


def test_副本后缀识别():
    assert COPY_SUFFIX.search("倡议书 (1).doc")
    assert COPY_SUFFIX.search("朝魁公 (1) (1).docx")
    assert not COPY_SUFFIX.search("姓氏寻源(1-3卷)-[清]张澍.pdf")


def _rec(file_id, width=100, height=100):
    return {"file_id": file_id, "width": width, "height": height, "names": [{"name": file_id}],
            "near_dup_of": None, "suspect_dup_of": None, "classify": {}}


def test_近似重复分组并选分辨率高的为正本():
    hashes = {"f-1": 0b11110000, "f-2": 0b11110001, "f-3": 0xFFFFFFFFFFFFFFFF}
    assert near_duplicate_groups(hashes) == [["f-1", "f-2"]]
    small, big = _rec("f-1", 640, 480), _rec("f-2", 4000, 3000)
    assert choose_canonical([small, big]) is big


def test_清单里只标记疑似重复_不合并():
    cat = {"files": [_rec("f-1", 640, 480), _rec("f-2", 4000, 3000)]}
    lookup = {r["file_id"]: r for r in cat["files"]}
    assert mark_suspects(cat, {"f-1": 0, "f-2": 1}, lookup) == 1
    assert cat["files"][0]["suspect_dup_of"] == "f-2"
    assert cat["files"][0]["near_dup_of"] is None  # 合并与否留给复核
    assert cat["files"][0]["classify"]["needs_ai"] is True
    assert cat["files"][1]["suspect_dup_of"] is None


def test_仅继承支系而地域仍未定时_保持待复核():
    container = {"file_id": "f-dddddddd", "category": "zupu", "region": UNDETERMINED, "branch": "枫塘", "tier": "T1"}
    member = {"category": UNDETERMINED, "region": UNDETERMINED, "branch": UNDETERMINED, "tier": None,
              "suspect_dup_of": None, "classify": {"needs_ai": True}}
    assert inherit_container(member, container) is True
    assert member["branch"] == "枫塘" and member["region"] == UNDETERMINED
    assert member["classify"]["needs_ai"] is True  # 地域仍未定：不退出复核队列


def test_驳回只对当时正本生效_新正本仍会标记():
    rejected = _rec("f-1", 640, 480)
    rejected["dup_rejected_of"] = "f-2"
    other = _rec("f-2", 640, 480)
    bigger = _rec("f-3", 4000, 3000)
    cat = {"files": [rejected, other, bigger]}
    lookup = {r["file_id"]: r for r in cat["files"]}
    hashes = {"f-1": 0b0, "f-2": 0b1, "f-3": 0b10}  # 三张互相相似 → 一组
    assert mark_suspects(cat, hashes, lookup) == 2  # f-1 与 f-2 都成了新正本 f-3 的疑似重复
    assert rejected["suspect_dup_of"] == "f-3"  # 驳回只针对 f-2；新正本 f-3 仍标记
    assert other["suspect_dup_of"] == "f-3"  # f-2 从未与 f-3 裁决过，照常标记
    assert bigger["suspect_dup_of"] is None
