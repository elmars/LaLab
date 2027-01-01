"""Learning together: the connection, both kinds of duels, the weekly goal and the stake."""

import itertools
import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta

import psycopg
import pytest
from conftest import NOW
from fastapi.testclient import TestClient
from packs import base_pack, noun, write_pack
from psycopg.types.json import Jsonb
from test_api import Person
from test_speaking import OTHER_WORD, PERFECT, WEAK_U, Ear, Mouth, scores, tone

from lalab.app import create_app
from lalab.speech.base import SpeechUnavailable
from lalab.speech.voices import VoiceLibrary

# NOW is a Monday, ten in the morning.
TODAY, YESTERDAY = date(2027, 1, 11), date(2027, 1, 10)
WEEK, HOUR = timedelta(days=7), timedelta(hours=1)
NOUNS = {
    "hus": "Haus", "bok": "Buch", "kniv": "Messer", "ost": "Käse", "skruv": "Schraube", "lampa": "Lampe",
    "stol": "Stuhl", "bord": "Tisch", "katt": "Katze", "hund": "Hund", "fisk": "Fisch", "blomma": "Blume",
}  # fmt: skip
WORDS = list(NOUNS)


@pytest.fixture
def pack_path(tmp_path):
    data = base_pack()
    data["meta"]["voices"] = ["one"]
    data["words"] += [noun(w, meaning=m) for w, m in NOUNS.items() if w != "hus"]
    data["sounds"] = {
        "features": {"long_u": {"title": "u", "tip": "Lippen nach vorn."}},
        "words": {"hus": "h u=long_u s"},
    }
    return write_pack(tmp_path / "pack", data)


@pytest.fixture
def app(settings):
    app = create_app(settings)
    app.state.now = lambda: NOW
    app.state.assessor = Ear()
    app.state.voices = VoiceLibrary(app.state.db, app.state.pack, Mouth(), pause=0.0001)
    return app


@pytest.fixture
def http(app):
    with TestClient(app) as client:
        app.state.voices._thread.join(5)
        yield client


@pytest.fixture
def ear(app):
    return app.state.assessor


class Player(Person):
    def __init__(self, client, name):
        super().__init__(client, name)
        self.name = name
        self.waiting()  # opens LaLab once

    def waiting(self):
        return self.get("/api/me").json()["together"]["waiting"]

    def people(self):
        reply = self.get("/api/together")
        assert reply.status_code == 200, reply.text
        return reply.json()

    def partners(self):
        return [c["name"] for c in self.people()["connected"]]

    def path(self, other=None):
        """Below this address is everything about the pair with somebody, or about the only one."""
        found = [c["id"] for c in self.people()["connected"] if other is None or c["name"] == other.name]
        assert len(found) == 1, "say with whom"
        return f"/api/together/pairs/{found[0]}"

    def page(self, other=None):
        reply = self.get(self.path(other))
        assert reply.status_code == 200, reply.text
        return reply.json()

    def duel(self, duel_id):
        return self.get(f"/api/together/duels/{duel_id}")

    def try_to_challenge(self, kind="words", other=None, **how):
        return self.post(f"{self.path(other)}/duels", kind=kind, **how)

    def challenge(self, kind="words", other=None, **how):
        reply = self.try_to_challenge(kind, other, **how)
        assert reply.status_code == 200, reply.text
        return reply.json()["id"]

    def reply(self, duel_id, task, text, answer_id=None):
        return self.post(
            f"/api/together/duels/{duel_id}/answers", answer_id=str(answer_id or uuid.uuid4()), task=task,
            answer=text,
        )  # fmt: skip

    def play(self, app, duel_id, right=99, first=0):
        """Answers all tasks, the first ones right."""
        tasks = stored_tasks(app, duel_id)
        for n in range(first, len(tasks)):
            reply = self.reply(duel_id, n, tasks[n]["accept"][0] if n < right else "xyz")
            assert reply.status_code == 200, reply.text

    def say(self, duel_id, audio=None, answer_id=None):
        return self.client.post(
            f"/api/together/say/{duel_id}", params={"answer_id": str(answer_id or uuid.uuid4())},
            content=audio or tone(), headers=self.headers,
        )  # fmt: skip

    def stop(self, duel_id):
        return self.post(f"/api/together/duels/{duel_id}/stop")


@pytest.fixture
def anna(http):
    return Player(http, "anna")


@pytest.fixture
def ben(http):
    return Player(http, "ben")


@pytest.fixture
def clara(http):
    return Player(http, "clara")


@pytest.fixture
def pair(anna, ben):
    connect(anna, ben)
    return anna, ben


def connect(one, other):
    assert one.post("/api/together/invite", username=other.name).status_code == 200
    assert other.post("/api/together/accept", username=one.name).status_code == 200
    assert (one.name in other.partners(), other.name in one.partners()) == (True, True)


def sql(app, query, *args):
    with app.state.db.transaction() as conn:
        cursor = conn.execute(query, args)
        return cursor.fetchall() if cursor.description else None


def stored_tasks(app, duel_id):
    return sql(app, "SELECT tasks FROM duels WHERE id = %s", duel_id)[0]["tasks"]


def knows(app, person, words, skills=("read",), correct=True, since=YESTERDAY):
    for word, skill in itertools.product(words, skills):
        sql(
            app,
            """INSERT INTO item_state (user_id, pack, kind, item_id, skill, card, due, introduced_on,
                                       ever_correct)
               SELECT id, 'sv', 'word', %s, %s, %s, %s, %s, %s FROM users WHERE username = %s""",
            word, skill, Jsonb({}), NOW + WEEK * 10, since, correct, person.name,
        )  # fmt: skip


def answered(app, person, day, words, outcome="correct", kind="word"):
    for word in words:
        sql(
            app,
            """INSERT INTO answers (answer_id, user_id, pack, kind, item_id, skill, outcome, learning_day,
                                    answered_at)
               SELECT %s, id, 'sv', %s, %s, 'read', %s, %s, %s FROM users WHERE username = %s""",
            uuid.uuid4(), kind, word, outcome, day, NOW, person.name,
        )  # fmt: skip


@pytest.fixture
def ready(app, pair):
    """Anna and Ben are connected and have six words in common."""
    for person in pair:
        knows(app, person, WORDS[:6])
    return pair


def at(app, moment):
    app.state.now = lambda: moment


def together(*actions):
    """Runs all of them at the same time."""
    with ThreadPoolExecutor(len(actions)) as pool:
        return [f.result() for f in [pool.submit(a) for a in actions]]


# --- the connection ----------------------------------------------------------------------------


NOBODY = {"connected": [], "invitations": [], "invited": [], "people": []}


def test_alone_there_is_nobody_to_invite(anna):
    assert anna.people() == NOBODY


