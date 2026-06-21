"""A tiny finance news summary and verification agent demo.

This demo intentionally uses only Python standard library code. It is not a
financial model and does not provide investment advice. It is a portfolio
prototype that shows a simple agent workflow:

read -> summarize -> extract facts -> raise verification questions -> rewrite.
"""

from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path


NUMBER_RE = re.compile(
    r"(\d+(?:\.\d+)?\s*(?:万|亿|%|pct|个百分点|元|美元|亿元|万辆|人|家|次|页|天|年|月|日|季度|Q\d)?)"
)
FORECAST_RE = re.compile(r"(预计|预期|有望|指引|预测|目标|计划|将|未来|可能)")
SOURCE_RE = re.compile(r"(公告|财报|年报|季报|电话会|交易所|公司表示|管理层|数据显示|报告)")


@dataclass
class Fact:
    kind: str
    text: str
    note: str


@dataclass
class AgentResult:
    summary: list[str]
    facts: list[Fact]
    checks: list[str]
    xiaohongshu: str


def normalize_text(text: str) -> str:
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"#+\s*", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[。！？；;])\s*", text)
    return [part.strip() for part in parts if part.strip()]


def filter_content_sentences(sentences: list[str]) -> list[str]:
    skipped_markers = ["说明：", "示例财经资讯"]
    return [
        sentence
        for sentence in sentences
        if not sentence.startswith(">") and not any(marker in sentence for marker in skipped_markers)
    ]


def summarize(sentences: list[str]) -> list[str]:
    if not sentences:
        return ["没有读到有效文本。"]

    scored: list[tuple[int, int, str]] = []
    for index, sentence in enumerate(sentences):
        score = 0
        if NUMBER_RE.search(sentence):
            score += 2
        if SOURCE_RE.search(sentence):
            score += 1
        if FORECAST_RE.search(sentence):
            score += 1
        if any(word in sentence for word in ["收入", "交付", "利润", "毛利率", "用户", "增长"]):
            score += 1
        scored.append((score, index, sentence))

    opening = sentences[0]
    selected = [opening]
    for _, _, sentence in sorted(scored, key=lambda item: (-item[0], item[1])):
        if sentence not in selected:
            selected.append(sentence)
        if len(selected) >= 4:
            break
    return selected


def extract_facts(sentences: list[str]) -> list[Fact]:
    facts: list[Fact] = []
    for sentence in sentences:
        has_number = NUMBER_RE.search(sentence)
        has_forecast = FORECAST_RE.search(sentence)
        has_source = SOURCE_RE.search(sentence)

        if not (has_number or has_forecast or has_source):
            continue

        if has_forecast:
            kind = "预测/指引"
            note = "涉及未来判断，需要检查假设和原文表述"
        elif has_number:
            kind = "数字/比例"
            note = "涉及经营数据，需要检查来源、时间和口径"
        else:
            kind = "来源线索"
            note = "出现来源表述，适合回到原文确认"

        facts.append(Fact(kind=kind, text=sentence, note=note))

    return facts[:10]


def build_checks(facts: list[Fact]) -> list[str]:
    checks = [
        "这段材料的原始来源是什么？是公司公告、财报、新闻稿，还是二手报道？",
        "材料里的时间是否说清楚？例如本季度、上半年、全年分别指哪个区间？",
        "关键数字的口径是否一致？例如交付量是批发还是零售，毛利率是整体还是单项业务？",
    ]

    if any(fact.kind == "预测/指引" for fact in facts):
        checks.append("涉及预测、目标或指引的句子，是否把“可能发生”写成了“已经发生”？")

    if any("同比" in fact.text or "环比" in fact.text for fact in facts):
        checks.append("同比或环比增长的基期是什么？是否存在低基数或季节性影响？")

    if any("利润" in fact.text or "毛利率" in fact.text or "亏损" in fact.text for fact in facts):
        checks.append("利润、亏损和毛利率是否区分了公司整体、主营业务和一次性因素？")

    checks.append("如果要转成公开内容，哪些结论需要改成更谨慎的说法？")
    return checks


def make_xiaohongshu(summary: list[str], facts: list[Fact], checks: list[str]) -> str:
    fact_lines = "\n".join(f"- {fact.text}" for fact in facts[:3]) or "- 暂未提取到明显数字。"
    check_lines = "\n".join(f"{idx}. {item}" for idx, item in enumerate(checks[:4], start=1))
    first_summary = summary[0] if summary else "这段材料主要围绕一家公司或行业的最新变化。"

    return f"""标题：看财经新闻时，我会先让 AI 帮我做这 3 件事

开头：
这段材料我不会直接拿来下结论。我的做法是先让 AI 帮我把重点拎出来，再回头检查来源、时间和口径。

这次材料的核心意思：
{first_summary}

我先抓到的几个信息：
{fact_lines}

我会继续检查：
{check_lines}

收藏点：
看财经内容时，可以先按这个顺序走：先摘要，再找数字，再查来源，最后再写自己的判断。

评论引导：
你读财经新闻时，最容易漏看的是来源、时间，还是数据口径？
"""


def render_markdown(input_path: Path, result: AgentResult) -> str:
    fact_rows = "\n".join(
        f"| {fact.kind} | {fact.text} | {fact.note} |" for fact in result.facts
    )
    if not fact_rows:
        fact_rows = "| 暂无 | 未提取到明显事实句 | 可换一段更具体的材料再试 |"

    checks = "\n".join(f"- {item}" for item in result.checks)
    summary = "\n".join(f"- {item}" for item in result.summary)

    return f"""# 金融资讯摘要与核验结果

输入文件：`{input_path.as_posix()}`

> 说明：这是本地规则型 demo 的输出，只用于展示 Agent 工作流，不构成投资建议。

## 一句话摘要

{summary}

## 关键事实

| 类型 | 原文片段 | 为什么重要 |
|---|---|---|
{fact_rows}

## 待核验点

{checks}

## 小红书草稿

{result.xiaohongshu}

## Agent 运行记录

1. 摘要 Agent：先从文本里找出带数字、来源和预测的句子。
2. 事实抽取 Agent：把数字、比例、时间、预测句标出来。
3. 核验 Agent：根据事实类型生成检查问题。
4. 内容转写 Agent：把材料改成更适合小红书的朴素表达。
"""


def run_agent(input_path: Path) -> AgentResult:
    raw_text = input_path.read_text(encoding="utf-8")
    text = normalize_text(raw_text)
    sentences = filter_content_sentences(split_sentences(text))
    summary = summarize(sentences)
    facts = extract_facts(sentences)
    checks = build_checks(facts)
    xiaohongshu = make_xiaohongshu(summary, facts, checks)
    return AgentResult(summary=summary, facts=facts, checks=checks, xiaohongshu=xiaohongshu)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Finance news summary and verification agent demo")
    parser.add_argument("input", type=Path, help="Path to a markdown or text file")
    parser.add_argument("-o", "--output", type=Path, default=Path("outputs/output.md"))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = run_agent(args.input)
    rendered = render_markdown(args.input, result)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
