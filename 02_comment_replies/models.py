from __future__ import annotations

from dataclasses import dataclass, field

@dataclass(frozen=True)
class Post:
    id: int
    author_id: int
    title: str

@dataclass(frozen=True)
class Comment:
    id: str
    post_id: int
    author_id: int
    body: str
    parent_id: str| None
    depth: int
    created_at: str
    seq: int
    deleted: bool = False
    version: int =1
    edited_at: float| None = None

@dataclass(frozen=True)
class ThreadNode:
    comment: Comment
    replies: tuple["ThreadNode", ...] = field(default_factory=tuple)

class CommentError(Exception):...
class NotFound(CommentError):...
class ValidationError(CommentError):...
class PermissionDenied(CommentError):...