def test_an_invitation_has_to_be_accepted(anna, ben, clara):
    assert anna.people()["people"] == ["ben", "clara"]
    page = anna.post("/api/together/invite", username="ben").json()
    assert page == NOBODY | {"invited": ["ben"], "people": ["clara"]}
    assert ben.people() == NOBODY | {"invitations": ["anna"], "people": ["clara"]}
    page = ben.post("/api/together/accept", username="anna").json()
    assert [(c["name"], c["waiting"]) for c in page["connected"]] == [("anna", None)]
    assert (page["invitations"], page["people"]) == ([], ["clara"])
    assert anna.partners() == ["ben"]
    assert anna.page()["partner"] == "ben"


def test_an_invitation_can_be_declined_and_taken_back(anna, ben):
    for who, name in ((ben, "anna"), (anna, "ben")):
        anna.post("/api/together/invite", username="ben")
        page = who.post("/api/together/decline", username=name).json()
        assert page == NOBODY | {"people": [name]}
        assert anna.people()["invited"] == []
        assert ben.post("/api/together/accept", username="anna").status_code == 404
    assert ben.post("/api/together/decline", username="anna").status_code == 200, "twice is fine"


def test_nobody_declines_for_somebody_else(anna, ben, clara):
    anna.post("/api/together/invite", username="ben")
    for name in ("anna", "ben"):
        clara.post("/api/together/decline", username=name)
        assert clara.post("/api/together/accept", username=name).status_code == 404
    assert ben.people()["invitations"] == ["anna"]


def test_invitations_that_cross_connect_both(anna, ben):
    anna.post("/api/together/invite", username="ben")
    ben.post("/api/together/invite", username="anna")
    assert (anna.partners(), ben.partners()) == (["ben"], ["anna"])
    assert anna.people()["invited"] == ben.people()["invited"] == []


def test_invitations_at_the_same_moment_connect_both(app, http):
    for n in range(10):
        one, other = Player(http, f"one{n}"), Player(http, f"other{n}")
        replies = together(
            lambda a=one, b=other: a.post("/api/together/invite", username=b.name),
            lambda a=one, b=other: b.post("/api/together/invite", username=a.name),
        )
        assert [r.status_code for r in replies] == [200, 200]
        assert (one.partners(), other.partners()) == ([other.name], [one.name])
    assert sql(app, "SELECT count(*) AS n FROM pairs") == [{"n": 10}]


def test_nobody_invites_themselves_or_somebody_unknown(anna):
    assert anna.post("/api/together/invite", username="anna").status_code == 422
    assert anna.post("/api/together/invite", username="nobody").status_code == 404
    for bad in ("", "x" * 200, "a\0b", "\ud800", None, 7):
        # Written by hand, because the client itself refuses to send half a character.
        content = json.dumps({"username": bad})
        reply = anna.client.post("/api/together/invite", content=content, headers=anna.headers)
        assert reply.status_code == 422


def test_there_is_one_connection_between_two_people(app, pair):
    anna, ben = pair
    for person, other, how in ((anna, ben, "invite"), (ben, anna, "invite"), (ben, anna, "accept")):
        assert person.post(f"/api/together/{how}", username=other.name).status_code == 200, "already done"
    assert (anna.partners(), ben.partners()) == (["ben"], ["anna"])
    with pytest.raises(psycopg.errors.UniqueViolation):
        sql(
            app,
            """INSERT INTO pairs (id, pack, inviter, invitee, connected_at)
               SELECT %s, pack, invitee, inviter, connected_at FROM pairs""",
            uuid.uuid4(),
        )


def test_repeated_acceptance_makes_one_connection(app, http):
    for n in range(8):
        one, other = Player(http, f"one{n}"), Player(http, f"other{n}")
        one.post("/api/together/invite", username=other.name)
        replies = together(*[lambda a=one, b=other: b.post("/api/together/accept", username=a.name)] * 4)
        assert {r.status_code for r in replies} == {200}
        assert other.partners() == [one.name]


def befriend(app, person, amount):
    """Connects somebody with people who have nothing else to do with the test."""
    for n in range(amount):
        name = f"{person.name}-friend-{n}"
        sql(app, "INSERT INTO users (username) VALUES (%s)", name)
        sql(
            app,
            """INSERT INTO pairs (id, pack, inviter, invitee, connected_at)
               SELECT %s, 'sv', a.id, b.id, %s FROM users a, users b
               WHERE a.username = %s AND b.username = %s""",
            uuid.uuid4(), NOW, person.name, name,
        )  # fmt: skip


def test_ten_connections_are_the_limit(app, anna, ben, clara):
    befriend(app, anna, 9)
    clara.post("/api/together/invite", username="anna")
    anna.post("/api/together/invite", username="ben")
    assert ben.post("/api/together/accept", username="anna").status_code == 200, "the tenth"
    assert len(anna.partners()) == 10
    assert anna.people() | {"connected": []} == NOBODY, "no invitation is left that nobody could accept"
    assert anna.post("/api/together/accept", username="clara").status_code == 404
    assert anna.post("/api/together/invite", username="clara").status_code == 409
    assert clara.people()["invited"] == []
    assert "anna" not in clara.people()["people"]
    full = clara.post("/api/together/invite", username="anna")
    unknown = clara.post("/api/together/invite", username="nobody")
    assert (full.status_code, full.json()) == (404, unknown.json())
    anna.post(f"{anna.path(ben)}/end")
    assert clara.post("/api/together/invite", username="anna").status_code == 200


def test_the_limit_holds_at_the_same_moment(app, http, anna):
    befriend(app, anna, 8)
    others = [Player(http, f"other{n}") for n in range(5)]
    for other in others:
        other.post("/api/together/invite", username="anna")
    replies = together(*[lambda o=o: anna.post("/api/together/accept", username=o.name) for o in others])
    assert sorted(r.status_code for r in replies) == [200, 200, 404, 404, 404]
    assert len(anna.partners()) == 10


def test_either_side_can_end_it_and_everything_is_gone(app, ready):
    anna, ben = ready
    duel, path = anna.challenge(), anna.path()
    anna.play(app, duel)
    propose(anna, "Kochen")
    assert ben.post(f"{path}/end").json()["connected"] == []
    assert ben.post(f"{path}/end").status_code == 200, "twice is fine"
    for person in ready:
        assert person.partners() == []
        assert person.get(path).status_code == 404
        assert person.post(f"{path}/stake", text="x").status_code == 404
        assert person.post(f"{path}/duels", kind="words").status_code == 404
        assert person.duel(duel).status_code == 404
        assert person.reply(duel, 0, "x").status_code == 404
    connect(ben, anna)
    page = anna.page()
    assert (page["duels"]["words"]["open"], page["week"]["stake"], page["finished"]) == (None, None, [])
    for table in ("duels", "duel_players", "duel_answers", "stakes"):
        assert sql(app, f"SELECT * FROM {table}") == []  # noqa: S608


def waits(what, name, more=0):
    return {"what": what, "name": name, "more": more}


