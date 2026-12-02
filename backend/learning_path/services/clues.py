"""The clues: how much two concepts refer to each other, by PDF order, headings, names and owned words."""

from django.conf import settings

MIN_SHARED_TERMS = settings.LEARNING_PATH_MIN_SHARED_TERMS



# "Of the PDFs that teach both concepts, how many teach the first one first?"
def count_pdf_orders(first, second, positions):
    """(PDFs teaching both concepts, how many of them teach first before second)."""
    pdfs_teaching_both = 0
    first_before_second = 0

    for concept_positions in positions.values():
        if first.id not in concept_positions or second.id not in concept_positions:
            continue

        pdfs_teaching_both += 1

        if concept_positions[first.id] < concept_positions[second.id]:
            first_before_second += 1

    return pdfs_teaching_both, first_before_second
# RESULT: a tuple (PDFs teaching both, how many teach first before second). Topic 19: 106, 107 -> (2, 1); 106, 108 -> (2, 2)


# "Do the PDFs that teach both concepts agree on which comes first?"
def shared_pdf_order(first, second, positions):
    """(direction, pdfs) from every PDF that teaches both concepts."""
    pdfs_teaching_both, first_before_second = count_pdf_orders(first, second, positions)

    if pdfs_teaching_both == 0:
        return None, 0

    if first_before_second == pdfs_teaching_both:
        return 1, pdfs_teaching_both

    if first_before_second == 0:
        return -1, pdfs_teaching_both

    return 0, pdfs_teaching_both
# RESULT: (1, n) all agree first comes first, (-1, n) all agree the other way, (0, n) they disagree, (None, 0) no PDF teaches both. Topic 19: 106, 108 -> (1, 2); 106, 107 -> (0, 2)


# "Does this heading contain every stem of the concept's name?"
def named_by(text, heading):
    """True when the heading contains every stem of the concept's name."""
    if not text.name:
        return False

    return set(text.name) <= heading
# RESULT: True when every stem of the name is in the heading. 108 + {male, part, stamen} -> True; 97 "Solids" + {matter} -> False


# "Do these two sit side by side under one heading that names neither?"
def presented_in_parallel(first, second):
    """Both sit under one heading that names neither."""
    for heading in first.headings & second.headings:
        if not named_by(first, heading) and not named_by(second, heading):
            return True

    return False
# RESULT: True when they share a heading that names neither. Topic 2: 97 "Solids" and 99 "Liquids" under {matter} -> True


# "May the checked text name the target by one of its part titles?"
def usable_part_names(checked_text, target):
    """The target's part names, only when the checked text shares a file with it."""
    shared_pdfs = checked_text.materials & target.materials

    if shared_pdfs:
        return target.part_names

    return ()
# RESULT: the target's part names when the two share a PDF, else (). checked_text 108, target 107 -> (("Parts of a Flower (diagram)", ("part", "flower", "diagram")),)


# "What share of the checked text's sentences name the target?"
def name_use(checked_text, target):
    """Share of the checked text's sentences naming the target or one of its parts."""
    if not checked_text.sentence_terms:
        return 0.0

    names = []

    if target.name:
        names.append(set(target.name))

    for title, stems in usable_part_names(checked_text, target):
        names.append(set(stems))

    naming_sentences = 0

    for sentence_stems in checked_text.sentence_terms:
        sentence = set(sentence_stems)

        for name in names:
            if name <= sentence:
                naming_sentences += 1
                break

    return naming_sentences / len(checked_text.sentence_terms)
# RESULT: a float 0.0-1.0, the share of sentences containing every stem of one of the target's names. checked_text 107, target 108 -> 0.3


# "Do these two concepts have the same name?"
def same_name(first, second):
    """True when both have the same, non-empty name."""
    if not first.name:
        return False

    return set(first.name) == set(second.name)
# RESULT: True when both names have the same stems, in any order, and are not empty. Topic 138: 182 and 187 ("Examples") -> True


# "What share of the checked text's passages use the target's owned words?"
def term_use(checked_text, target, term_owners, min_terms=1):
    """Share of the checked text's passages using at least min_terms of the target's owned terms."""
    passages = []

    for passage in checked_text.passages:
        if passage:
            passages.append(passage)

    if not passages:
        return 0.0

    using_passages = 0

    for passage in passages:
        target_words = set()

        for term in passage:
            if term_owners.get(term) == target.id:
                target_words.add(term)

        if len(target_words) >= min_terms:
            using_passages += 1

    return using_passages / len(passages)
# RESULT: a float 0.0-1.0, the share of non-empty passages using min_terms+ different owned words of the target. 109 reading 108, min 2 -> 1.0 (made, pollen)


# "How much does each concept refer to the other, by name and by owned words?"
def reference_uses(earlier, later, term_owners, min_terms=1):
    """How much each concept refers to the other, by name and by owned terms."""
    if same_name(earlier, later):
        later_names_earlier = 0.0
        earlier_names_later = 0.0
    else:
        later_names_earlier = name_use(later, earlier)
        earlier_names_later = name_use(earlier, later)

    return {
        "later_names_earlier": later_names_earlier,
        "earlier_names_later": earlier_names_later,
        "later_uses_earlier_terms": term_use(later, earlier, term_owners, min_terms),
        "earlier_uses_later_terms": term_use(earlier, later, term_owners, min_terms),
        "later_uses_earlier_word": term_use(later, earlier, term_owners),
        "earlier_uses_later_word": term_use(earlier, later, term_owners),
    }
# RESULT: a dict of 6 shares (name, 2+ owned words, 1 owned word; each both ways). Earlier 108, later 109 -> later_uses_earlier_terms 1.0, the rest of 108's side 0.0
