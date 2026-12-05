"""Populate the database with many varied notes (for load/pagination testing)."""

import random
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core import config
from features.notes.models import Note

TOPICS = [
    "django",
    "python",
    "sqlite",
    "linux",
    "git",
    "bash",
    "networking",
    "security",
    "testing",
    "deploy",
    "css",
    "javascript",
    "docker",
    "vim",
    "regex",
    "algorithms",
    "databases",
    "caching",
    "logging",
    "monitoring",
]
KINDS = [
    "cheatsheet",
    "todo",
    "idea",
    "bug",
    "snippet",
    "reading notes",
    "meeting",
    "retro",
    "plan",
    "checklist",
    "journal",
    "how-to",
]
SENTENCES = [
    "Remember to check the logs before restarting the service.",
    "This approach is simpler but does not scale past a few thousand rows.",
    "TODO: write a regression test for this case.",
    "The bug only appears when the timezone is not UTC.",
    "Read the official docs again, the behavior changed in the last release.",
    "Benchmark first, optimize later.",
    "Use an index here; the query plan shows a full table scan.",
    "Unicode edge cases: ação, coração, naïve, 日本語, emoji 🚀.",
    "Never trust user input, even from authenticated users.",
    "Keep functions small and name things for what they mean.",
]
PREFIX = "[seed]"


class Command(BaseCommand):
    help = "Create many varied notes for pagination/performance testing (DEBUG only)."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=config.SEED_COUNT)
        parser.add_argument("--batch-size", type=int, default=500)
        parser.add_argument("--seed", type=int, default=42, help="RNG seed.")
        parser.add_argument(
            "--username",
            default=config.SEED_USERNAME,
            help="Author (created if missing).",
        )
        parser.add_argument(
            "--clear",
            action="store_true",
            help=f"Delete previously seeded notes (title starts with '{PREFIX}') first.",
        )
        parser.add_argument(
            "--force", action="store_true", help="Allow running with DEBUG=False."
        )

    def handle(self, *args, **options):
        if not settings.DEBUG and not options["force"]:
            raise CommandError("Refusing to seed with DEBUG=False (use --force).")

        count = options["count"]
        if count < 1:
            raise CommandError("--count must be >= 1.")

        rng = random.Random(options["seed"])
        User = get_user_model()
        author, created = User.objects.get_or_create(username=options["username"])
        if created:
            author.set_unusable_password()
            author.save()

        if options["clear"]:
            deleted, _ = Note.objects.filter(title__startswith=PREFIX).delete()
            self.stdout.write(f"Deleted {deleted} previously seeded notes.")

        existing = Note.objects.filter(title__startswith=PREFIX).count()
        now = timezone.now()
        batch_size = options["batch_size"]
        total = 0

        for start in range(0, count, batch_size):
            size = min(batch_size, count - start)
            batch = []
            for i in range(start, start + size):
                number = existing + i + 1  # unique even across repeated runs
                topic = rng.choice(TOPICS)
                kind = rng.choice(KINDS)
                paragraphs = [
                    " ".join(rng.choices(SENTENCES, k=rng.randint(1, 6)))
                    for _ in range(rng.choice([1, 1, 2, 3, 8]))
                ]
                paragraphs.append(f"#{topic} #{kind.replace(' ', '-')}")
                batch.append(
                    Note(
                        title=f"{PREFIX} {topic} {kind} #{number}",
                        content="\n\n".join(paragraphs),
                        author=author,
                    )
                )

            Note.objects.bulk_create(batch)

            # auto_now_add overrides created_at on insert; spread dates over
            # ~2 years afterwards. bulk_update does not call pre_save, so the
            # values stick. Some notes intentionally share the same minute.
            for note in batch:
                note.created_at = now - timedelta(minutes=rng.randint(0, 60 * 24 * 730))
            Note.objects.bulk_update(batch, ["created_at"])
            # bulk_create skips save(), which files the tags.
            for note in batch:
                note.sync_tags()

            total += size
            self.stdout.write(f"  {total}/{count}")

        self.stdout.write(
            self.style.SUCCESS(f"Created {total} notes (author: {author.username}).")
        )