def test_the_home_page_says_what_is_waiting(app, anna, ben):
    for person in (anna, ben):
        knows(app, person, WORDS[:6])
    assert anna.waiting() is None
    anna.post("/api/together/invite", username="ben")
    assert (anna.waiting(), ben.waiting()) == (None, waits("invitation", "anna"))
    ben.post("/api/together/accept", username="anna")
    assert (anna.waiting(), ben.waiting()) == (None, None)
    propose(anna, "Kochen")
    assert (anna.waiting(), ben.waiting()) == (None, waits("stake", "anna"))
    duel = anna.challenge()
    assert anna.waiting() == waits("unfinished", "ben")
    assert ben.waiting() == waits("challenge", "anna", more=1)
    ben.play(app, duel)
    assert ben.waiting() == waits("stake", "anna")
    at(app, NOW + WEEK)
    assert (anna.waiting(), ben.waiting()) == (None, None)


def test_several_people_can_be_waiting(app, ready, clara, http):
    anna, ben = ready
    knows(app, clara, WORDS[:6])
    connect(clara, ben)
    propose(anna, "Kochen")
    clara.challenge()
    Player(http, "dora").post("/api/together/invite", username="ben")
    assert ben.waiting() == waits("invitation", "dora", more=2)
    assert {c["name"]: c["waiting"] for c in ben.people()["connected"]} == {
        "anna": "stake", "clara": "challenge",
    }  # fmt: skip
    ben.post("/api/together/decline", username="dora")
    assert ben.waiting() == waits("challenge", "clara", more=1)


def test_a_spoken_duel_is_only_announced_if_it_can_be_played(app, ready):
    anna, ben = ready
    anna.challenge("voice")
    assert ben.waiting() == waits("challenge", "anna")
    app.state.assessor = None
    assert ben.waiting() is None


# --- three people ------------------------------------------------------------------------------


@pytest.fixture
def family(app, ready, clara):
    """Ben is connected with Anna and with Clara. These two are not connected with each other."""
    anna, ben = ready
    knows(app, clara, WORDS[3:9])
    knows(app, ben, WORDS[6:9])
    connect(clara, ben)
    return anna, ben, clara


def test_duels_belong_to_one_pair(app, family):
    anna, ben, clara = family
    with_anna, with_clara = ben.challenge(other=anna), ben.challenge(other=clara)
    assert with_anna != with_clara, "one open duel for each pair"
    assert {t["item_id"] for t in stored_tasks(app, with_anna)} == set(WORDS[:6])
    assert {t["item_id"] for t in stored_tasks(app, with_clara)} == set(WORDS[3:9])
    for stranger, duel in ((clara, with_anna), (anna, with_clara)):
        for reply in (stranger.duel(duel), stranger.reply(duel, 0, "x")):
            assert reply.status_code == 404
    for person in (ben, anna):
        person.play(app, with_anna, right=6 if person is ben else 0)
    assert ben.page(anna)["week"] | {"stake": None} == {"mine": 1, "theirs": 0, "stake": None}
    assert ben.page(clara)["week"] == {"mine": 0, "theirs": 0, "stake": None}
    assert ben.page(clara)["finished"] == []
    assert clara.page()["week"]["theirs"] == 0
    assert ben.page(clara)["duels"]["words"]["open"]["id"] == with_clara
    assert ben.duel(with_clara).json()["partner"] == "clara"


def test_recent_words_are_counted_for_each_pair(app, family):
    anna, ben, clara = family
    sql(app, "UPDATE item_state SET ever_correct = (item_id IN ('ost', 'skruv'))")
    used = ben.duel(ben.challenge("voice", clara)).json()["word"]
    words = set()
    for _ in range(20):
        duel = ben.challenge("voice", anna)
        words.add(ben.duel(duel).json()["word"])
        sql(app, "DELETE FROM duels WHERE id = %s", duel)
    assert used in words, "anna and ben have not had it yet"


def test_goals_belong_to_one_pair(app, family):
    anna, ben, clara = family
    for person, days in ((anna, 1), (ben, 2), (clara, 3)):
        for n in range(days):
            answered(app, person, TODAY + timedelta(days=n), ["g08"] * 10, kind="grammar")

    def days(person, other):
        part = person.page(other)["goal"]["days"]
        return part["mine"], part["theirs"], part["total"]

    assert (days(ben, anna), days(ben, clara)) == ((2, 1, 3), (2, 3, 5))
    assert (days(anna, ben), days(clara, ben)) == ((1, 2, 3), (3, 2, 5))


def test_stakes_belong_to_one_pair(family):
    anna, ben, clara = family
    propose(anna, "Kochen")
    propose(clara, "Kino")
    assert (stake(ben, anna), stake(ben, clara)) == (("Kochen", "partner", False), ("Kino", "partner", False))
    proposal = ben.page(anna)["week"]["stake"]["proposal"]
    assert agree(ben, proposal, clara).status_code == 409, "agreed to the stake of another pair"
    assert agree(ben, other=anna).status_code == 200
    assert (stake(anna), stake(clara)) == (("Kochen", "me", True), ("Kino", "me", False))


def test_nobody_learns_who_else_somebody_is_connected_with(app, family):
    anna, ben, clara = family
    ben.challenge(other=clara)
    propose(ben, "Kino", clara)
    duel = ben.challenge(other=anna)
    seen = [anna.people()["connected"], anna.page(), anna.duel(duel).json(), anna.waiting()]
    assert "clara" not in json.dumps(seen)
    assert "Kino" not in json.dumps(seen)
    assert anna.people()["people"] == ["clara"], "only that she exists, like everybody who opened LaLab"
    theirs = clara.path()
    attempts = [
        anna.get(theirs),
        anna.post(f"{theirs}/stake", text="x"),
        anna.post(f"{theirs}/stake/agree", proposal=clara.page()["week"]["stake"]["proposal"]),
        anna.post(f"{theirs}/duels", kind="words"),
    ]
    unknown = anna.get(f"/api/together/pairs/{uuid.uuid4()}")
    assert {(a.status_code, a.text) for a in attempts} == {(404, unknown.text)}
    assert anna.post(f"{theirs}/end").status_code == 200
    assert clara.partners() == ["ben"], "nobody ends the connection of others"


def test_ending_one_connection_leaves_the_other_alone(app, family):
    anna, ben, clara = family
    with_anna, with_clara = ben.challenge(other=anna), ben.challenge(other=clara)
    clara.play(app, with_clara)
    propose(clara, "Kino")
    before = clara.page()
    anna.post(f"{anna.path()}/end")
    assert ben.partners() == ["clara"]
    assert (ben.duel(with_anna).status_code, ben.duel(with_clara).status_code) == (404, 200)
    assert clara.page() == before


# --- word duels: what is asked -----------------------------------------------------------------


def test_five_words_in_common_are_enough_and_four_are_not(app, pair):
    anna, ben = pair
    knows(app, anna, WORDS[:8])
    knows(app, ben, WORDS[4:12])
    for person in pair:
        assert person.page()["duels"]["words"] == {"open": None, "missing_words": 1}
        assert person.try_to_challenge().status_code == 409
    knows(app, ben, WORDS[:1])
    assert anna.page()["duels"]["words"]["missing_words"] == 0
    tasks = stored_tasks(app, anna.challenge())
    assert sorted(t["item_id"] for t in tasks) == sorted([WORDS[0], *WORDS[4:8]])


