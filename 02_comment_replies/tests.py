import threading

import pytest

from .models import (DELETED_BODY, NotFound, PermissionDenied,
                      ValidationError)
from .service import CommentService


@pytest.fixture
def svc():
    s = CommentService(clock=lambda: 1000.0, max_depth=3)
    s.create_post("p1", author_id="owner", title="Hello")
    return s


def test_add_and_list_in_order(svc):
    a = svc.add_comment("p1", "u1", "first")
    b = svc.add_comment("p1", "u2", "second")
    assert [c.id for c in svc.list_comments("p1")] == [a.id, b.id]
    assert a.parent_id is None and a.depth == 0


def test_reply_inherits_post_and_depth(svc):
    a = svc.add_comment("p1", "u1", "top")
    r = svc.reply(a.id, "u2", "reply")
    rr = svc.reply(r.id, "u3", "reply to reply")
    assert (r.post_id, r.parent_id, r.depth) == ("p1", a.id, 1)
    assert rr.depth == 2
    assert svc.list_replies(a.id) == [r]
    assert svc.list_comments("p1") == [a]          # replies are not top-level


def test_thread_tree(svc):
    a = svc.add_comment("p1", "u1", "A")
    b = svc.add_comment("p1", "u1", "B")
    a1 = svc.reply(a.id, "u2", "A1")
    a1x = svc.reply(a1.id, "u3", "A1x")
    a2 = svc.reply(a.id, "u2", "A2")
    tree = svc.get_thread("p1")
    assert [n.comment.id for n in tree] == [a.id, b.id]
    assert [n.comment.id for n in tree[0].replies] == [a1.id, a2.id]
    assert tree[0].replies[0].replies[0].comment.id == a1x.id
    assert tree[1].replies == ()


@pytest.mark.parametrize("body", ["", "   ", None, "x" * 2001])
def test_body_validation(svc, body):
    with pytest.raises(ValidationError):
        svc.add_comment("p1", "u1", body)


def test_body_is_trimmed(svc):
    assert svc.add_comment("p1", "u1", "  hi  ").body == "hi"


def test_not_found_errors(svc):
    with pytest.raises(NotFound):
        svc.add_comment("nope", "u1", "x")
    with pytest.raises(NotFound):
        svc.reply("c999", "u1", "x")
    with pytest.raises(NotFound):
        svc.get_thread("nope")


def test_duplicate_post_rejected(svc):
    with pytest.raises(ValidationError):
        svc.create_post("p1", "x", "dup")


def test_max_depth(svc):
    c = svc.add_comment("p1", "u", "d0")
    for _ in range(3):
        c = svc.reply(c.id, "u", "deeper")        # depths 1,2,3
    with pytest.raises(ValidationError):
        svc.reply(c.id, "u", "too deep")


def test_soft_delete_keeps_replies(svc):
    a = svc.add_comment("p1", "u1", "parent")
    r = svc.reply(a.id, "u2", "child")
    d = svc.delete_comment(a.id, "u1")
    assert d.deleted and d.body == DELETED_BODY
    assert svc.get_thread("p1")[0].replies[0].comment.id == r.id   # child survives
    assert svc.count("p1") == 1 and svc.count("p1", include_deleted=True) == 2
    with pytest.raises(ValidationError):
        svc.reply(a.id, "u3", "reply to deleted")


def test_delete_permissions_and_idempotency(svc):
    a = svc.add_comment("p1", "u1", "x")
    with pytest.raises(PermissionDenied):
        svc.delete_comment(a.id, "stranger")
    svc.delete_comment(a.id, "owner")              # post owner may moderate
    assert svc.delete_comment(a.id, "owner").deleted   # second delete: no error


def test_returned_lists_are_snapshots(svc):
    svc.add_comment("p1", "u1", "x")
    snap = svc.list_comments("p1")
    snap.clear()                                    # caller messes with its copy
    assert len(svc.list_comments("p1")) == 1        # service is unaffected


def test_concurrent_writes_no_lost_or_duplicate_ids(svc):
    root = svc.add_comment("p1", "u0", "root")
    barrier = threading.Barrier(40)

    def worker(i):
        barrier.wait()
        for j in range(25):
            if j % 2:
                svc.reply(root.id, f"u{i}", f"r{i}-{j}")
            else:
                svc.add_comment("p1", f"u{i}", f"c{i}-{j}")

    ts = [threading.Thread(target=worker, args=(i,)) for i in range(40)]
    for t in ts: t.start()
    for t in ts: t.join()
    assert svc.count("p1") == 1 + 40 * 25
    assert len(svc.list_comments("p1")) == 1 + 40 * 13
    assert len(svc.list_replies(root.id)) == 40 * 12
    ids = [c.id for c in svc.list_comments("p1")] + [c.id for c in svc.list_replies(root.id)]
    assert len(ids) == len(set(ids))