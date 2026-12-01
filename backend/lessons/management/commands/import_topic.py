from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from lessons.services.topic_transfer import TransferError, import_topic


class Command(BaseCommand):
    help = (
        "Add a topic exported with export_topic to this database. Every row gets a new id, so "
        "nothing already here is overwritten unless --replace is given."
    )

    def add_arguments(self, parser):
        parser.add_argument("bundle", help="The zip written by export_topic.")
        parser.add_argument(
            "--teacher", required=True,
            help="Username of the teacher here who owns the topic (and the course, if one is created).",
        )
        parser.add_argument(
            "--course-id", type=int,
            help="Put the topic in this course. Default: the course with the exported course's title, or a new one.",
        )
        parser.add_argument(
            "--replace", action="store_true",
            help="Delete a copy of this lesson already in this database before importing.",
        )
        parser.add_argument("--dry-run", action="store_true", help="Check everything, then save nothing.")

    def handle(self, *args, **options):
        User = get_user_model()
        try:
            owner = User.objects.get(username=options["teacher"])
        except User.DoesNotExist as exc:
            raise CommandError(f"No user named {options['teacher']!r} here.") from exc
        try:
            import_topic(
                options["bundle"], owner=owner, course_id=options["course_id"],
                replace=options["replace"], dry_run=options["dry_run"], log=self.stdout.write,
            )
        except TransferError as exc:
            raise CommandError(str(exc)) from exc
