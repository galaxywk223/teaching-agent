"""读取 skills/ 目录。新增一个技能只需要新建 skills/<名称>/SKILL.md。"""
from dataclasses import dataclass

import yaml

from .config import ROOT


@dataclass
class Skill:
    name: str
    title: str
    kind: str            # answer：问答；document：先列大纲再逐节写；exam：分题型命题
    description: str
    example: str
    body: str
    sections: str = "4-6"


def load():
    skills = {}
    for path in sorted((ROOT / "skills").glob("*/SKILL.md")):
        _, head, body = path.read_text(encoding="utf-8").split("---\n", 2)
        skill = Skill(**yaml.safe_load(head), body=body.strip())
        if skill.kind not in ("answer", "document", "exam"):
            raise ValueError(f"{path}：kind 只能是 answer、document 或 exam")
        skills[skill.name] = skill
    return skills