def test_words_that_were_never_right_do_not_count(app, pair):
    anna, ben = pair
    knows(app, anna, WORDS[:5])
    knows(app, ben, WORDS[:4])
    knows(app, ben, WORDS[4:5], skills=("read", "hear", "write"), correct=False)
    assert anna.page()["duels"]["words"]["missing_words"] == 1


def test_words_the_pack_no_longer_has_do_not_count(app, pair):
    for person in pair:
        knows(app, person, [*WORDS[:4], "gone"])
    assert pair[0].page()["duels"]["words"]["missing_words"] == 1


def test_at_most_ten_tasks_each_about_another_word(app, pair):
    for person in pair:
        knows(app, person, WORDS, skills=("read", "write"))
    tasks = stored_tasks(app, pair[0].challenge())
    assert len(tasks) == len({t["item_id"] for t in tasks}) == 10
    kinds = [t["type"] for t in tasks]
    assert {kinds.count(t) for t in ("read_meaning", "write_word", "hear_meaning")} == {3, 4}


def test_without_sound_nothing_has_to_be_heard(app, ready):
    app.state.voices = VoiceLibrary(app.state.db, app.state.pack, None)
    assert {t["type"] for t in stored_tasks(app, ready[0].challenge())} == {"read_meaning", "write_word"}


def test_a_quiet_duel_has_nothing_to_hear(app, ready):
    anna, ben = ready
    quiet = anna.challenge(quiet=True)
    assert {t["type"] for t in stored_tasks(app, quiet)} == {"read_meaning", "write_word"}
    assert ben.duel(quiet).json()["aloud"] is False
    assert ben.challenge() == quiet, "the open one is meant, and stays as it is"
    anna.play(app, quiet)
    ben.play(app, quiet)
    for kind in ("words", "voice"):
        assert ben.duel(anna.challenge(kind)).json()["aloud"] is True


def test_reported_exercises_are_not_asked(app, ready):
    anna, ben = ready
    for skill in ("read", "hear"):
        for word in WORDS[:6]:
            anna.post("/api/reports", kind="content", exercise_id=f"word:{word}:{skill}")
    assert {t["type"] for t in stored_tasks(app, anna.challenge())} == {"write_word"}
    for word in WORDS[:2]:
        anna.post("/api/reports", kind="content", exercise_id=f"word:{word}:write")
    assert anna.page()["duels"]["words"]["missing_words"] == 1
    for word in WORDS[:5]:
        anna.post("/api/reports", kind="content", exercise_id=f"word:{word}:say")
    assert anna.duel(anna.challenge("voice")).json()["word"] == f"ett {WORDS[5]}"


def test_both_get_the_same_in_the_same_order_without_the_answers(app, ready):
    anna, ben = ready
    duel = anna.challenge()
    mine, theirs = anna.duel(duel).json(), ben.duel(duel).json()
    assert mine["tasks"] == theirs["tasks"] == anna.duel(duel).json()["tasks"]
    assert set(mine["tasks"][0]) == {"id", "type", "kind", "skill", "prompt", "choices", "audio"}
    assert (mine["challenger"], theirs["challenger"]) == ("me", "partner")
    assert (mine["partner"], theirs["partner"]) == ("ben", "anna")


# --- word duels: playing -----------------------------------------------------------------------


def task_of(app, duel, number, **wanted):
    """Puts a certain task into a duel."""
    tasks = stored_tasks(app, duel)
    tasks[number] |= wanted
    sql(app, "UPDATE duels SET tasks = %s WHERE id = %s", Jsonb(tasks), duel)


def test_each_answer_shows_whether_it_was_right_and_the_solution(app, ready):
    anna, _ = ready
    duel = anna.challenge()
    task_of(app, duel, 0, type="write_word", accept=["en skruv"], errors={"skruv": "article_missing"})
    task_of(app, duel, 1, type="write_word", accept=["en lampa"], errors={})
    task_of(app, duel, 2, type="write_word", accept=["en stol"], errors={})
    wrong = anna.reply(duel, 0, "skruv").json()
    assert wrong == {
        "result": "known_error", "final": True, "message": None, "tag": "article_missing", "hint_index": 0,
        "solution": "en skruv", "rule": None,
    }  # fmt: skip
    typo = anna.reply(duel, 1, "en lanpa").json()
    assert (typo["result"], typo["hint_index"]) == ("typo", None)
    assert anna.reply(duel, 2, "en stol").json()["result"] == "correct"
    view = anna.duel(duel).json()
    assert (view["played"], view["size"], view["score"]) == (3, 6, 2), "a typo counts as right"


def test_one_try_per_task_and_one_task_after_the_other(app, ready):
    anna, _ = ready
    duel = anna.challenge()
    assert anna.reply(duel, 1, "x").status_code == 409
    assert anna.reply(duel, 0, "x").status_code == 200
    assert anna.reply(duel, 0, "y").status_code == 409
    assert anna.duel(duel).json()["played"] == 1
    for task in (-1, 10, 10**9, "x"):
        assert anna.reply(duel, task, "x").status_code == 422
    assert anna.reply(duel, 1, "x" * 501).status_code == 422
    assert anna.reply(duel, 1, "\0").status_code == 200


def test_an_answer_that_arrives_twice_counts_once(app, ready):
    anna, _ = ready
    duel, answer_id = anna.challenge(), uuid.uuid4()
    right = stored_tasks(app, duel)[0]["accept"][0]
    replies = together(*[lambda: anna.reply(duel, 0, right, answer_id)] * 6)
    assert {r.status_code for r in replies} == {200}
    assert all(r.json() == replies[0].json() for r in replies)
    assert anna.duel(duel).json()["played"] == 1
    assert anna.reply(duel, 1, "x", answer_id).status_code == 409, "the id of another answer"


def test_the_last_answer_can_be_sent_again(app, ready):
    anna, ben = ready
    duel, answer_id = anna.challenge(), uuid.uuid4()
    ben.play(app, duel)
    for n in range(5):
        anna.reply(duel, n, "x")
    first = anna.reply(duel, 5, "x", answer_id)
    again = anna.reply(duel, 5, "x", answer_id)
    assert (again.status_code, again.json()) == (200, first.json())
    assert anna.page()["week"]["theirs"] == 1


def test_different_answers_at_once_count_once(app, ready):
    anna, _ = ready
    duel = anna.challenge()
    replies = together(*[lambda: anna.reply(duel, 0, "x")] * 6)
    assert sorted(r.status_code for r in replies) == [200] + [409] * 5


