"""Game rounds: content format, round standings between rounds, per-round points."""
import json
import os
import tempfile
import unittest

from quizzone import engine as E
from quizzone.content import ContentError, load_quiz

from .helpers import CONTENT, advance, bring_online, make_engine, run_question, t_line


def write(d, quiz, texts):
    os.makedirs(os.path.join(d, "texts"), exist_ok=True)
    with open(os.path.join(d, "quiz.json"), "w") as f:
        json.dump(quiz, f)
    with open(os.path.join(d, "texts", "it.json"), "w") as f:
        json.dump(texts, f)


TEXTS = {k: {"text": k, "answers": ["1", "2", "3"]} for k in ("a", "b", "c")}


class ContentRounds(unittest.TestCase):
    def test_shipped_content_has_named_rounds(self):
        quiz = load_quiz(CONTENT)
        self.assertGreater(len(quiz.rounds), 1)
        self.assertEqual(sum(r.count for r in quiz.rounds), len(quiz.questions))
        for r, rnd in enumerate(quiz.rounds):
            self.assertTrue(quiz.round_name(r, "it"))
            self.assertTrue(all(q.round == r for q in quiz.questions[rnd.first:rnd.last + 1]))

    def test_names_per_language_or_plain_string(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, {"series": "S", "rounds": [{"name": {"it": "Uno", "en": "One"}, "questions": [{"id": "a", "correct": 0}]},
                                                {"name": "Due", "questions": [{"id": "b", "correct": 0}, {"id": "c", "correct": 1}]}]},
                  TEXTS)
            quiz = load_quiz(d)
        self.assertEqual([(r.first, r.count) for r in quiz.rounds], [(0, 1), (1, 2)])
        self.assertEqual([q.round for q in quiz.questions], [0, 1, 1])
        self.assertEqual(quiz.round_name(0, "en"), "One")
        self.assertEqual(quiz.round_name(1, "en"), "Due")             # falls back to the plain name

    def test_without_rounds_the_quiz_is_one_round_named_like_the_series(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, {"series": "Serata", "questions": [{"id": k, "correct": 0} for k in TEXTS]}, TEXTS)
            quiz = load_quiz(d)
        self.assertEqual(len(quiz.rounds), 1)
        self.assertEqual(quiz.round_name(0, "it"), "Serata")

    def test_bad_rounds_are_reported(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, {"questions": [], "rounds": [{"questions": [{"id": "a", "correct": 0}]}, {"name": "Vuoto", "questions": []}]},
                  TEXTS)
            with self.assertRaises(ContentError) as cm:
                load_quiz(d)
        text = " ".join(cm.exception.problems)
        self.assertIn("not both", text)
        self.assertIn("round #1: missing 'name'", text)
        self.assertIn("round #2: needs a non-empty 'questions'", text)


