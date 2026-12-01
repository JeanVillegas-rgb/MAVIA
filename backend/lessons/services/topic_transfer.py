"""Move one topic (an outline node) with its lesson, questions and learning path to another database.

``export_topic`` writes a zip: ``topic.json`` (the rows, serialized by Django)
and ``media/`` (every file those rows point to). ``import_topic`` reads it into
the current database. Every row gets a new id there, and every id the rows
carry -- foreign keys and the ids kept inside JSON (playlists, question audio,
version settings) -- is rewritten to match. Learner data and generation traces
are not moved.
"""

import io
import json
import re
import zipfile
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core import serializers
from django.db import transaction
from django.db.migrations.recorder import MigrationRecorder
from django.db.models import Max

FORMAT_VERSION = 1

# Copied in this order, so every row's references exist before it does.
MODELS = [
    "lessons.LearningObjectGroup",
    "lessons.LearningMaterial",
    "lessons.LearningObject",
    "course.LessonVariant",
    "question_generation.Question",
    "learning_path.ConceptPrerequisite",
    "learning_path.LearningPathStep",
]

# Keys inside JSON that hold a row id, and the model whose id they hold.
JSON_ID_KEYS = {
    "learning_object_id": "lessons.LearningObject",
    "learning_object_group_id": "lessons.LearningObjectGroup",
    "standard_material_id": "lessons.LearningMaterial",
}
# version_selection dicts keyed by a material id.
MATERIAL_KEYED = ("bundle_roles", "bundle_roles_assigned_by", "classification_assignments")

MEDIA_FILE = re.compile(r"[\w./ -]+\.(?:pdf|png|jpe?g|gif|webp|svg|mp3|wav|ogg|m4a)", re.IGNORECASE)


class TransferError(Exception):
    pass


def _topic_rows(node):
    """{model label: queryset} of everything the topic owns."""
    LearningObject = apps.get_model("lessons.LearningObject")
    Question = apps.get_model("question_generation.Question")
    objects = LearningObject.objects.filter(material__outline_node=node)
    return {
        "lessons.LearningObjectGroup": apps.get_model("lessons.LearningObjectGroup").objects.filter(outline_node=node),
        "lessons.LearningMaterial": apps.get_model("lessons.LearningMaterial").objects.filter(outline_node=node),
        "lessons.LearningObject": objects,
        "course.LessonVariant": apps.get_model("course.LessonVariant").objects.filter(learning_object__in=objects),
        "question_generation.Question": Question.objects.filter(outline_node=node) | Question.objects.filter(node__in=objects),
        "learning_path.ConceptPrerequisite": apps.get_model("learning_path.ConceptPrerequisite").objects.filter(outline_node=node),
        "learning_path.LearningPathStep": apps.get_model("learning_path.LearningPathStep").objects.filter(outline_node=node),
    }


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _media_files(serialized):
    """Relative paths of the files under MEDIA_ROOT that the rows mention."""
    root = Path(settings.MEDIA_ROOT)
    prefix = settings.MEDIA_URL.lstrip("/")
    found = set()
    for row in serialized:
        for text in _strings(row["fields"]):
            for match in MEDIA_FILE.findall(text):
                path = match.strip().lstrip("/")
                if prefix and path.startswith(prefix):
                    path = path[len(prefix):]
                if path and (root / path).is_file():
                    found.add(path)
    return sorted(found)


def _leaf_migrations():
    # Every app, not only the copied ones: --replace deletes by cascade into
    # learner data, which must have the same tables as where the export came from.
    applied = MigrationRecorder.Migration.objects.values_list("app", "name")
    leaves = {}
    for app, name in applied:
        leaves.setdefault(app, set()).add(name)
    return {app: sorted(names) for app, names in leaves.items()}