def test_the_score_of_the_other_one_stays_secret_until_both_are_done(app, ready):
    anna, ben = ready
    duel = anna.challenge()
    ben.play(app, duel, right=4)

    def hidden(view):
        assert (view["status"], view["partner_done"], view["result"]) == ("open", True, None)
        assert "theirs" not in view
        return view["score"]

    page = anna.page()
    assert hidden(page["duels"]["words"]["open"]) is None
    assert page["week"] == {"mine": 0, "theirs": 0, "stake": None}
    assert page["finished"] == []
    assert hidden(anna.duel(duel).json()) is None
    for n in range(5):
        anna.reply(duel, n, "xyz")
    before_the_last = anna.duel(duel).json()
    assert hidden(before_the_last) == 0
    # Nothing else in there depends on how ben did.
    assert set(before_the_last) == {
        "id", "kind", "status", "challenger", "expires_at", "done", "played", "size", "score",
        "partner_done", "result", "word", "aloud", "tasks", "partner", "pair",
    }  # fmt: skip
    view = ben.duel(duel).json()
    assert (view["done"], view["score"], view["partner_done"], view["result"]) == (True, 4, False, None)
    anna.reply(duel, 5, "xyz")
    assert anna.duel(duel).json()["result"] == {"mine": 0, "theirs": 4, "winner": "partner"}
    assert ben.duel(duel).json()["result"] == {"mine": 4, "theirs": 0, "winner": "me"}


def test_how_far_the_other_one_is_stays_secret_too(app, ready):
    anna, ben = ready
    duel = anna.challenge()
    before = anna.duel(duel).json()
    ben.reply(duel, 0, stored_tasks(app, duel)[0]["accept"][0])
    assert anna.duel(duel).json() == before


@pytest.mark.parametrize(
    ("mine", "theirs", "winner", "week"),
    [(6, 5, "me", (1, 0)), (3, 4, "partner", (0, 1)), (4, 4, None, (0, 0))],
)
def test_most_right_answers_win_and_equal_is_a_draw(app, ready, mine, theirs, winner, week):
    anna, ben = ready
    duel = anna.challenge()
    anna.play(app, duel, right=mine)
    ben.play(app, duel, right=theirs)
    page = anna.page()
    assert page["finished"][0]["result"] == {"mine": mine, "theirs": theirs, "winner": winner}
    assert (page["week"]["mine"], page["week"]["theirs"]) == week
    assert page["duels"]["words"]["open"] is None
    assert anna.challenge() != duel


def test_both_finish_at_the_same_moment(app, ready):
    anna, ben = ready
    for _ in range(6):
        duel = anna.challenge()
        for person in ready:
            for n in range(5):
                person.reply(duel, n, "xyz")
        last = stored_tasks(app, duel)[5]["accept"][0]
        replies = together(
            lambda d=duel, text=last: anna.reply(d, 5, text), lambda d=duel: ben.reply(d, 5, "xyz")
        )
        assert [r.status_code for r in replies] == [200, 200]
        assert anna.duel(duel).json()["result"] == {"mine": 1, "theirs": 0, "winner": "me"}
    assert anna.page()["week"]["mine"] == 6


def test_a_duel_changes_nothing_about_what_comes_back_when(app, ready, ear):
    anna, ben = ready

    def learning():
        return [
            sql(app, f"SELECT t::text AS row FROM {t} t ORDER BY 1")  # noqa: S608
            for t in ("item_state", "answers", "sessions", "attempts", "study_time")
        ]

    me = anna.get("/api/me").json()
    before = learning()
    words, voice = anna.challenge(), anna.challenge("voice")
    ear.script = [PERFECT] * 6
    for person in ready:
        person.play(app, words, right=3)
        for _ in range(3):
            person.say(voice)
    assert anna.duel(words).json()["status"] == anna.duel(voice).json()["status"] == "finished"
    assert learning() == before
    after = anna.get("/api/me").json()
    assert (after["today"], after["done"]) == (me["today"], me["done"])


def test_only_one_open_duel_of_each_kind(app, ready):
    anna, ben = ready
    duel = anna.challenge()
    assert anna.challenge() == duel, "sent twice"
    assert ben.challenge() == duel, "both had the same idea"
    voice = ben.challenge("voice")
    assert voice != duel
    page = anna.page()["duels"]
    assert (page["words"]["open"]["id"], page["voice"]["open"]["id"]) == (duel, voice)


def test_two_challenges_at_once_are_one_duel(app, ready):
    anna, ben = ready
    path = anna.path()
    for _ in range(10):
        replies = together(*[lambda p=p: p.post(f"{path}/duels", kind="words") for p in (anna, ben) * 4])
        assert len({r.json()["id"] for r in replies}) == 1
        sql(app, "DELETE FROM duels")


def test_an_open_duel_expires_after_seven_days(app, ready):
    anna, ben = ready
    duel = anna.challenge()
    anna.play(app, duel)
    at(app, NOW + WEEK - timedelta(seconds=1))
    assert ben.duel(duel).json()["status"] == "open"
    assert ben.reply(duel, 0, "x").status_code == 200
    at(app, NOW + WEEK)
    assert ben.reply(duel, 1, "x").status_code == 409
    for person in ready:
        page = person.page()
        assert page["duels"]["words"]["open"] is None
        assert (page["week"]["mine"], page["week"]["theirs"]) == (0, 0)
        (last,) = page["finished"]
        assert (last["id"], last["status"], last["result"]) == (duel, "expired", None)
        assert person.waiting() is None
    again = ben.challenge()
    assert again != duel
    assert ben.duel(duel).json()["status"] == "expired"


def test_the_last_five_duels_are_shown(app, ready):
    anna, ben = ready
    ids = []
    for n in range(7):
        at(app, NOW + n * HOUR)
        ids.append(anna.challenge())
        anna.play(app, ids[-1])
        ben.play(app, ids[-1])
    assert [d["id"] for d in anna.page()["finished"]] == ids[:1:-1]


def test_strangers_learn_nothing_about_a_duel(app, http, ready, clara):
    anna, ben = ready
    words, voice = anna.challenge(), anna.challenge("voice")
    dora = Player(http, "dora")
    connect(clara, dora)
    unknown = clara.duel(uuid.uuid4())
    for duel in (words, voice):
        for reply in (
            clara.duel(duel), clara.reply(duel, 0, "x"), clara.stop(duel), clara.say(duel)
        ):  # fmt: skip
            assert (reply.status_code, reply.json()) == (404, unknown.json())
    page = clara.page()
    assert page["duels"]["words"]["open"] is None
    assert page["finished"] == []
    assert "anna" not in str(page) and "ben" not in str(page)


def test_answer_ids_of_others_mean_nothing(app, ready):
    anna, ben = ready
    duel, answer_id = anna.challenge(), uuid.uuid4()
    right = stored_tasks(app, duel)[0]["accept"][0]
    assert anna.reply(duel, 0, right, answer_id).json()["result"] == "correct"
    assert ben.reply(duel, 0, "xyz", answer_id).json()["result"] == "wrong"


def test_duels_survive_a_new_version_of_the_pack(app, ready):
    anna, ben = ready
    words, voice = anna.challenge(), anna.challenge("voice")
    app.state.pack.words.clear()
    anna.play(app, words)
    assert anna.duel(words).json()["score"] == 6
    assert anna.duel(voice).json()["word"]
    assert anna.say(voice).json()["verdict"] == "unavailable"


# --- pronunciation duels -----------------------------------------------------------------------


