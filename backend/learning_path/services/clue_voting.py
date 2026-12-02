"""The clue votes: each clue's +1, -1 or 0 for a link, with the numbers behind it."""

from .clues import count_pdf_orders, name_use, named_by, same_name, term_use, usable_part_names



# "Which way does this difference point?"
def _sign(difference):
    """+1 when positive, -1 when negative, 0 when zero."""
    if difference > 0:
        return 1

    if difference < 0:
        return -1

    return 0
# RESULT: 1, -1 or 0. _sign(1.0 - 0.0) -> 1, _sign(0.0 - 0.3) -> -1


# "Do two or more PDFs all agree that the prerequisite comes first?"
def order_vote(prerequisite, dependent, positions):
    """PDF order, only when two or more PDFs teach both and all agree."""
    pdfs_teaching_both, pdfs_prerequisite_first = count_pdf_orders(prerequisite, dependent, positions)
    pdfs_dependent_first = pdfs_teaching_both - pdfs_prerequisite_first

    record = {"pdfs": pdfs_teaching_both, "agree": max(pdfs_prerequisite_first, pdfs_dependent_first)}

    if pdfs_teaching_both < 2:
        return 0, record

    if pdfs_prerequisite_first == pdfs_teaching_both:
        return 1, record

    if pdfs_dependent_first == pdfs_teaching_both:
        return -1, record

    return 0, record
# RESULT: (vote, {"pdfs", "agree"}). Topic 19: 108, 109 -> (1, {"pdfs": 2, "agree": 2}); 106, 107 -> (0, {"pdfs": 2, "agree": 1})


# "Is one concept printed under a heading that names the other?"
def heading_vote(prerequisite, dependent):
    """+1 when the dependent sits under a heading naming the prerequisite."""
    under = False

    for heading in dependent.headings:
        if named_by(prerequisite, heading):
            under = True

    under_back = False

    for heading in prerequisite.headings:
        if named_by(dependent, heading):
            under_back = True

    record = {"under": under, "under_back": under_back}

    if under and not under_back:
        return 1, record

    if under_back and not under:
        return -1, record

    return 0, record
# RESULT: (vote, {"under", "under_back"}). Topic 2: 93 "Matter" before 97 "Solids" -> (1, {"under": True, "under_back": False})


# "Which of the target's part titles does the checked text use?"
def named_parts(checked_text, target):
    """Titles of the target's parts that the checked text names."""
    found = []

    for title, stems in usable_part_names(checked_text, target):
        name = set(stems)

        for sentence_stems in checked_text.sentence_terms:
            if name <= set(sentence_stems):
                found.append(title)
                break

    return found
# RESULT: a list of the target's part titles found in the checked text's sentences. Topic 2: 93 reading 101 -> ["Gases"]


# "Does the dependent name the prerequisite more than the reverse?"
def name_vote(prerequisite, dependent):
    """+1 when the dependent names the prerequisite more than the reverse, with the numbers behind it."""
    if same_name(prerequisite, dependent):
        return 0, {"use": 0.0, "use_back": 0.0}

    use = name_use(dependent, prerequisite)
    use_back = name_use(prerequisite, dependent)

    record = {"use": round(use, 3), "use_back": round(use_back, 3)}

    parts = named_parts(dependent, prerequisite)

    if parts:
        record["parts"] = parts

    return _sign(use - use_back), record
# RESULT: (vote, {"use", "use_back", "parts" if any}). 108 before 107 -> (1, {"use": 0.3, "use_back": 0.0})


# "Which of the owner's owned words does the checked text use, as real words?"
def owned_words(checked_text, owner, term_owners):
    """The owner's owned words that the checked text uses, as real words."""
    words = set()

    for passage in checked_text.passages:
        for term in passage:
            if term_owners.get(term) == owner.id:
                words.add(checked_text.original_spelling[term])

    return sorted(words)
# RESULT: a sorted list of real words. 109 reading 108's owned words -> ["made", "pollen"]


# "Does the dependent use the prerequisite's owned words more than the reverse?"
def term_vote(prerequisite, dependent, term_owners, min_terms=1):
    """+1 when the dependent uses the prerequisite's owned words more than the reverse, with the numbers."""
    use = term_use(dependent, prerequisite, term_owners, min_terms)
    use_back = term_use(prerequisite, dependent, term_owners, min_terms)

    record = {
        "owned": owned_words(dependent, prerequisite, term_owners),
        "use": round(use, 3),
        "use_back": round(use_back, 3),
    }

    if min_terms > 1:
        record["owned_back"] = owned_words(prerequisite, dependent, term_owners)
        record["single_word_use"] = round(term_use(dependent, prerequisite, term_owners), 3)
        record["single_word_use_back"] = round(term_use(prerequisite, dependent, term_owners), 3)

    return _sign(use - use_back), record
# RESULT: (vote, record). 108 before 109 -> (1, {"owned": ["made", "pollen"], "use": 1.0, "use_back": 0.0, ...})


# "For this link, what does each clue say, and why?"
def read_clues(prerequisite, dependent, term_owners, positions, min_terms=1):
    """(votes, records): each clue's vote and the numbers behind it, each clue read once."""
    vote_by_name, name_record = name_vote(prerequisite, dependent)
    vote_by_terms, terms_record = term_vote(prerequisite, dependent, term_owners, min_terms)
    vote_by_heading, heading_record = heading_vote(prerequisite, dependent)
    vote_by_order, order_record = order_vote(prerequisite, dependent, positions)

    votes = {
        "name": vote_by_name,
        "terms": vote_by_terms,
        "heading": vote_by_heading,
        "order": vote_by_order,
    }

    records = {
        "name": name_record,
        "terms": terms_record,
        "heading": heading_record,
        "order": order_record,
    }

    return votes, records
# RESULT: (votes, records) with keys name, terms, heading, order. 108 -> 109: votes {"name": 0, "terms": 1, "heading": 0, "order": 1}
