from __future__ import annotations
import itertools
import threading
from dataclasses import replace
import time
from typing import Callable

from .models import (Post, Comment, ThreadNode, CommentError, NotFound, ValidationError, PermissionDenied)

DELETED_BODY = "[deleted]"

class CommentService:
    def __init__(self, clock: Callable[[],float]= time.time,max_body_len: int = 2000, max_depth: int = 10):
        self._clock = clock
        self._max_body = max_body_len
        self._max_depth = max_depth
        self._lock = threading.RLock()
        self._seq = itertools.count(1)
        self._posts: dict[str, Post] = {}
        self._comments: dict[str, Comment] = {}
        self._top: dict[str, list[str]] = {}
        self._children: dict[str, list[str]] = {}

    def _clean_body(self, body: str) -> str:
        if not isinstance(body, str):
            raise ValidationError("Body must be a string")
        body = body.strip()
        if not body:
            raise ValidationError("Body cannot be empty")
        if len(body) > self._max_body:
            raise ValidationError(f"Body cannot exceed {self._max_body} characters")
        return body
    @staticmethod
    def _check_id(value: str, name: str) -> None:
        if not isinstance(value, str):
            raise ValidationError(f"{name} must be a string")
        value = value.strip()
        if not value:
            raise ValidationError(f"{name} cannot be empty")
    def _get(self, comment_id: str) -> Comment:
        c = self._comments.get(comment_id)
        if not c:
            raise NotFound(f"Comment with id {comment_id} not found")
        return c
    def _new_comment(self, post_id, author_id,body, parent_id, depth) -> Comment:
        seq = next(self._seq)
        c = Comment(id=f"c{seq}", post_id=post_id, author_id=author_id, body=body, parent_id=parent_id, depth=depth, created_at=self._clock(),seq = seq)
        self._comments[c.id] = c
        self._children[c.id] = []
        return c
    def create_post(self, post_id: str, author_id: str, title: str) -> Post:
        self._check_id(post_id, "Post ID")
        self._check_id(author_id, "Author ID")
        with self._lock:
            if post_id in self._posts:
                raise ValidationError(f"Post with id {post_id} already exists")
            p = Post(id=post_id, author_id=author_id, title=title)
            self._posts[post_id] = p
            self._top[post_id] = []
            return p
    def add_comment(self, post_id: str, author_id: str, body: str) -> Comment:
        self._check_id(author_id, "Author ID")
        body = self._clean_body(body)
        with self._lock:
            if post_id not in self._posts:
                raise NotFound(f"Post with id {post_id} not found")
            c = self._new_comment(post_id=post_id, author_id=author_id, body=body, parent_id=None, depth=0)
            self._top[post_id].append(c.id)
            return c
    def reply(self, parent_id: str, author_id: str, body: str) -> Comment:
        self._check_id(author_id, "Author ID")
        body = self._clean_body(body)
        with self._lock:
            parent = self._get(parent_id)
            if parent.deleted:
                raise ValidationError("Cannot reply to a deleted comment")
            if parent.depth + 1 > self._max_depth:
                raise ValidationError(f"Cannot reply beyond depth {self._max_depth}")
            c = self._new_comment(post_id=parent.post_id, author_id=author_id, body=body, parent_id=parent.id, depth=parent.depth + 1)
            self._children[parent.id].append(c.id)
            return c
    def delete_comment(self, comment_id: str, requester_id: str) -> None:
        with self._lock:
            comment = self._get(comment_id)
            post_owner = self._posts[comment.post_id].author_id
            if requester_id not in (comment.author_id, post_owner):
                raise ValidationError("Only the author or post owner can delete this comment")
            if comment.deleted:
                return comment
            c = replace(comment,body = DELETED_BODY, deleted=True)
            self._comments[comment_id] = c
            comment = c
            return comment
    def get_comment(self, comment_id: str) -> Comment:
        with self._lock:
            return self._get(comment_id)
    def list_comments(self, post_id: str) -> list[Comment]:
        with self._lock:
            if post_id not in self._posts:
                raise NotFound(f"Post with id {post_id} not found")
            return [self._comments[cid] for cid in self._top[post_id]]
    def list_replies(self, comment_id: str) -> list[Comment]:
        with self._lock:
            if comment_id not in self._comments:
                raise NotFound(f"Comment with id {comment_id} not found")
            return [self._comments[cid] for cid in self._children[comment_id]]

    def get_thread(self, post_id: str) -> tuple[ThreadNode, ...]:
        """Full nested tree. Iterative (no recursion limit problems on deep threads)."""
        with self._lock:
            if post_id not in self._posts:
                raise NotFound(f"post {post_id!r} not found")
            # post-order build: children first, then parent
            built: dict[str, ThreadNode] = {}
            stack = [(cid, False) for cid in reversed(self._top[post_id])]
            while stack:
                cid, children_done = stack.pop()
                if children_done:
                    kids = tuple(built[k] for k in self._children[cid])
                    built[cid] = ThreadNode(self._comments[cid], kids)
                else:
                    stack.append((cid, True))
                    stack.extend((k, False) for k in self._children[cid])
            return tuple(built[cid] for cid in self._top[post_id])
    
    def count(self, post_id: str, include_deleted: bool = False) -> int:
        with self._lock:
            if post_id not in self._posts:
                raise NotFound(f"Post with id {post_id} not found")
            if include_deleted:
                return len(self._top[post_id])
            return sum(1 for cid in self._top[post_id] if not self._comments[cid].deleted)

if __name__ == "__main__":
    pass
    