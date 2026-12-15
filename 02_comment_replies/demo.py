"""Run: python demo.py   — prints a Reddit-style thread for the video."""
from .service import CommentService

svc = CommentService()
svc.create_post("post-1", "dev", "My first LeetCode project video")

a = svc.add_comment("post-1", "ana", "Great video!")
b = svc.add_comment("post-1", "raj", "Which language next?")
a1 = svc.reply(a.id, "dev", "Thanks Ana!")
svc.reply(a1.id, "ana", "Waiting for part 2")
svc.reply(b.id, "dev", "Python first, then Java")
svc.delete_comment(b.id, "raj")


def show(nodes, indent=0):
    for n in nodes:
        c = n.comment
        print("    " * indent + f"└─ {c.author_id}: {c.body}  ({c.id})")
        show(n.replies, indent + 1)


show(svc.get_thread("post-1"))
print("live comments:", svc.count("post-1"))
print("all comments including deleted:", svc.count("post-1", include_deleted=True))