class RoundFlow(unittest.TestCase):
    def setUp(self):
        self.e, self.clock, *_ = make_engine(3, rounds=True)
        bring_online(self.e, self.clock, 3)
        self.e.cmd_config(settle_max_ms=500)
        self.r0 = self.e.quiz.rounds[0]

    def play(self, slot_right=0, slot_wrong=None):
        e = self.e
        q = e.quiz.questions[e.cursor + 1]
        if e._next_step() == E.ROUND_INTRO:               # a round starts with its intro screen
            e.cmd_next()
        answers = {slot_right: (q.correct + 1, 0)}
        if slot_wrong is not None:
            answers[slot_wrong] = ((q.correct + 1) % q.n_answers + 1, 0)
        run_question(e, self.clock, answers)
        e.cmd_reveal()

    def play_round(self, **kw):
        for _ in range(self.e.quiz.rounds[self.e.quiz.round_of(self.e.cursor + 1)].count):
            self.play(**kw)

    def test_round_standings_come_after_the_last_question_of_a_round(self):
        e = self.e
        for i in range(self.r0.count):
            self.assertFalse(e.round_end_due)
            self.play()
        self.assertTrue(e.round_end_due)
        e.cmd_next()
        self.assertEqual(e.phase, E.ROUND_END)
        snap = e.snapshot("screen")
        self.assertEqual(snap["round"]["index"], 0)
        self.assertIsNone(snap["question"])
        self.assertTrue(snap["podium"])
        e.cmd_next()                                       # the next round's intro
        self.assertEqual(e.phase, E.ROUND_INTRO)
        self.assertEqual(e.snapshot("screen")["round"]["index"], 1)
        e.cmd_next()                                       # its first question
        self.assertEqual(e.phase, E.OPEN)
        self.assertEqual(e.cursor, self.r0.count)
        self.assertEqual(e.snapshot("screen")["round"]["index"], 1)

    def test_round_points_restart_while_the_total_keeps_growing(self):
        e = self.e
        self.play_round(slot_right=0, slot_wrong=1)
        e.cmd_adjust(slot=2, delta=30)                     # a correction counts for the current round
        first = {t["slot"]: t for t in e.snapshot("control")["teams"]}
        self.assertEqual(first[0]["round_score"], first[0]["score"])
        self.assertEqual(first[2]["round_scores"][0], 30)
        e.cmd_next()                                       # round standings: points of that round only
        podium = {t["slot"]: t for t in e.snapshot("screen")["podium"]}
        self.assertEqual(podium[0]["score"], first[0]["score"])
        self.assertEqual(podium[0]["rank"], 1)
        e.cmd_next(); e.cmd_next()                         # round 2 intro, question 1: nobody has made points yet
        teams = {t["slot"]: t for t in e.snapshot("screen")["teams"]}
        self.assertEqual(teams[0]["round_score"], 0)
        self.assertEqual(teams[0]["score"], first[0]["score"])
        ans = {1: (e.q.correct + 1, 0)}                    # answer the question already open
        e.handle_line(t_line(0x101, 1, e.qseq, *ans[1], phase_seen=1))
        advance(e, self.clock, e.limit_ms / 1000 + 0.5, 3, ans, e.qseq, phase_seen=1)
        advance(e, self.clock, 1.0, 3, ans, e.qseq, phase_seen=2)
        e.cmd_reveal()
        ctl = {t["slot"]: t for t in e.snapshot("control")["teams"]}
        self.assertGreater(ctl[1]["round_scores"][1], 0)
        self.assertEqual(ctl[0]["round_scores"][1], 0)
        for t in ctl.values():                             # rounds add up to the total
            self.assertEqual(sum(t["round_scores"]), t["score"])
        # the round standings rank by round points: team 2 (index 1) is first in round 2
        for _ in range(e.quiz.rounds[1].count - 1):
            self.play(slot_right=1)
        e.cmd_next()
        self.assertEqual(e.phase, E.ROUND_END)
        podium = {t["slot"]: t for t in e.snapshot("screen")["podium"]}
        self.assertEqual(podium[1]["rank"], 1)
        e.cmd_next()
        self.assertEqual(e.phase, E.SUSPENSE)
        e.cmd_next()
        self.assertEqual(e.phase, E.FINAL)
        final = {t["slot"]: t for t in e.snapshot("screen")["podium"]}
        self.assertEqual(final[0]["score"], e.scores[0])   # the final keeps the totals

    def test_skipping_the_last_question_still_shows_the_round(self):
        e = self.e
        for _ in range(self.r0.count - 1):
            self.play()
        e.cmd_next(); e.cmd_skip()
        e.cmd_next()
        self.assertEqual(e.phase, E.ROUND_END)

    def test_redo_of_the_last_question_cancels_the_standings(self):
        e = self.e
        self.play_round()
        e.cmd_redo()
        self.assertFalse(e.round_end_due)
        self.assertEqual(e.phase, E.OPEN)

    def test_goto_the_next_round_skips_the_standings_but_not_the_intro(self):
        e = self.e
        self.play_round()
        e.cmd_goto(index=self.r0.count)
        e.cmd_next()
        self.assertEqual(e.phase, E.ROUND_INTRO)
        e.cmd_next()
        self.assertEqual(e.phase, E.OPEN)
        self.assertEqual(e.cursor, self.r0.count)

    def test_nothing_to_skip_or_redo_on_the_standings(self):
        e = self.e
        self.play_round()
        e.cmd_next()
        for cmd in (e.cmd_skip, e.cmd_redo):
            with self.assertRaises(E.CommandError):
                cmd()

    def test_round_standings_survive_a_restart(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "state.json")
            e, clock, *_ = make_engine(3, path, rounds=True)
            bring_online(e, clock, 3)
            e.cmd_config(settle_max_ms=500)
            e.cmd_next()                                   # first round's intro
            for _ in range(self.r0.count):
                run_question(e, clock, {0: (e.quiz.questions[e.cursor + 1].correct + 1, 0)}); e.cmd_reveal()
            e2, *_ = make_engine(3, path, rounds=True)
            self.assertTrue(e2.round_end_due)
            e2.cmd_next()
            self.assertEqual(e2.phase, E.ROUND_END)
            e3, *_ = make_engine(3, path, rounds=True)
            self.assertEqual(e3.phase, E.ROUND_END)
            with self.assertRaises(E.CommandError):
                e3.cmd_redo()
            e3.cmd_next()
            self.assertEqual(e3.phase, E.ROUND_INTRO)
            e4, *_ = make_engine(3, path, rounds=True)
            self.assertEqual(e4.phase, E.ROUND_INTRO)
            self.assertEqual(e4.snapshot("screen")["round"]["index"], 1)
            e4.cmd_next()
            self.assertEqual(e4.cursor, self.r0.count)

    def test_each_round_starts_with_its_intro(self):
        e = self.e
        e.cmd_next()                                       # from the lobby: the first round's intro, no question yet
        self.assertEqual(e.phase, E.ROUND_INTRO)
        snap = e.snapshot("control")
        self.assertIsNone(snap["question"])
        self.assertEqual((snap["round"]["index"], snap["round"]["first"], snap["round"]["size"]), (0, 0, self.r0.count))
        self.assertEqual(snap["next_step"], "question")
        for cmd in (e.cmd_skip, e.cmd_redo):
            with self.assertRaises(E.CommandError):
                cmd()
        e.cmd_adjust(slot=0, delta=10)                     # a correction on the intro counts for that round
        self.assertEqual(e.round_scores()[0][0], 10)
        e.cmd_next()
        self.assertEqual((e.phase, e.cursor), (E.OPEN, 0))

    def test_round_position_for_the_progress(self):
        e = self.e
        self.play_round()
        e.cmd_next(); e.cmd_next(); e.cmd_next()           # standings, intro, round 2 question 1
        r = e.snapshot("screen")["round"]
        self.assertEqual((e.cursor - r["first"] + 1, r["size"]), (1, e.quiz.rounds[1].count))

    def test_next_step_names_what_the_button_does(self):
        e = self.e
        steps = []
        while e.phase != E.FINAL:
            snap = e.snapshot("control")
            if snap["next_step"] is None:                  # a question is on: close it and show the answer
                if e.phase == E.OPEN:
                    e.cmd_close()
                self.clock.adv(1); e.tick()
                e.cmd_reveal(force=True)
                continue
            steps.append(snap["next_step"])
            e.cmd_next()
        n0, n1 = (r.count for r in e.quiz.rounds)
        self.assertEqual(steps, ["round_intro"] + ["question"] * n0 + ["round_end", "round_intro"] + ["question"] * n1
                         + ["round_end", "suspense", "final"])

    def test_csv_has_rounds(self):
        e = self.e
        self.play_round()
        csv = e.export_csv()
        self.assertIn("round,question", csv)
        head = next(l for l in csv.splitlines() if l.startswith("team,final score"))
        self.assertEqual(head.split(",")[2:], [e.quiz.round_name(r, e.lang) for r in range(len(e.quiz.rounds))])


if __name__ == "__main__":
    unittest.main()