@pytest.fixture
def voice(app, pair):
    """A duel about "ett hus", the only word they share."""
    anna, ben = pair
    knows(app, anna, ["hus", "bok"])
    knows(app, ben, ["hus", "kniv"])
    return anna.challenge("voice")


def points(value):
    return scores(95, 95, 95, accuracy=value)


def test_one_word_for_both(anna, ben, voice):
    view = anna.duel(voice).json()
    assert (view["word"], view["meaning"], view["audio"]) == ("ett hus", "Haus", "voice/word/hus?voice=0")
    assert (view["played"], view["size"], view["score"]) == (0, 3, None)
    assert anna.get(f"/api/{view['audio']}").content == b"ett hus|one|False"
    assert ben.duel(voice).json()["word"] == "ett hus"


def test_no_word_in_common_means_no_duel(app, pair):
    anna, ben = pair
    knows(app, anna, WORDS[:3])
    knows(app, ben, WORDS[3:6])
    assert anna.page()["duels"]["voice"] == {"open": None, "missing_words": 1}
    assert anna.try_to_challenge("voice").status_code == 409


def test_without_a_service_it_is_not_offered(app, ready, ear):
    anna, _ = ready
    app.state.assessor = None
    assert anna.page()["duels"]["voice"] is None
    assert anna.try_to_challenge("voice").status_code == 409


def test_who_is_never_recorded_has_no_spoken_duels(app, ready, ear):
    anna, ben = ready
    duel = anna.challenge("voice")
    ben.headers = ben.headers | {"X-authentik-groups": "family|lalab-ohne-aufnahme"}
    assert ben.waiting() is None
    assert ben.say(duel).status_code == 403
    assert ear.references == []
    for person in ready:
        assert person.page()["duels"]["voice"] is None, "the other one could never finish it"
        assert person.try_to_challenge("voice").status_code == 409
        assert person.page()["duels"]["words"]["missing_words"] == 0
    del ben.headers["X-authentik-groups"]
    ben.waiting()
    assert anna.page()["duels"]["voice"]["open"]["id"] == duel


def test_the_best_of_three_tries_counts(anna, ben, ear, voice):
    ear.script = [WEAK_U, points(95), points(80), points(85)]
    first = anna.say(voice).json()
    assert (first["verdict"], first["score"], first["final"]) == ("deviates", 90, False)
    assert first["tip"]["text"] == "Lippen nach vorn."
    assert first["words"][1]["sounds"][1] == {"letters": "u", "mark": "weak"}
    assert anna.say(voice).json()["final"] is False
    assert (anna.duel(voice).json()["played"], anna.duel(voice).json()["score"]) == (2, 95)
    assert anna.say(voice).json()["final"] is True
    assert anna.duel(voice).json()["score"] == 95
    assert anna.say(voice).status_code == 409
    ben.say(voice)
    assert ben.stop(voice).json()["result"] == {"mine": 85, "theirs": 95, "winner": "partner"}
    assert ear.references == [("ett hus", "sv-SE")] * 4


@pytest.mark.parametrize(
    ("mine", "theirs", "winner"),
    [(90, 87, "me"), (87, 90, "partner"), (90, 88, None), (89.6, 87.4, "me"), (90.4, 87.6, None)],
)
def test_less_than_three_points_is_a_draw(anna, ben, ear, voice, mine, theirs, winner):
    # What counts is what is shown, so 89.6 and 87.4 are 90 and 87.
    ear.script = [points(mine), points(theirs)]
    for person in (anna, ben):
        person.say(voice)
        assert person.stop(voice).status_code == 200
    assert anna.duel(voice).json()["result"] == {
        "mine": round(mine), "theirs": round(theirs), "winner": winner,
    }  # fmt: skip


def test_the_best_score_of_the_other_one_stays_secret(anna, ben, ear, voice):
    ear.script = [points(77)] * 3 + [points(66)]
    for _ in range(3):
        ben.say(voice)
    assert anna.duel(voice).json()["partner_done"] is True

    def numbers(value):
        if isinstance(value, dict | list):
            inner = value.values() if isinstance(value, dict) else value
            return {n for v in inner for n in numbers(v)}
        return {value} if isinstance(value, int | float) else set()

    for seen in (anna.duel(voice).json(), anna.page(), anna.people(), anna.say(voice).json()):
        assert 77 not in numbers(seen)
    assert ben.duel(voice).json()["partner_done"] is False


@pytest.mark.parametrize(
    ("audio", "script", "verdict"),
    [
        (tone(0), [], "no_speech"),
        (b"noise", [], "no_speech"),
        (None, [SpeechUnavailable("x")], "unavailable"),
    ],
)
def test_silence_and_failures_are_not_a_try(anna, ear, voice, audio, script, verdict):
    for _ in range(4):
        ear.script = list(script)
        reply = anna.say(voice, audio).json()
        assert (reply["verdict"], reply["final"]) == (verdict, False)
    assert anna.duel(voice).json()["played"] == 0


def test_another_word_is_a_try_without_points(anna, ear, voice):
    ear.script = [OTHER_WORD]
    assert anna.say(voice).json()["verdict"] == "not_recognised"
    view = anna.duel(voice).json()
    assert (view["played"], view["score"]) == (1, 0)


def test_somebody_may_stop_early_but_not_before_the_first_try(anna, ben, ear, voice):
    assert anna.stop(voice).status_code == 409
    ear.script = [points(80)]
    anna.say(voice)
    view = anna.stop(voice).json()
    assert (view["done"], view["score"], view["played"]) == (True, 80, 1)
    assert anna.stop(voice).json() == view, "twice is fine"
    assert anna.say(voice).status_code == 409
    assert ear.script == []


def test_the_same_recording_twice_counts_once(anna, ear, voice):
    ear.script, answer_id = [points(80)], uuid.uuid4()
    first = anna.say(voice, answer_id=answer_id).json()
    assert anna.say(voice, answer_id=answer_id).json() == first
    assert anna.duel(voice).json()["played"] == 1


def test_the_same_recording_twice_at_once_counts_once(anna, ear, voice):
    ear.script, answer_id = [points(80)] * 6, uuid.uuid4()
    replies = together(*[lambda: anna.say(voice, answer_id=answer_id)] * 6)
    assert {r.status_code for r in replies} == {200}
    assert all(r.json() == replies[0].json() for r in replies)
    assert anna.duel(voice).json()["played"] == 1


def test_many_recordings_at_once_are_three_tries_at_most(anna, ear, voice):
    ear.script = [points(80)] * 8
    replies = together(*[lambda: anna.say(voice)] * 6)
    assert sorted(r.status_code for r in replies) == [200] * 3 + [409] * 3
    assert anna.duel(voice).json()["played"] == 3


def test_nothing_is_locked_while_the_service_is_thinking(app, settings, anna, ben, voice):
    seen = []

    class Slow:
        def assess(self, *_):
            with psycopg.connect(settings.database_url.get_secret_value()) as conn:
                conn.execute("SELECT * FROM duels, pairs, users FOR UPDATE NOWAIT")
            stats = app.state.db._pool.get_stats()
            seen.append(stats["pool_size"] - stats["pool_available"])
            return PERFECT

    app.state.assessor = Slow()
    assert anna.say(voice).json()["verdict"] == "pass"
    assert seen == [0], "no connection is in use"


