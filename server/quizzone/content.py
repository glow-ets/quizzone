"""Quiz content: language-independent structure + one texts file per language.

content/quiz.json            question ids, correct answer, time, points, penalty, grouped in rounds
content/texts/<lang>.json    {"<question id>": {"text": ..., "answers": [...], "explanation": ...}}

Italian ('it') is the reference language: every question must exist there.
Other languages may be partial; a missing question falls back to Italian, so a
"bare demo translation" is just a texts file with a few questions.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional

REFERENCE_LANG = "it"
DEFAULT_MAX_OPTIONS = 4  # answer keys physically available on a team device (server --options)
MIN_OPTIONS, MAX_OPTIONS = 3, 5
MAX_TIME_S = 60          # elapsed time travels as uint16 milliseconds


class ContentError(Exception):
    def __init__(self, problems: List[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass
class Question:
    id: str
    correct: int            # 0-based index of the right answer
    n_answers: int
    time_s: int
    points: int
    penalty: int
    speed_bonus: int
    category: Dict[str, str] = field(default_factory=dict)
    round: int = 0          # index into Quiz.rounds


@dataclass
class Round:
    name: Dict[str, str]    # lang -> name ({"it": ...} when quiz.json gives a plain string)
    first: int              # index of its first question in Quiz.questions
    count: int              # number of questions

    @property
    def last(self) -> int:
        return self.first + self.count - 1


@dataclass
class Quiz:
    title: Dict[str, str]
    series: str
    questions: List[Question]
    texts: Dict[str, dict]          # lang -> {qid -> {...}}
    rounds: List[Round] = field(default_factory=list)

    def __post_init__(self):
        if not self.rounds and self.questions:          # no rounds given: the whole quiz is one round
            self.rounds = [Round({}, 0, len(self.questions))]

    @property
    def languages(self) -> List[str]:
        return sorted(self.texts)

    def localized(self, q: Question, lang: str) -> dict:
        def pick(l):
            t = self.texts.get(l, {}).get(q.id)
            return t if t and isinstance(t.get("answers"), list) and len(t["answers"]) == q.n_answers else None
        t = pick(lang) or pick(REFERENCE_LANG) or {"text": q.id, "answers": [f"#{i + 1}" for i in range(q.n_answers)]}
        cat = q.category.get(lang) or q.category.get(REFERENCE_LANG) or ""
        return {"text": t.get("text", ""), "answers": list(t["answers"]),
                "explanation": t.get("explanation", ""), "category": cat}

    def localized_title(self, lang: str) -> str:
        return self.title.get(lang) or self.title.get(REFERENCE_LANG) or ""

    def round_name(self, r: int, lang: str) -> str:
        """Name of round r; an unnamed round (a quiz without rounds) is called like the series."""
        if not (0 <= r < len(self.rounds)):
            return ""
        n = self.rounds[r].name
        return n.get(lang) or n.get(REFERENCE_LANG) or next(iter(n.values()), "") or self.series

    def round_of(self, index: int) -> int:
        """Round of the question at position `index` (0 before the first question)."""
        if 0 <= index < len(self.questions):
            return self.questions[index].round
        return 0 if index < 0 or not self.rounds else len(self.rounds) - 1


def _intfield(d: dict, key: str, default: int, problems: List[str], where: str, lo: int, hi: int) -> int:
    v = d.get(key, default)
    if isinstance(v, bool) or not isinstance(v, int) or not (lo <= v <= hi):
        problems.append(f"{where}: '{key}' must be an integer between {lo} and {hi} (got {v!r})")
        return default
    return v


def load_quiz(content_dir: str) -> Quiz:
    problems: List[str] = []
    qpath = os.path.join(content_dir, "quiz.json")
    try:
        with open(qpath, encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError) as e:
        raise ContentError([f"cannot read {qpath}: {e}"])

    texts: Dict[str, dict] = {}
    tdir = os.path.join(content_dir, "texts")
    if os.path.isdir(tdir):
        for name in sorted(os.listdir(tdir)):
            if name.endswith(".json"):
                lang = name[:-5]
                try:
                    with open(os.path.join(tdir, name), encoding="utf-8") as f:
                        texts[lang] = json.load(f)
                except (OSError, ValueError) as e:
                    problems.append(f"texts/{name}: {e}")
    if REFERENCE_LANG not in texts:
        problems.append(f"texts/{REFERENCE_LANG}.json is required (reference language)")

    defaults = raw.get("defaults", {})
    questions: List[Question] = []
    seen = set()
    rounds: List[Round] = []
    flat: List[tuple] = []          # (round index, raw question)
    if "rounds" in raw:
        if "questions" in raw:
            problems.append("quiz.json: use either 'rounds' or a top-level 'questions' list, not both")
        if not isinstance(raw["rounds"], list) or not raw["rounds"]:
            problems.append("quiz.json: 'rounds' must be a non-empty list")
        else:
            for r, rr in enumerate(raw["rounds"]):
                where = f"round #{r + 1}"
                rr = rr if isinstance(rr, dict) else {}
                name = rr.get("name")
                if isinstance(name, str):
                    name = {REFERENCE_LANG: name}
                if (not isinstance(name, dict) or not all(isinstance(v, str) for v in name.values())
                        or not any(v.strip() for v in name.values())):
                    problems.append(f"{where}: missing 'name' (a string, or one per language like 'title')")
                    name = {}
                rqs = rr.get("questions")
                if not isinstance(rqs, list) or not rqs:
                    problems.append(f"{where}: needs a non-empty 'questions' list")
                    rqs = []
                rounds.append(Round({k: v.strip() for k, v in name.items()}, 0, 0))
                flat.extend((r, rq) for rq in rqs)
    else:
        flat = [(0, rq) for rq in raw.get("questions", [])]
    for i, (rnd, rq) in enumerate(flat):
        if not isinstance(rq, dict):
            problems.append(f"question #{i + 1}: must be an object")
            continue
        qid = rq.get("id")
        where = f"question #{i + 1} ({qid})"
        if not isinstance(qid, str) or not qid:
            problems.append(f"question #{i + 1}: missing 'id'")
            continue
        if qid in seen:
            problems.append(f"{where}: duplicate id")
        seen.add(qid)
        ref = texts.get(REFERENCE_LANG, {}).get(qid)
        if not ref:
            problems.append(f"{where}: no text in {REFERENCE_LANG}.json")
            continue
        answers = ref.get("answers")
        if not isinstance(answers, list) or not (3 <= len(answers) <= 5) or not all(isinstance(a, str) and a for a in answers):
            problems.append(f"{where}: needs 3 to 5 non-empty answers in {REFERENCE_LANG}.json")
            continue
        if not isinstance(ref.get("text"), str) or not ref["text"].strip():
            problems.append(f"{where}: empty question text in {REFERENCE_LANG}.json")
        n = len(answers)
        correct = rq.get("correct")
        if isinstance(correct, bool) or not isinstance(correct, int) or not (0 <= correct < n):
            problems.append(f"{where}: 'correct' must be an index 0..{n - 1}")
            correct = 0
        merged = {**defaults, **{k: v for k, v in rq.items() if k in ("time_s", "points", "penalty", "speed_bonus")}}
        time_s = _intfield(merged, "time_s", 30, problems, where, 5, MAX_TIME_S)
        points = _intfield(merged, "points", 100, problems, where, 0, 100000)
        penalty = _intfield(merged, "penalty", 50, problems, where, 0, 100000)
        bonus = _intfield(merged, "speed_bonus", 0, problems, where, 0, 100000)
        for lang, tx in texts.items():
            if lang == REFERENCE_LANG or qid not in tx:
                continue
            a2 = tx[qid].get("answers")
            if not isinstance(a2, list) or len(a2) != n:
                problems.append(f"{where}: {lang}.json has {len(a2) if isinstance(a2, list) else 'no'} answers, expected {n}")
        questions.append(Question(qid, correct, n, time_s, points, penalty, bonus, rq.get("category", {}) or {}, rnd))
    for lang, tx in texts.items():
        for qid in tx:
            if qid not in seen:
                problems.append(f"texts/{lang}.json: unknown question id '{qid}'")
    if not questions and not problems:
        problems.append("quiz.json contains no questions")
    if problems:
        raise ContentError(problems)
    for q_i, q in enumerate(questions):         # questions are grouped by round, in order
        r = rounds[q.round] if rounds else None
        if r is not None:
            if r.count == 0:
                r.first = q_i
            r.count += 1
    return Quiz(title=raw.get("title", {}), series=raw.get("series", ""), questions=questions, texts=texts,
                rounds=rounds)


def options_problems(quiz: Quiz, max_options: int) -> List[str]:
    """Questions that offer more answers than the team devices have keys for (empty list = content fits)."""
    out = []
    for i, q in enumerate(quiz.questions):
        if q.n_answers > max_options:
            out.append(f"question #{i + 1} ({q.id}) has {q.n_answers} answers, "
                       f"but only {max_options} answer keys are supported (--options {max_options})")
    return out
