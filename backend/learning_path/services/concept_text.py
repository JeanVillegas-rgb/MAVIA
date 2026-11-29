"""What the clues read from a concept: sentences, terms and PDF positions."""

import re
from dataclasses import dataclass, field

from django.conf import settings
from nltk.stem import PorterStemmer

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


def split_sentences(text):
    """Sentences of at least four words."""
    raise NotImplementedError


def _kept_words(text):
    """The text's lowercase content words, stop words and short words dropped."""
    raise NotImplementedError


def terms(text):
    """Porter stems of the content words, repeats kept."""
    raise NotImplementedError


def strip_numbering(title):
    """Drop a heading's list number: "7. Everyday Examples" -> "Everyday Examples"."""
    raise NotImplementedError


def name_terms(title):
    """The stems a concept can be named by, or () when its title is a sentence."""
    raise NotImplementedError


@dataclass
class ConceptText:
    concept: object
    sentences: list
    sentence_terms: list
    passages: list
    name: tuple
    spelling: dict = field(default_factory=dict)
    part_names: tuple = ()
    materials: frozenset = frozenset()
    headings: frozenset = frozenset()
    sections: frozenset = frozenset()

    @property
    def id(self):
        """The concept's id."""
        raise NotImplementedError


def part_names(concept, name):
    """Titles of the concept's members it can also be named by."""
    raise NotImplementedError


def _member_headings(concept):
    """Every heading the concept's members sit under."""
    raise NotImplementedError


def prepare(concepts):
    """One ConceptText per concept."""
    raise NotImplementedError


def material_positions(concepts):
    """{material id: {concept id: position}}: each PDF's own order."""
    raise NotImplementedError