def test_the_connection_ends_while_the_service_is_thinking(app, anna, ben, voice):
    class Slow:
        def assess(self, *_):
            ben.post(f"{ben.path()}/end")
            return PERFECT

    app.state.assessor = Slow()
    assert anna.say(voice).status_code == 404
    assert sql(app, "SELECT * FROM speech_results") == []


def test_the_duel_expires_while_the_service_is_thinking(app, anna, voice):
    class Slow:
        def assess(self, *_):
            at(app, NOW + WEEK)
            return PERFECT

    app.state.assessor = Slow()
    assert anna.say(voice).status_code == 409
    assert anna.duel(voice).json()["played"] == 0


def test_sounds_that_are_switched_off_stay_off(app, anna, ear, voice):
    for n in range(10):
        sql(
            app,
            """INSERT INTO speech_results (id, user_id, pack, item, verdict, feature, disputed, created_at)
               SELECT %s, id, 'sv', 'word:hus', 'deviates', 'long_u', %s, %s FROM users LIMIT 1""",
            uuid.uuid4(), n < 3, NOW,
        )  # fmt: skip
    ear.script = [WEAK_U]
    reply = anna.say(voice).json()
    assert (reply["verdict"], reply["words"][1]["sounds"][1]["mark"]) == ("pass", "unclear")


def test_a_verdict_can_be_disputed(anna, ben, ear, voice):
    ear.script = [WEAK_U]
    result = anna.say(voice).json()["id"]
    assert ben.post(f"/api/speech-results/{result}/dispute").status_code == 404
    assert anna.post(f"/api/speech-results/{result}/dispute").status_code == 204


def test_the_two_kinds_are_not_mixed_up(anna, ear, app, ready):
    words, voice = anna.challenge(), anna.challenge("voice")
    assert anna.reply(voice, 0, "x").status_code == 422
    assert anna.say(words).status_code == 422
    assert anna.stop(words).status_code == 422
    assert anna.try_to_challenge("other").status_code == 422
    assert ear.references == []


def voice_words(app, ready, ear, rounds):
    anna, ben = ready
    words = []
    for n in range(rounds):
        at(app, NOW + n * HOUR)
        duel = anna.challenge("voice")
        words.append(anna.duel(duel).json()["word"])
        sql(app, "UPDATE duels SET status = 'expired' WHERE id = %s", duel)
    return words


def test_the_last_five_words_are_not_asked_again(app, ready, ear):
    for person in ready:
        knows(app, person, WORDS[6:8])
    words = voice_words(app, ready, ear, 16)
    for n in range(len(words)):
        assert words[n] not in words[max(0, n - 5) : n]


def test_with_few_words_the_one_used_longest_ago_comes_back(app, pair, ear):
    for person in pair:
        knows(app, person, WORDS[:3])
    words = voice_words(app, pair, ear, 9)
    assert len(set(words[:3])) == 3
    assert words[:3] * 3 == words


def test_a_large_recording_is_taken_but_not_a_huge_one(anna, voice):
    assert anna.say(voice, b"x" * 200_000).json()["verdict"] == "no_speech"
    assert anna.say(voice, b"x" * 5_000_000).status_code == 413


# --- the weekly goal ---------------------------------------------------------------------------


def goal(person):
    return person.page()["goal"]


def test_ten_answers_make_a_learning_day(app, pair):
    anna, ben = pair
    answered(app, anna, TODAY, WORDS[:9])
    answered(app, ben, TODAY, WORDS[:10], outcome="wrong")
    answered(app, ben, TODAY + timedelta(days=1), ["g08"] * 10, kind="grammar")
    assert goal(anna)["days"] == {"mine": 0, "theirs": 2, "total": 2, "goal": 8, "most": 5}
    assert goal(ben)["days"] == {"mine": 2, "theirs": 0, "total": 2, "goal": 8, "most": 5}


def test_one_person_contributes_five_days_at_most(app, pair):
    anna, ben = pair
    for n in range(7):
        answered(app, anna, TODAY + timedelta(days=n), WORDS[:10])
    assert goal(anna)["days"]["mine"] == 5
    assert goal(anna)["share"] == 5 / 16


def test_only_this_week_counts(app, pair):
    anna, _ = pair
    for day in (YESTERDAY, TODAY + WEEK):
        answered(app, anna, day, WORDS[:10])
    knows(app, anna, WORDS[:10], since=date(2026, 12, 1))
    assert goal(anna)["share"] == 0
    answered(app, anna, TODAY + timedelta(days=6), WORDS[:10])
    assert (goal(anna)["days"]["mine"], goal(anna)["words"]["mine"]) == (1, 10)
    at(app, NOW + WEEK)
    assert (goal(anna)["days"]["mine"], goal(anna)["words"]["mine"]) == (1, 10), "the next week"


def test_a_word_sticks_if_it_is_right_on_a_later_day(app, pair):
    anna, ben = pair
    knows(app, anna, ["hus", "bok"], since=TODAY)
    knows(app, anna, ["kniv", "ost"], since=YESTERDAY)
    knows(app, anna, ["kniv"], skills=("write",), since=TODAY)  # one more skill makes no new word
    answered(app, anna, TODAY, ["hus", "kniv", "kniv"])
    answered(app, anna, TODAY, ["ost"], outcome="corrected")
    answered(app, anna, TODAY, ["ost"], outcome="wrong")
    answered(app, anna, TODAY, ["ost"], kind="grammar")
    assert goal(anna)["words"] == {"mine": 1, "theirs": 0, "total": 1, "goal": 30, "most": 20}
    answered(app, anna, TODAY + timedelta(days=1), ["hus"])
    assert goal(ben)["words"]["theirs"] == 2


def test_one_person_contributes_twenty_words_at_most(app, pair):
    anna, ben = pair
    for person, amount in ((anna, 21), (ben, 9)):
        words = [f"w{n}" for n in range(amount)]
        knows(app, person, words)
        answered(app, person, TODAY, words)
    assert goal(anna)["words"] == {"mine": 20, "theirs": 9, "total": 29, "goal": 30, "most": 20}


def test_the_week_begins_on_monday_at_four(app, pair):
    anna, _ = pair
    answered(app, anna, YESTERDAY, WORDS[:10])
    at(app, datetime(2027, 1, 11, 2, 59, 59, tzinfo=UTC))
    assert goal(anna)["days"]["mine"] == 1
    at(app, datetime(2027, 1, 11, 3, 0, tzinfo=UTC))
    assert goal(anna)["days"]["mine"] == 0


# --- the stake ---------------------------------------------------------------------------------


def propose(person, text, other=None):
    return person.post(f"{person.path(other)}/stake", text=text)


def agree(person, proposal=None, other=None):
    proposal = proposal or person.page(other)["week"]["stake"]["proposal"]
    return person.post(f"{person.path(other)}/stake/agree", proposal=proposal)