def export_topic(node, output_path):
    """Write the topic's rows and files to output_path; returns a summary."""
    Question = apps.get_model("question_generation.Question")
    rows = _topic_rows(node)
    borrowed = rows["question_generation.Question"].exclude(extracted_question=None, question_file=None)
    if borrowed.exists():
        raise TransferError(
            f"{borrowed.count()} question(s) come from a printed lesson or a questionnaire file; "
            "moving those is not supported."
        )
    module = node.parent
    serialized = {
        label: json.loads(serializers.serialize("json", queryset.distinct().order_by("pk")))
        for label, queryset in rows.items()
    }
    topic = json.loads(serializers.serialize("json", [node]))[0]
    files = _media_files([topic, *[row for label_rows in serialized.values() for row in label_rows]])
    manifest = {
        "format": FORMAT_VERSION,
        "migrations": _leaf_migrations(),
        "course": {"id": node.course_id, "title": node.course.title, "description": node.course.description},
        "module": (
            {"id": module.id, "title": module.title, "order": module.order, "depth": module.depth}
            if module else None
        ),
        "topic": topic,
        "rows": serialized,
        "media": files,
    }
    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr("topic.json", json.dumps(manifest, ensure_ascii=False))
        for path in files:
            bundle.write(Path(settings.MEDIA_ROOT) / path, f"media/{path}")
    return {
        "topic": node.title,
        "rows": {label: len(items) for label, items in serialized.items()},
        "media": len(files),
        "questions": Question.objects.filter(outline_node=node).count(),
    }


def _remap_json(value, maps):
    """value with every id under a JSON_ID_KEYS key rewritten."""
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            model = JSON_ID_KEYS.get(key)
            if model and isinstance(item, int) and item in maps[model]:
                out[key] = maps[model][item]
            else:
                out[key] = _remap_json(item, maps)
        return out
    if isinstance(value, list):
        return [_remap_json(item, maps) for item in value]
    return value


def _remap_version_selection(selection, maps):
    selection = _remap_json(selection or {}, maps)
    materials = maps["lessons.LearningMaterial"]
    for key in MATERIAL_KEYED:
        if isinstance(selection.get(key), dict):
            selection[key] = {
                str(materials.get(int(k), k)) if str(k).isdigit() else k: item
                for k, item in selection[key].items()
            }
    return selection


def _check_migrations(manifest):
    have = _leaf_migrations()
    missing = [
        f"{app}.{name}"
        for app, names in manifest["migrations"].items()
        for name in names
        if name not in have.get(app, [])
    ]
    if missing:
        raise TransferError(
            "This database is missing migrations the export was made with; pull the same code "
            "and run `python manage.py migrate` first. Missing: " + ", ".join(missing)
        )


def _existing_copies(manifest, course, module):
    """Topics here that already hold this lesson: same PDF, or same title in the same module."""
    LearningMaterial = apps.get_model("lessons.LearningMaterial")
    OutlineNode = apps.get_model("lessons.OutlineNode")
    materials = manifest["rows"]["lessons.LearningMaterial"]
    uuids = [row["fields"]["metadata_id"] for row in materials]
    hashes = [row["fields"]["file_sha256"] for row in materials if row["fields"]["file_sha256"]]
    found = set(
        LearningMaterial.objects.filter(metadata_id__in=uuids).values_list("outline_node_id", flat=True)
    )
    if course is not None and hashes:
        found.update(
            LearningMaterial.objects.filter(course=course, file_sha256__in=hashes)
            .values_list("outline_node_id", flat=True)
        )
    if module is not None:
        found.update(
            OutlineNode.objects.filter(parent=module, title__iexact=manifest["topic"]["fields"]["title"])
            .values_list("id", flat=True)
        )
    found.discard(None)
    return list(OutlineNode.objects.filter(id__in=found))


def _create(model, fields, **overrides):
    """One row from serialized fields with references replaced; bulk_create skips save() and signals."""
    data = {}
    for field in model._meta.concrete_fields:
        if field.primary_key or field.name not in fields:
            continue
        value = fields[field.name]
        if field.is_relation:
            data[field.attname] = value
        else:
            data[field.attname] = field.to_python(value) if value is not None else None
    data.update(overrides)
    row = model(**data)
    model.objects.bulk_create([row])
    return row


