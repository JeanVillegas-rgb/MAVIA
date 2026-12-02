"""What the clues read from a concept: sentences, terms and PDF positions."""

import re
from dataclasses import dataclass

from django.conf import settings
from nltk.stem import PorterStemmer
from .concept_units import pdf_positions

MIN_SENTENCE_WORDS = settings.LEARNING_PATH_MIN_SENTENCE_WORDS
MIN_TERM_LETTERS = settings.LEARNING_PATH_MIN_TERM_LETTERS
MAX_NAME_TERMS = settings.LEARNING_PATH_MAX_NAME_TERMS

STOP_WORDS = frozenset("""
a about above after again against all also am an and any are as at be because been
before being below between both but by can cannot could did do does doing down
during each few for from further had has have having he her here hers herself him
himself his how i if in into is it its itself just me more most my myself no nor not
now of off on once only or other others our ours ourselves out over own same she
should so some such than that the their theirs them themselves then there these they
this those through to too under until up very was we were what when where which while
who whom why will with would you your yours yourself yourselves
""".split())

_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+|\n+")
_WORD = re.compile(r"[a-z]+")
_LEADING_NUMBER = re.compile(r"^\s*\d+(?:\.\d+)*\s*[.):-]*\s*")
_stemmer = PorterStemmer()

# "Which words in this text are worth counting?"
def _kept_words(text):
    """The text's lowercase content words, stop words and short words dropped."""
    kept_words = []

    for word in _WORD.findall(text.lower()):
        if word not in STOP_WORDS and len(word) >= MIN_TERM_LETTERS:
            kept_words.append(word)

    return kept_words
# RESULT: a list of the text's lowercase words that are not stop words and have 3+ letters, in order, repeats kept. "Each pollen grain carries a male sex cell." -> ["pollen", "grain", "carries", "male", "sex", "cell"]


# "Which word stems does this text contain?"
def stem_text(text):
    """Porter stems of the content words, repeats kept."""
    stems = []

    for word in _kept_words(text):
        stems.append(_stemmer.stem(word))

    return stems
# RESULT: a list of the stems of the text's kept words, in order, repeats kept. "Each pollen grain carries a male sex cell." -> ["pollen", "grain", "carri", "male", "sex", "cell"]


# "What is this title without its list number?"
def strip_numbering(title):
    """Drop a heading's list number: "7. Everyday Examples" -> "Everyday Examples"."""
    return _LEADING_NUMBER.sub("", title)
# RESULT: the title with its leading list number removed. "1. Stamen (Male Part)" -> "Stamen (Male Part)"


# "Which stems can this concept be named by?"
def name_stems(title):
    """The stems a concept can be named by, or () when its title is a sentence."""
    title_without_number = strip_numbering(title)
    stems = tuple(stem_text(title_without_number))

    if len(stems) > MAX_NAME_TERMS:
        return ()

    return stems
# RESULT: a tuple of the title's stems, or () when it has more than 6. "Stamen (Male Part)" -> ("stamen", "male", "part")


@dataclass
class ConceptText:
    concept: object
    sentences: list
    sentence_terms: list
    passages: list
    name: tuple
    original_spelling: dict
    part_names: tuple
    materials: frozenset
    headings: frozenset
    sections: frozenset

    @property
    def id(self):
        """The concept's id."""
        return self.concept.id
    # RESULT: the concept's id, so text.id works like concept.id. Concept 108's text -> 108


# "Which of its members' titles can this concept also be called by?"
def part_names(concept, name):
    """Titles of the concept's members it can also be named by."""
    found = []
    seen = {frozenset(name)}

    for member in concept.members:
        stems = name_stems(member.title)

        if not stems:
            continue

        if frozenset(stems) in seen:
            continue

        seen.add(frozenset(stems))
        found.append((strip_numbering(member.title), stems))

    return tuple(found)
# RESULT: a tuple of (title without number, stems) for each member title that gives a new name. Concept 107 -> (("Parts of a Flower (diagram)", ("part", "flower", "diagram")),), concept 108 -> ()


# "What does each concept say, in a form the clues can compare?"  ENTRY POINT
def prepare(concepts):
    """One ConceptText per concept."""
    texts = []

    for concept in concepts:
        # PART 1: the text. Cut each member's text into pieces and stem every piece once.
        # Will become passages (one list of stems per member), sentences + sentence_terms (pieces of 4+ words), original_spelling {stem: word}
        sentences = []
        sentence_terms = []
        passages = []
        original_spelling = {}

        for member in concept.members:
            passage = []

            for piece in _SENTENCE_BREAK.split(member.content):
                piece_stems = []

                for word in _kept_words(piece):
                    stem = _stemmer.stem(word)
                    piece_stems.append(stem)

                    if stem not in original_spelling:
                        original_spelling[stem] = word

                passage.extend(piece_stems)

                if len(piece.split()) >= MIN_SENTENCE_WORDS:
                    sentences.append(piece.strip())
                    sentence_terms.append(piece_stems)

            passages.append(passage)

        # PART 2: the headings, as a set of stems and as lowercase text.
        # Will become headings {frozenset of stems} and sections {lowercase heading}
        headings = set()
        sections = set()

        for member in concept.members:
            heading = member.section_title
            heading_terms = stem_text(heading)

            if heading_terms:
                headings.add(frozenset(heading_terms))

            if heading:
                sections.add(heading.casefold())

        # PART 3: the name, from the concept's title, plus any extra names from its members' titles.
        name = name_stems(concept.title)
        extra_names = part_names(concept, name)

        # PART 4: pack it all in one ConceptText.
        text = ConceptText(
            concept=concept,
            sentences=sentences,
            sentence_terms=sentence_terms,
            passages=passages,
            name=name,
            original_spelling=original_spelling,
            part_names=extra_names,
            materials=frozenset(concept.source_material_ids),
            headings=frozenset(headings),
            sections=frozenset(sections),
        )

        texts.append(text)

    return texts
# RESULT: a list of ConceptText, one per concept, in the same order. Concept 108 -> 6 sentences, 2 passages, name ("stamen", "male", "part"), PDFs {21, 22}, one heading {stamen, male, part}


# "In each PDF, what ORDER do the concepts appear in, by concept id?"
def material_positions(concepts):
    """{material id: {concept id: position}}: each PDF's own order."""
    keyed_members = []

    for concept in concepts:
        keyed_members.append((concept.id, concept.members))

    return pdf_positions(keyed_members)
# RESULT: for each PDF id, a dict {concept id: position}. Topic 19 -> {21: {106: 0, 107: 1, 108: 2, ...}, 22: {107: 0, 106: 1, 108: 2, ...}}