"""A topic's grouped learning objects as ordered concepts."""

from dataclasses import dataclass, field
from typing import Any

from course.version_assignment import assign_group_versions
from lessons.services.concept_bundles import material_order, ordered_members


@dataclass(frozen=True)
class Concept:
    """A LearningObjectGroup with a learning object's fields."""

    id: int         # group's id
    title: str      # group's label / rep's title
    content: str    # rep LO's text (ang mismong content)
    section_title: str  # heading the rep sits under in its PDF
    kind: str       # text / image
    order: int      # iya position sa topic's document order (LO [106] --> position [0])
    representative: Any = field(repr=False, default=None) #  the one learning object the concept is shown as. The review screen and the student app use it to get the concept's Standard text, versions and questions.
    members: tuple = field(repr=False, default=()) # this holds EVERY learning object of the CONCEPT, from every PDF, in reading order.


    # "Which uploaded PDFs is this concept found in?"
    @property
    def source_material_ids(self):
        """The uploaded PDFs that contributed to this concept."""
        material_ids = set()
        
        for member in self.members:
            material_ids.add(member.material_id)
            
        return sorted(material_ids)
    # RESULT: a sorted list of the PDF ids the concept appears in, with no repeats. For concept 107 that's [21, 22]

# "In each PDF, what ORDER do the concepts appear in?"
def pdf_positions(keyed_members):
    """{material id: {concept key: position}}: each PDF's own concept order."""

    # PART 1: group the learning objects by PDF, noting each one's order and concept.
    # Will become {material id: list of (order, concept key)}
    placements_by_pdf = {}

    for concept_key, members in keyed_members:
        for learning_object in members:
            material_id = learning_object.material_id

            if material_id not in placements_by_pdf:
                placements_by_pdf[material_id] = []

            placement = (learning_object.order, concept_key)

            placements_by_pdf[material_id].append(placement)

    # PART 2: for each PDF, list its concepts in the order they first appear.
    # Will become {material id: {concept key: position}}
    positions = {}

    for material_id, placements in placements_by_pdf.items():
        concept_positions = {}

        for order, concept_key in sorted(placements):
            if concept_key not in concept_positions:
                next_position = len(concept_positions)
                concept_positions[concept_key] = next_position

        positions[material_id] = concept_positions

    return positions
# RESULT: for each PDF id, a dict {concept key: position} giving the order its concepts first appear. The key is whatever the caller passed: a concept index in stage 1, a concept id in stage 2


# "Which PDF's order do we follow first?"
def _pdf_reading_order(positions, material_rank):
    """The PDF ids in the order to read them: most concepts first, then earliest upload."""
    
    sort_keys = []
    
    # assign each PDF's info (pila ka concepts, unsay upload order niya)
    for material_id, concept_positions in positions.items():
        concept_count = len(concept_positions)
        upload_rank = material_rank[material_id]
        
        sort_keys.append((-concept_count, upload_rank, material_id))
    
    pdfs_in_reading_order = []
    
    for negative_count, upload_rank, material_id in sorted(sort_keys):
        pdfs_in_reading_order.append(material_id)
        
    return pdfs_in_reading_order
# RESULT: a list of PDF ids in the order to read them, the leading PDF first. For topic 19 it is [21, 22]

# "How do we combine each PDFs order into ONE order for the topic?"
def _merge_pdf_orders(concept_groups, material_rank):
    """Merge the PDFs' concept orders into one: follow the first PDF, then slot in what it lacks."""
    
    #get EACH PDF's own concept order
    keyed_members = []

    for concept_index, concept_group in enumerate(concept_groups):
        keyed_members.append((concept_index, concept_group["members"]))

    positions = pdf_positions(keyed_members)
    
    
    merged_order = []
    
    for material_id in _pdf_reading_order(positions, material_rank):
        sequence = list(positions[material_id])
        
        for position_in_pdf, concept_index in enumerate(sequence):
            #already in the list? basically just a guard
            if concept_index in merged_order:
                continue
            
            #naay concept before ani sa diri na PDF?
            if position_in_pdf > 0:
                previous_concept = sequence[position_in_pdf - 1]
                insert_at = merged_order.index(previous_concept) + 1
            else:
            #first concept sa kani nga PDF
                insert_at = len(merged_order)
                
                for later_concept in sequence[position_in_pdf + 1:]:
                    if later_concept in merged_order:
                        insert_at = merged_order.index(later_concept)
                        break
                    
            merged_order.insert(insert_at, concept_index)
    
    
    ordered_concept_groups = []
    
    for concept_index in merged_order:
        ordered_concept_groups.append(concept_groups[concept_index])
        
    
    return ordered_concept_groups
# RESULT: a list of the concept groups in the topic's ONE order. For topic 19 it is groups 106, 107, 108, 109, 110, 111, 112

#"What are this topic's concepts, in order?" ENTRY POINT NIII
def concepts_for_topic(node):
    """The topic's concepts, in document order."""
    #PART 1 --> rank the PDFs by upload
    material_rank = {}
    
    for rank, material_id in enumerate(material_order(node)):
        material_rank[material_id] = rank
        
    #PART 2 --> collect each group with its learning objs
    concept_groups = []
    
    for group in node.learning_object_groups.prefetch_related("learning_objects__material"):
        members = ordered_members(group, ranked=material_rank)
        
        if not members:
            continue
        
        concept_groups.append({"group": group, "members": members})
        
    #PART 3 --> put the concept groups in the topic's ONE order
    concept_groups = _merge_pdf_orders(concept_groups, material_rank)
    
    #PART 4 --> turn each concept group into a Concept object
    concepts = []
    
    for position, concept_group in enumerate(concept_groups):
        group = concept_group["group"]
        members = concept_group["members"]
        representative = _representative_for(group, members)
        
        concept = Concept(
            id=group.id,
            title=group.label.strip(),
            content=representative.content,
            section_title=representative.section_title,
            kind=representative.kind,
            order=position,
            representative=representative,
            members=tuple(members),
        )
        
        concepts.append(concept)
    
    return concepts
# RESULT: a list of Concept objects in the topic's order. For topic 19 it is 7 concepts: ids 106, 107, 108, 109, 110, 111, 112


def _representative_for(group, members):
    """The member whose text is the concept's Standard version."""
    representative_id = assign_group_versions(group).get("representative_id")
    
    #once makuha ang id sa rep, fetch ang mismong object
    for learning_object in members:
        if learning_object.id == representative_id:
            return learning_object
        
    return members[0] #which happens when the Standard PDF was deleted.