def stake(person, other=None):
    found = person.page(other)["week"]["stake"]
    return found and (found["text"], found["by"], found["agreed"])


def test_one_proposes_and_the_other_agrees(pair):
    anna, ben = pair
    assert stake(anna) is None
    assert propose(anna, " Wer am  Sonntag kocht ").status_code == 200
    assert stake(anna) == ("Wer am Sonntag kocht", "me", False)
    assert stake(ben) == ("Wer am Sonntag kocht", "partner", False)
    assert agree(anna).status_code == 409, "not to oneself"
    assert agree(ben).status_code == 200
    assert agree(ben).status_code == 200, "twice is fine"
    assert stake(anna) == ("Wer am Sonntag kocht", "me", True)
    for person in pair:
        assert propose(person, "Doch lieber Eis").status_code == 409, "fixed for this week"
    assert stake(ben) == ("Wer am Sonntag kocht", "partner", True)


def test_a_changed_text_needs_agreement_again(pair):
    anna, ben = pair
    propose(anna, "Kochen")
    seen = ben.page()["week"]["stake"]["proposal"]
    propose(anna, "Kochen") and propose(anna, "Kochen")
    assert ben.page()["week"]["stake"]["proposal"] == seen, "the same text sent twice is no change"
    propose(anna, "Einen Monat lang kochen")
    assert agree(ben, seen).status_code == 409, "ben has not read that"
    assert propose(ben, "Kino").status_code == 200
    assert stake(anna) == ("Kino", "partner", False)
    assert agree(ben).status_code == 409
    assert agree(anna).status_code == 200


@pytest.mark.parametrize(
    ("text", "status"), [("x" * 80, 200), ("x" * 81, 422), ("", 422), (" \n\u200b", 422), ("x" * 600, 422)]
)
def test_the_length_of_a_stake_is_limited(pair, text, status):
    assert propose(pair[0], text).status_code == status


def test_a_stake_is_plain_text(pair):
    propose(pair[0], "<b>Eis</b>\0'; DROP TABLE stakes; --")
    assert stake(pair[1])[0] == "<b>Eis</b>'; DROP TABLE stakes; --"


def test_nobody_else_touches_a_stake(http, pair, clara):
    anna, ben = pair
    propose(anna, "Kochen")
    proposal = anna.page()["week"]["stake"]["proposal"]
    connect(clara, Player(http, "dora"))
    assert agree(clara, proposal).status_code == 409
    assert stake(clara) is None
    propose(clara, "Kino")
    assert stake(ben) == ("Kochen", "partner", False)


def duel_won_by(app, winner, loser):
    duel = winner.challenge()
    winner.play(app, duel)
    loser.play(app, duel, right=0)


def test_the_loser_of_the_week_owes_the_stake(app, ready):
    anna, ben = ready
    propose(anna, "Kochen")
    agree(ben)
    duel_won_by(app, anna, ben)
    duel_won_by(app, anna, ben)
    duel_won_by(app, ben, anna)
    page = anna.page()
    assert (page["week"]["mine"], page["week"]["theirs"], page["last_week"]) == (2, 1, None)
    at(app, NOW + WEEK)
    assert anna.page()["week"] == {"mine": 0, "theirs": 0, "stake": None}, "every week starts at zero"
    assert anna.page()["last_week"] == {"mine": 2, "theirs": 1, "stake": "Kochen", "owes": "partner"}
    assert ben.page()["last_week"] == {"mine": 1, "theirs": 2, "stake": "Kochen", "owes": "me"}
    at(app, NOW + 2 * WEEK)
    assert anna.page()["last_week"] is None


def test_after_a_draw_nobody_owes_anything(app, ready):
    anna, ben = ready
    propose(anna, "Kochen")
    agree(ben)
    at(app, NOW + WEEK)
    assert anna.page()["last_week"] == {"mine": 0, "theirs": 0, "stake": "Kochen", "owes": None}


def test_a_stake_without_agreement_lapses(app, ready):
    anna, ben = ready
    propose(anna, "Kochen")
    proposal = ben.page()["week"]["stake"]["proposal"]
    at(app, NOW + WEEK)
    assert anna.page()["last_week"] is None
    assert agree(ben, proposal).status_code == 409
    at(app, NOW)
    duel_won_by(app, anna, ben)
    at(app, NOW + WEEK)
    assert anna.page()["last_week"] == {"mine": 1, "theirs": 0, "stake": None, "owes": None}


@pytest.mark.parametrize(("hour", "minute", "counts_for_the_new_week"), [(2, 59, 0), (3, 0, 1)])
def test_a_duel_counts_in_the_week_in_which_it_was_finished(
    app, ready, hour, minute, counts_for_the_new_week
):
    anna, ben = ready
    at(app, NOW + timedelta(days=2))
    duel = anna.challenge()
    anna.play(app, duel)
    assert anna.page()["week"]["mine"] == 0
    # Decided in the night to Monday, just before or after four in the morning.
    at(app, datetime(2027, 1, 18, hour, minute, tzinfo=UTC))
    ben.play(app, duel, right=0)
    page = anna.page()
    assert (page["week"]["mine"], page["last_week"]) == (1, None)
    at(app, datetime(2027, 1, 18, 9, 0, tzinfo=UTC))
    assert anna.page()["week"]["mine"] == counts_for_the_new_week


def test_the_learning_day_decides_for_spoken_duels_too(app, anna, ben, ear, voice):
    ear.script = [points(60)] + [points(90)] * 3
    ben.say(voice)
    ben.stop(voice)
    at(app, datetime(2027, 1, 18, 2, 59, tzinfo=UTC))
    for _ in range(3):
        anna.say(voice)
    assert anna.page()["week"]["mine"] == 1
    at(app, datetime(2027, 1, 18, 9, 0, tzinfo=UTC))
    assert (anna.page()["week"]["mine"], anna.page()["last_week"]["mine"]) == (0, 1)


def tell_name(app, username, key, value):
    with app.state.db.transaction() as conn:
        conn.execute(
            """INSERT INTO about (user_id, pack, key, value, answered_at)
               SELECT id, 'sv', %s, %s, %s FROM users WHERE username = %s""",
            (key, value, NOW, username),
        )


def test_connected_people_see_the_name_and_nothing_else(app, http):
    anna, ben, clara = (Player(http, name) for name in ("anna", "ben", "clara"))
    tell_name(app, "ben", "name", "Benjamin")
    tell_name(app, "ben", "home", "Ystad")
    assert anna.people()["people"] == ["ben", "clara"], "not before both have agreed"
    anna.post("/api/together/invite", username="ben")
    assert anna.people()["invited"] == ["ben"]
    ben.post("/api/together/accept", username="anna")
    assert anna.partners() == ["Benjamin"]
    assert ben.partners() == ["anna"], "without an answer, the user name has to do"
    assert anna.page()["partner"] == "Benjamin"
    assert "Ystad" not in json.dumps([anna.people(), anna.page()])
    assert "Benjamin" not in json.dumps(clara.people())