def import_topic(bundle_path, *, owner, course_id=None, replace=False, dry_run=False, log=print):
    """Read an export into this database; returns the new topic."""
    with zipfile.ZipFile(bundle_path) as bundle:
        manifest = json.loads(bundle.read("topic.json"))
        if manifest.get("format") != FORMAT_VERSION:
            raise TransferError(f"Unknown export format {manifest.get('format')!r}.")
        _check_migrations(manifest)

        CourseGroup = apps.get_model("lessons.CourseGroup")
        OutlineNode = apps.get_model("lessons.OutlineNode")

        if course_id is not None:
            course = CourseGroup.objects.get(pk=course_id)
        else:
            course = CourseGroup.objects.filter(title__iexact=manifest["course"]["title"]).order_by("id").first()
        module = None
        if course is not None and manifest["module"]:
            module = OutlineNode.objects.filter(
                course=course, parent=None, title__iexact=manifest["module"]["title"],
            ).order_by("id").first()

        existing = _existing_copies(manifest, course, module)
        if existing and not replace:
            names = ", ".join(f'"{node.title}" (topic {node.id}, course {node.course_id})' for node in existing)
            raise TransferError(
                f"This database already has this lesson: {names}. Run again with --replace to delete "
                "that topic (its lesson, questions, learning path and any learner data on it) and import this one."
            )

        files = [name for name in bundle.namelist() if name.startswith("media/") and not name.endswith("/")]
        root = Path(settings.MEDIA_ROOT)
        conflicts = [
            name for name in files
            if (root / name[6:]).is_file() and (root / name[6:]).read_bytes() != bundle.read(name)
        ]
        if conflicts:
            raise TransferError("These files already exist here with different content: " + ", ".join(conflicts))

        with transaction.atomic():
            for node in existing:
                log(f'deleting the existing copy: "{node.title}" (topic {node.id})')
                node.delete()

            if course is None:
                course = CourseGroup.objects.create(
                    title=manifest["course"]["title"],
                    description=manifest["course"]["description"],
                    created_by=owner,
                )
                log(f'created course "{course.title}" ({course.id})')
            else:
                log(f'using course "{course.title}" ({course.id})')
            if manifest["module"] and module is None:
                taken = OutlineNode.objects.filter(course=course, parent=None).aggregate(top=Max("order"))["top"]
                module = OutlineNode.objects.create(
                    course=course, parent=None, title=manifest["module"]["title"],
                    order=0 if taken is None else taken + 1, depth=manifest["module"]["depth"],
                )
                log(f'created module "{module.title}" ({module.id})')
            elif module is not None:
                log(f'using module "{module.title}" ({module.id})')

            topic_fields = manifest["topic"]["fields"]
            order = topic_fields["order"]
            if OutlineNode.objects.filter(course=course, parent=module, order=order).exists():
                order = OutlineNode.objects.filter(course=course, parent=module).aggregate(top=Max("order"))["top"] + 1
            related_info = dict(topic_fields.get("related_info") or {})
            if related_info.get("source_review_finalized_by") is not None:
                related_info["source_review_finalized_by"] = owner.pk
            topic = _create(
                OutlineNode, topic_fields,
                course_id=course.id, parent_id=module.id if module else None,
                order=order, related_info=related_info,
            )

            source_topic = manifest["topic"]["pk"]
            source_module = (manifest["module"] or {}).get("id")
            maps = {label: {} for label in MODELS}
            rows = manifest["rows"]

            def ref(label, value):
                return None if value is None else maps[label][value]

            Group = apps.get_model("lessons.LearningObjectGroup")
            for row in rows["lessons.LearningObjectGroup"]:
                new = _create(Group, row["fields"], outline_node_id=topic.id)
                maps["lessons.LearningObjectGroup"][row["pk"]] = new.id

            Material = apps.get_model("lessons.LearningMaterial")
            node_map = {source_topic: topic.id, source_module: module.id if module else None}
            for row in rows["lessons.LearningMaterial"]:
                new = _create(
                    Material, row["fields"], course_id=course.id,
                    outline_node_id=node_map.get(row["fields"]["outline_node"], topic.id),
                    module_node_id=node_map.get(row["fields"]["module_node"]),
                )
                maps["lessons.LearningMaterial"][row["pk"]] = new.id

            LearningObject = apps.get_model("lessons.LearningObject")
            for row in rows["lessons.LearningObject"]:
                new = _create(
                    LearningObject, row["fields"],
                    material_id=ref("lessons.LearningMaterial", row["fields"]["material"]),
                    group_id=ref("lessons.LearningObjectGroup", row["fields"]["group"]),
                    represented_by_id=None,
                )
                maps["lessons.LearningObject"][row["pk"]] = new.id
            for row in rows["lessons.LearningObject"]:
                if row["fields"]["represented_by"] is not None:
                    LearningObject.objects.filter(pk=maps["lessons.LearningObject"][row["pk"]]).update(
                        represented_by_id=ref("lessons.LearningObject", row["fields"]["represented_by"]),
                    )

            Variant = apps.get_model("course.LessonVariant")
            for row in rows["course.LessonVariant"]:
                _create(
                    Variant, row["fields"],
                    learning_object_id=ref("lessons.LearningObject", row["fields"]["learning_object"]),
                    source_learning_object_id=ref("lessons.LearningObject", row["fields"]["source_learning_object"]),
                )

            Question = apps.get_model("question_generation.Question")
            question_map = {}
            for row in rows["question_generation.Question"]:
                new = _create(
                    Question, row["fields"],
                    node_id=ref("lessons.LearningObject", row["fields"]["node"]),
                    outline_node_id=topic.id if row["fields"]["outline_node"] is not None else None,
                    extracted_question_id=None, question_file_id=None,
                )
                question_map[str(row["pk"])] = str(new.id)

            Prerequisite = apps.get_model("learning_path.ConceptPrerequisite")
            for row in rows["learning_path.ConceptPrerequisite"]:
                _create(
                    Prerequisite, row["fields"], outline_node_id=topic.id,
                    prerequisite_id=ref("lessons.LearningObjectGroup", row["fields"]["prerequisite"]),
                    dependent_id=ref("lessons.LearningObjectGroup", row["fields"]["dependent"]),
                )
            Step = apps.get_model("learning_path.LearningPathStep")
            for row in rows["learning_path.LearningPathStep"]:
                _create(
                    Step, row["fields"], outline_node_id=topic.id,
                    concept_id=ref("lessons.LearningObjectGroup", row["fields"]["concept"]),
                )

            # The ids kept inside JSON.
            for group in Group.objects.filter(outline_node=topic):
                group.version_selection = _remap_version_selection(group.version_selection, maps)
                group.save(update_fields=["version_selection"])
            for material in Material.objects.filter(outline_node=topic):
                data = _remap_json(material.generated_json or {}, maps)
                if isinstance(data.get("question_audio"), dict):
                    data["question_audio"] = {
                        question_map.get(key, key): clip for key, clip in data["question_audio"].items()
                    }
                material.generated_json = data
                material.draft_learning_objects = _remap_json(material.draft_learning_objects, maps)
                material.save(update_fields=["generated_json", "draft_learning_objects"])

            if dry_run:
                transaction.set_rollback(True)
                log("dry run: nothing was saved")
                return topic

        written = 0
        for name in files:
            target = root / name[6:]
            if not target.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(bundle.read(name))
                written += 1
        log(f"media: {written} new file(s), {len(files) - written} already present")
    log(
        f'imported "{topic.title}" as topic {topic.id}: '
        + ", ".join(f"{len(rows[label])} {label.split('.')[1]}" for label in MODELS)
    )
    return topic
