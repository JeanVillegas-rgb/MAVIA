from django.core.management.base import BaseCommand, CommandError

from lessons.models import OutlineNode
from lessons.services.topic_transfer import TransferError, export_topic


class Command(BaseCommand):
    help = "Write one topic -- lesson, questions, learning path and their files -- to a zip for import_topic."

    def add_arguments(self, parser):
        parser.add_argument("topic_id", type=int, help="The topic's outline node id.")
        parser.add_argument("output", help="The zip file to write.")

    def handle(self, *args, **options):
        try:
            node = OutlineNode.objects.select_related("course", "parent").get(pk=options["topic_id"])
        except OutlineNode.DoesNotExist as exc:
            raise CommandError(f"No topic with id {options['topic_id']}.") from exc
        try:
            summary = export_topic(node, options["output"])
        except TransferError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            f'exported "{summary["topic"]}": '
            + ", ".join(f"{count} {label.split('.')[1]}" for label, count in summary["rows"].items())
            + f', {summary["media"]} media file(s) -> {options["output"]}'
        )
