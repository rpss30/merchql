"""Check the demo's limits with a pretend clock, so no test has to wait."""

import pytest

from web.store import LimitReached, Store

MIDNIGHT = 1_800_000_000 // 86400 * 86400  # the start of a day in UTC
NOON = MIDNIGHT + 12 * 3600


class Clock:
    def __init__(self, seconds):
        self.seconds = seconds

    def __call__(self):
        return self.seconds


@pytest.fixture
def clock():
    return Clock(NOON)


@pytest.fixture
def store(tmp_path, clock):
    return Store(tmp_path / "demo.db", daily_cap=3.00, now=clock)


def ask(store, visitor="a", conversation="c", cost=0.02, status="answered", **result):
    """Start and finish one question."""
    question = store.start_question(visitor, conversation, "a question")
    store.finish_question(question, status, cost, seconds=1, **result)


def refusal(store, visitor="a"):
    with pytest.raises(LimitReached) as error:
        store.start_question(visitor, "c", "a question")
    return error.value


# --- Limits for one visitor ---


def test_sixth_question_in_ten_minutes_is_refused(store, clock):
    for _ in range(5):
        ask(store)
    refused = refusal(store)
    assert refused.code == "visitor_limit"
    assert "Try again in 10 minutes" in str(refused)
    ask(store, visitor="b")  # someone else is not affected

    # Round up: "1 minute" would be too soon.
    clock.seconds += 520
    assert "Try again in 2 minutes" in str(refusal(store))
    clock.seconds += 81
    ask(store)


def test_twenty_first_question_in_a_day_is_refused(store, clock):
    clock.seconds = MIDNIGHT
    for _ in range(20):
        ask(store)
        clock.seconds += 700
    assert store.questions_left("a") == 0
    assert "20 questions for today" in str(refusal(store))

    clock.seconds = MIDNIGHT + 86400
    store.delete_old()
    ask(store)
    assert store.questions_left("a") == 19


def test_lookups_have_their_own_limit(store):
    for _ in range(30):
        store.count_lookup("a")
    with pytest.raises(LimitReached) as error:
        store.count_lookup("a")
    assert error.value.code == "visitor_limit"
    assert store.questions_left("a") == 20


# --- Budget ---


def test_reservations_count_towards_the_cap(tmp_path, clock):
    store = Store(tmp_path / "demo.db", daily_cap=0.20, now=clock)
    first = store.start_question("a", "c", "a question")
    assert refusal(store, "b").code == "daily_cap"
    assert store.has_budget() is False

    store.finish_question(first, "answered", 0.02, seconds=1)
    assert store.has_budget() is True
    store.start_question("b", "c", "a question")


def test_unfinished_question_keeps_its_reservation(tmp_path, clock):
    path = tmp_path / "demo.db"
    Store(path, 0.20, clock).start_question("a", "c", "a question")
    # The app crashed and started again: the cost is unknown, so count it in full.
    assert refusal(Store(path, 0.20, clock)).code == "daily_cap"


def test_unknown_cost_keeps_the_reservation(tmp_path, clock):
    store = Store(tmp_path / "demo.db", daily_cap=0.20, now=clock)
    ask(store, cost=None, status="failed")
    assert refusal(store).code == "daily_cap"


def test_the_budget_starts_again_at_midnight(tmp_path, clock):
    store = Store(tmp_path / "demo.db", daily_cap=0.15, now=clock)
    ask(store)
    assert store.has_budget() is False
    clock.seconds = MIDNIGHT + 86400
    assert store.has_budget() is True


# --- Questions at the same time ---


def test_only_two_questions_run_at_once(tmp_path, store, clock):
    first = store.start_question("a", "c", "a question")
    store.start_question("b", "c", "a question")
    assert refusal(store, "d").code == "busy"
    assert store.questions_left("d") == 20

    store.finish_question(first, "answered", 0.02, seconds=1)
    store.start_question("d", "c", "a question")

    # After a restart nothing is running, whatever the file says.
    Store(tmp_path / "demo.db", 3.00, clock).start_question("e", "c", "a question")


# --- Privacy ---


def test_addresses_are_not_stored(tmp_path, store, clock):
    today = store.visitor("203.0.113.7")
    ask(store, visitor=today)
    assert store.visitor("203.0.113.7") == today
    files = b"".join(path.read_bytes() for path in tmp_path.iterdir())
    assert b"203.0.113.7" not in files
    assert today.encode() in files

    clock.seconds += 86400
    store.delete_old()
    assert store.visitor("203.0.113.7") != today
    files = b"".join(path.read_bytes() for path in tmp_path.iterdir())
    assert today.encode() not in files


def test_ipv6_neighbours_are_one_visitor(store):
    # One home usually gets a whole /64 network, not a single address.
    assert store.visitor("2001:db8:1:2::1") == store.visitor("2001:db8:1:2::9")
    assert store.visitor("2001:db8:1:2::1") != store.visitor("2001:db8:1:3::1")
    assert store.visitor("::ffff:203.0.113.7") == store.visitor("203.0.113.7")
    assert store.visitor("::ffff:203.0.113.7") != store.visitor("::ffff:203.0.113.8")


def test_logs_are_deleted_after_thirty_days(store, clock):
    ask(store, answer="Ireland.", sql="SELECT 1")
    clock.seconds += 29 * 86400
    store.delete_old()
    assert len(store.history("c")) == 1
    clock.seconds += 2 * 86400
    store.delete_old()
    assert store.history("c") == []


# --- Conversations ---


def test_history_keeps_the_last_six_answers(store, clock):
    for n in range(7):
        ask(store, visitor=f"v{n}", answer=f"answer {n}", sql=f"SELECT {n}")
    ask(store, visitor="x", status="failed")
    ask(store, visitor="y", conversation="other", answer="elsewhere")

    history = store.history("c")
    assert [turn.answer for turn in history] == [f"answer {n}" for n in range(1, 7)]
    assert history[0].question == "a question"
    assert history[0].sql == "SELECT 1"
