"""旧数据回洗回归：clean_legacy_jd 拆分规则 + scripts/clean-legacy-jd.py 写库与幂等。

全部使用临时库与构造文本，不触碰真实数据、不触网。
"""

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

from core import jd_text

ROOT = Path(__file__).resolve().parent.parent


def test_clean_legacy_jd_strips_hr_card_and_peels_head_tags():
    raw = "\n".join(
        [
            "实施交付经验",
            "PMP",
            "计算机相关专业",
            "1、负责机器人产品的需求分析与方案设计；",
            "2、熟悉 Python 与 FastAPI。",
            "沈女士",
            "刚刚活跃",
            "灵智云创",
            "·",
            "HRM",
        ]
    )
    text, kws = jd_text.clean_legacy_jd(raw, company="灵智云创")
    assert "负责机器人产品的需求分析" in text
    assert "熟悉 Python 与 FastAPI" in text
    for tail in ("沈女士", "刚刚活跃", "灵智云创", "HRM", "·"):
        assert tail not in text
    assert kws == ["实施交付经验", "PMP", "计算机相关专业"]


def test_clean_legacy_jd_strips_headhunter_tail_even_when_company_field_misaligned():
    raw = "\n".join(
        [
            "1、负责平台架构设计，熟悉 Python 与 Kubernetes。",
            "认证资质",
            "人力资源服务许可证",
            "高蒙",
            "长沙简聘信息科技...",
            "·",
            "猎头顾问",
        ]
    )
    # 旧数据里 company 字段常错位成经验段（如 5-10年），不能依赖它
    text, kws = jd_text.clean_legacy_jd(raw, company="5-10年", hr_name="·", hr_title="猎头顾问")
    assert text == "1、负责平台架构设计，熟悉 Python 与 Kubernetes。"
    assert "认证资质" not in text and "猎头顾问" not in text
    assert "Python" in kws and "Kubernetes" in kws  # 无头部标签 → 词典兜底


def test_clean_legacy_jd_mid_document_heading_does_not_truncate_prefix():
    raw = "\n".join(
        [
            "一：负责门店筹建全流程落地，统筹证照与工程节点。",
            "二：负责供应商谈判与合同履约。",
            "职位要求：",
            "1、五年以上零售筹建经验；",
            "2、能适应出差。",
            "胡女士",
            "刚刚活跃",
            "星和动力",
            "·",
            "HRBP",
        ]
    )
    text, _ = jd_text.clean_legacy_jd(raw, company="星和动力")
    assert "负责门店筹建全流程落地" in text  # 中段「职位要求：」不能把前文截掉
    assert "五年以上零售筹建经验" in text
    assert "胡女士" not in text and "HRBP" not in text


def test_clean_legacy_jd_tag_only_keeps_no_text():
    raw = "\n".join(["网络安全产品", "B端产品", "G端产品/政务产品", "云计算产品", "AI产品"])
    text, kws = jd_text.clean_legacy_jd(raw)
    assert text == ""
    assert "B端产品" in kws and "AI产品" in kws


def test_clean_legacy_jd_online_tail_and_split_name():
    raw = "\n".join(
        [
            "要求有园林绿化中级及以上职称",
            "李",
            "萍",
            "刚刚活跃",
            "武汉安薪劳务有限公司",
            "·",
            "招聘者",
        ]
    )
    text, _ = jd_text.clean_legacy_jd(raw, company="武汉安薪劳务有限公司")
    assert text == "要求有园林绿化中级及以上职称"


def test_looks_like_tag_rejects_headings_and_prose_lines():
    assert jd_text._looks_like_tag("B端产品")
    assert jd_text._looks_like_tag("Docker K8s、CI/CD")
    assert not jd_text._looks_like_tag("⼯作职责")  # 康熙部首 NFKC 后命中标题
    assert not jd_text._looks_like_tag("工作职责")
    assert not jd_text._looks_like_tag("B/S架构Web应用的开发")
    assert not jd_text._looks_like_tag("项目地点在云贵川或华中区域等")
    assert not jd_text._looks_like_tag("超喵AI｜AI教育应用产品经理")
    assert not jd_text._looks_like_tag("1、负责后端开发")


def test_clean_jd_text_stops_at_qualification_lines():
    raw = "岗位职责\n负责后端服务开发。\n认证资质\n人力资源服务许可证\n某人力资源公司"
    out = jd_text.clean_jd_text(raw)
    # 小节标题「岗位职责」保留（正文结构），尾部资质行截断
    assert out == "岗位职责\n负责后端服务开发。"


def _run_script(db_path: Path, *extra: str) -> dict:
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "clean-legacy-jd.py"), "--db", str(db_path), *extra],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    for line in proc.stdout.splitlines():
        if line.startswith("CLEAN_RESULT "):
            return json.loads(line[len("CLEAN_RESULT "):])
    raise AssertionError("脚本未输出 CLEAN_RESULT: " + proc.stdout)


def test_script_dry_run_apply_backup_and_idempotent(tmp_path):
    db = tmp_path / "legacy.db"
    con = sqlite3.connect(str(db))
    con.execute(
        "CREATE TABLE applications (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, "
        "hr_name TEXT, hr_title TEXT, description TEXT)"
    )
    con.executemany(
        "INSERT INTO applications (job_title, company, hr_name, hr_title, description) VALUES (?,?,?,?,?)",
        [
            (
                "项目经理",
                "星和动力",
                "胡女士",
                "HRBP",
                "项目管理\n1、负责门店筹建与验收；\n胡女士\n刚刚活跃\n星和动力\n·\nHRBP",
            ),
            (
                "后端工程师",
                "示例科技",
                "",
                "",
                "1、负责后端服务开发，熟悉 Python；\n认证资质\n人力资源服务许可证\n高蒙\n长沙简聘信息科技...\n·\n猎头顾问",
            ),
        ],
    )
    con.commit()
    con.close()

    dry = _run_script(str(db), "--dry-run")
    assert dry["mode"] == "dry-run"
    assert dry["changed"] == 2 and dry["updated_desc"] == 2
    con = sqlite3.connect(str(db))
    assert con.execute("SELECT description FROM applications WHERE id=1").fetchone()[0].startswith("项目管理")
    con.close()

    applied = _run_script(str(db), "--apply")
    assert applied["mode"] == "apply"
    assert applied["updated_desc"] == 2 and applied["updated_kws"] == 2
    assert applied["backup"] and Path(applied["backup"]).exists()

    con = sqlite3.connect(str(db))
    con.row_factory = sqlite3.Row
    a1 = con.execute("SELECT description, jd_keywords FROM applications WHERE id=1").fetchone()
    a2 = con.execute("SELECT description, jd_keywords FROM applications WHERE id=2").fetchone()
    con.close()
    assert "负责门店筹建与验收" in a1["description"] and "胡女士" not in a1["description"]
    assert json.loads(a1["jd_keywords"]) == ["项目管理"]
    assert "负责后端服务开发" in a2["description"] and "猎头顾问" not in a2["description"]
    assert "Python" in json.loads(a2["jd_keywords"])

    again = _run_script(str(db), "--apply", "--no-backup")
    assert again["skipped_cleaned"] == 2 and again["changed"] == 0
