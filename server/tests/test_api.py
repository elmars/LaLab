import uuid
from datetime import timedelta

import pytest
from conftest import NOW, PROXY_SECRET
from fastapi.testclient import TestClient
from packs import base_pack, write_pack
from psycopg.types.json import Jsonb

from lalab.app import create_app
from lalab.session import Step, grammar_exercise


def headers(user="anna", secret=PROXY_SECRET):
    return {"X-authentik-username": user, "X-LaLab-Proxy-Secret": secret}


class Person:
    def __init__(self, client, name):
        self.client, self.headers = client, headers(name)

    def get(self, path):
        return self.client.get(path, headers=self.headers)

    def post(self, path, **body):
        return self.client.post(path, json=body, headers=self.headers)

    def session(self, **body):
        response = self.post("/api/session", **body)
        assert response.status_code == 200, response.text
        return response.json()

    def answer(self, session, step, text, answer_id=None, **extra):
        return self.post(
            "/api/answers", answer_id=str(answer_id or uuid.uuid4()), session_id=session["id"],
            step=step, answer=text, **extra,
        )  # fmt: skip


@pytest.fixture
def app(settings):
    app = create_app(settings)
    app.state.now = lambda: NOW
    return app


@pytest.fixture
def http(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def anna(http):
    return Person(http, "anna")


@pytest.fixture
def ben(http):
    return Person(http, "ben")


def step_of(session, exercise_id):
    return next(i for i, s in enumerate(session["steps"]) if s.get("exercise", {}).get("id") == exercise_id)


API = [("GET", "/api/me"), ("GET", "/api/progress"), ("POST", "/api/session"), ("POST", "/api/answers"),
       ("POST", "/api/reports"), ("GET", "/api/audio/{name}"), ("POST", "/api/time"),
       ("GET", "/api/practice"), ("GET", "/api/voice/{kind}/{item_id}"),
       ("GET", "/api/about"), ("PUT", "/api/about/{key}"), ("DELETE", "/api/about/{key}"),
       ("POST", "/api/speech/{kind}/{item_id}"), ("POST", "/api/answers/spoken"),
       ("POST", "/api/speech-results/{result_id}/dispute"),
       ("GET", "/api/together"), ("POST", "/api/together/invite"), ("POST", "/api/together/accept"),
       ("POST", "/api/together/decline"), ("GET", "/api/together/pairs/{pair_id}"),
       ("POST", "/api/together/pairs/{pair_id}/end"), ("POST", "/api/together/pairs/{pair_id}/stake"),
       ("POST", "/api/together/pairs/{pair_id}/stake/agree"),
       ("POST", "/api/together/pairs/{pair_id}/duels"), ("GET", "/api/together/duels/{duel_id}"),
       ("POST", "/api/together/duels/{duel_id}/answers"), ("POST", "/api/together/duels/{duel_id}/stop"),
       ("POST", "/api/together/say/{duel_id}")]  # fmt: skip
BAD_HEADERS = [
    {},
    {"X-authentik-username": "anna"},
    {"X-LaLab-Proxy-Secret": PROXY_SECRET},
    headers(secret="wrong-wrong-wrong"),
    headers(user=" "),
    headers(user="x" * 200),
]


@pytest.mark.parametrize(("method", "path"), API)
@pytest.mark.parametrize("bad", BAD_HEADERS)
def test_everything_needs_sign_in(http, method, path, bad):
    assert http.request(method, path, headers=bad, json={}).status_code == 401


def test_every_api_route_is_covered_by_the_sign_in_test(app):
    paths = app.openapi()["paths"]
    found = {(m.upper(), p) for p, methods in paths.items() for m in methods if p.startswith("/api")}
    assert found == set(API)


def test_requests_from_other_sites_are_refused(http):
    response = http.post("/api/session", json={}, headers=headers() | {"Sec-Fetch-Site": "cross-site"})
    assert response.status_code == 403


def test_me(anna):
    assert anna.get("/api/me").json() == {
        "username": "anna", "language": "Schwedisch", "locale": "sv-SE", "distinct_letters": "åäö",
        "speaking": False, "listening": False, "done": False, "name": "anna", "together": {"waiting": None},
        "today": {"seconds": 0, "answers": 0, "solved": 0, "new_words": 0},
    }  # fmt: skip


def test_session_does_not_give_answers_away(anna):
    session = anna.session()
    assert [s["type"] for s in session["steps"]][:2] == ["intro", "intro"]
    assert session["steps"][0]["word"]["text"] == "ett hus"
    exercise = session["steps"][step_of(session, "word:hus:read")]["exercise"]
    assert set(exercise) == {"id", "type", "kind", "skill", "prompt", "choices", "audio"}
    assert "Haus" not in str(exercise)


def test_sentences_written_by_an_ai_are_marked(settings, pack_path):
    data = base_pack()
    data["sentences"][0] |= {"source": "ai", "checked_by": "somebody"}
    write_pack(pack_path, data)
    with TestClient(create_app(settings)) as client:
        example = Person(client, "anna").session()["steps"][0]["word"]["example"]
    assert example == {
        "text": "Jag köper inte huset.", "translation": "Ich kaufe das Haus nicht.", "ai": True,
    }  # fmt: skip


def test_example_is_not_the_word_itself(settings, pack_path):
    data = base_pack()
    data["words"][1]["text"] = "Jag!"
    sentence = {"lesson": 1, "translation": "x", "source": "author"}
    data["sentences"] = [sentence | {"id": "a", "text": "Jag."}, sentence | {"id": "b", "text": "Jag, jag."}]
    write_pack(pack_path, data)
    with TestClient(create_app(settings)) as client:
        steps = Person(client, "anna").session()["steps"]
    word = next(s["word"] for s in steps if s["type"] == "intro" and s["word"]["text"] == "Jag!")
    assert word["example"]["text"] == "Jag, jag."


def test_right_answer(anna):
    session = anna.session()
    body = anna.answer(session, step_of(session, "word:hus:read"), "haus").json()
    assert (body["result"], body["final"], body["solution"]) == ("correct", True, "Haus")


def test_second_try_after_a_hint(anna):
    session = anna.session()
    step = step_of(session, "word:hus:read")
    first = anna.answer(session, step, "Maus").json()
    assert (first["result"], first["final"], first["solution"]) == ("wrong", False, None)
    second = anna.answer(session, step, "Haus").json()
    assert (second["result"], second["final"]) == ("correct", True)
    assert anna.answer(session, step, "Haus").status_code == 409


def test_two_wrong_tries_show_the_solution(anna):
    session = anna.session()
    step = step_of(session, "word:hus:read")
    anna.answer(session, step, "Maus")
    body = anna.answer(session, step, "Laus").json()
    assert (body["result"], body["final"], body["solution"]) == ("wrong", True, "Haus")


def test_giving_up_ends_the_exercise(anna):
    session = anna.session()
    body = anna.answer(session, step_of(session, "word:hus:read"), "", give_up=True).json()
    assert (body["final"], body["solution"]) == (True, "Haus")


def test_resending_an_answer_returns_the_same_reply(anna):
    session = anna.session()
    step, answer_id = step_of(session, "word:hus:read"), uuid.uuid4()
    first = anna.answer(session, step, "Maus", answer_id)
    again = anna.answer(session, step, "Maus", answer_id)
    assert again.status_code == 200
    assert again.json() == first.json()
    assert not again.json()["final"]


def test_extra_rounds_do_not_change_the_schedule(anna, app):
    session = anna.session()
    step = step_of(session, "word:hus:read")
    anna.answer(session, step, "", give_up=True)

    def due():
        with app.state.db.transaction() as conn:
            return conn.execute("SELECT due FROM item_state WHERE item_id = 'hus'").fetchone()["due"]

    before = due()
    assert anna.answer(session, step, "Haus", round=1).json()["final"]
    assert due() == before


def test_nobody_reaches_the_session_of_somebody_else(anna, ben):
    session = anna.session()
    assert ben.answer(session, step_of(session, "word:hus:read"), "Haus").status_code == 404


def test_answer_id_of_somebody_else_reveals_nothing(anna, ben):
    mine, theirs, answer_id = anna.session(), ben.session(), uuid.uuid4()
    anna.answer(mine, step_of(mine, "word:hus:read"), "Haus", answer_id)
    assert ben.answer(theirs, step_of(theirs, "word:hus:read"), "x", answer_id).status_code == 409


@pytest.mark.parametrize("step", [-1, 0, 999])
def test_steps_that_cannot_be_answered(anna, step):
    assert anna.answer(anna.session(), step, "x").status_code == 422


def test_abandoned_words_are_introduced_again(anna):
    anna.session()
    assert [s["type"] for s in anna.session()["steps"]][:2] == ["intro", "intro"]


def test_progress_is_personal(anna, ben):
    session = anna.session()
    anna.answer(session, step_of(session, "word:hus:read"), "Haus")
    assert anna.get("/api/progress").json()["words"]["read"] == {"met": 1, "secure": 0}
    assert ben.get("/api/progress").json()["words"]["read"] == {"met": 0, "secure": 0}
    assert anna.get("/api/progress").json()["level"] is None, "this pack does not say anything about levels"
    pattern = anna.get("/api/progress").json()["grammar"][0]
    assert pattern == {"id": "g08", "title": "Verneinung", "lesson": 2, "status": "open", "right": 0, "of": 0}


def test_reported_content_disappears_for_everyone(anna, ben):
    session = anna.session()
    step_of(session, "word:hus:read")
    assert anna.post("/api/reports", kind="content", exercise_id="word:hus:read").status_code == 204
    for person in (anna, ben):
        ids = {s["exercise"]["id"] for s in person.session()["steps"] if s.get("exercise")}
        assert "word:hus:read" not in ids


def test_unknown_content_cannot_be_reported(anna):
    response = anna.post("/api/reports", kind="content", exercise_id="nonsense")
    assert response.status_code == 404


def test_rule_card_and_grammar_answer(anna, app):
    now = NOW
    for _ in range(4):
        app.state.now = lambda moment=now: moment
        session = anna.session()
        for index, step in enumerate(session["steps"]):
            if step["type"] == "rule":
                assert step["rule"]["title"] == "Verneinung"
                body = anna.answer(session, index + 1, "Jag köper huset inte").json()
                assert body["result"] == "known_error"
                assert body["message"] == "inte steht vor dem Objekt."
                assert not body["final"]
                return
            if step["type"] == "exercise":
                anna.answer(session, index, "", give_up=True)
        now += timedelta(days=1)
    pytest.fail("the rule never appeared")


def test_oversized_requests_are_refused(http):
    response = http.post("/api/answers", content=b"x" * 100_000, headers=headers())
    assert response.status_code == 413


def test_success_is_only_reported_after_the_data_is_saved(app):
    from contextlib import contextmanager

    with TestClient(app, raise_server_exceptions=False) as client:
        person = Person(client, "anna")
        session = person.session()
        original = app.state.db.transaction

        @contextmanager
        def failing_commit():
            with original() as conn:
                yield conn
                raise ConnectionError("lost while saving")

        app.state.db.transaction = failing_commit
        assert person.answer(session, step_of(session, "word:hus:read"), "Haus").status_code == 500


def test_parallel_duplicates_count_once(anna, app):
    from concurrent.futures import ThreadPoolExecutor

    session, answer_id = anna.session(), uuid.uuid4()
    step = step_of(session, "word:hus:read")
    with ThreadPoolExecutor(6) as pool:
        replies = list(pool.map(lambda _: anna.answer(session, step, "Haus", answer_id), range(6)))
    assert {r.status_code for r in replies} == {200}
    with app.state.db.transaction() as conn:
        assert conn.execute("SELECT count(*) AS n FROM answers").fetchone()["n"] == 1


def test_solution_of_a_grammar_exercise_comes_with_the_rule(anna, app):
    exercise = grammar_exercise(app.state.pack, *first_order_exercise(app.state.pack))
    session = stored_session(anna, app, exercise)
    first = anna.answer(session, 0, "Jag köper huset inte").json()
    assert first["rule"] is None
    second = anna.answer(session, 0, "Jag köper huset inte").json()
    assert second["rule"] == "inte steht direkt nach dem gebeugten Verb."


def test_solved_exercises_do_not_repeat_the_rule(anna, app):
    exercise = grammar_exercise(app.state.pack, *first_order_exercise(app.state.pack))
    session = stored_session(anna, app, exercise)
    assert anna.answer(session, 0, "Jag köper inte huset").json()["rule"] is None


def first_order_exercise(pack):
    pattern = pack.grammar["g08"]
    return pattern, pattern.exercises[0]


def stored_session(person, app, exercise):
    session = person.session()
    with app.state.db.transaction() as conn:
        conn.execute(
            "UPDATE sessions SET steps = %s WHERE id = %s",
            (Jsonb([Step("exercise", 18, new=True, exercise=exercise).to_dict()]), session["id"]),
        )
    return session


def test_audio_of_the_pack_is_served(settings, pack_path):
    data = base_pack()
    data["words"][0]["audio"] = {"file": "hus.mp3", "source": "test", "licence": "CC0"}
    write_pack(pack_path, data)
    (pack_path / "audio").mkdir()
    (pack_path / "audio" / "hus.mp3").write_bytes(b"sound")
    (pack_path / "audio" / "other.mp3").write_bytes(b"not mentioned in the pack")
    with TestClient(create_app(settings)) as client:
        anna = Person(client, "anna")
        reply = anna.get("/api/audio/hus.mp3")
        assert (reply.status_code, reply.content) == (200, b"sound")
        assert reply.headers["cache-control"] == "private, max-age=86400"
        for name in ("other.mp3", "..%2Fpack.yaml", "..%2f..%2fetc%2fpasswd", "missing.mp3"):
            assert anna.get(f"/api/audio/{name}").status_code == 404


def test_missing_audio_file_is_not_a_server_error(settings, pack_path):
    data = base_pack()
    data["words"][0]["audio"] = {"file": "hus.mp3", "source": "test", "licence": "CC0"}
    write_pack(pack_path, data)
    with TestClient(create_app(settings)) as client:
        assert Person(client, "anna").get("/api/audio/hus.mp3").status_code == 404


@pytest.fixture
def web(settings, tmp_path):
    folder = tmp_path / "web"
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text("<!doctype html><title>LaLab</title>")
    (folder / "assets" / "app-1a2b.js").write_text("1")
    with TestClient(create_app(settings.model_copy(update={"web_path": folder}))) as client:
        yield client


def test_page_is_always_checked_for_a_new_version(web):
    page = web.get("/")
    assert "LaLab" in page.text
    assert page.headers["cache-control"] == "no-cache"
    assert "default-src 'self'" in page.headers["content-security-policy"]


def test_personal_data_is_never_stored_by_the_browser(anna):
    assert anna.get("/api/progress").headers["cache-control"] == "no-store"


def test_built_files_never_change_and_are_kept(web):
    assert web.get("/assets/app-1a2b.js").headers["cache-control"] == "public, max-age=31536000, immutable"


def test_page_does_not_hide_the_api_or_health(web):
    assert web.get("/health").json()["status"] == "ok"
    assert web.get("/api/me").status_code == 401
    assert web.get("/nothing-here").status_code == 404


def test_server_runs_without_a_built_page(http):
    assert http.get("/").status_code == 404
