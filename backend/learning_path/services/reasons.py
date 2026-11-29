"""One plain sentence explaining a prerequisite link, for the review screen."""


_CONTRADICTION_SENTENCES = {
    "pdfs_disagree": "The files put them in different orders.",
    "loop": "Accepting it would make a loop with the links already in the path, so it waits for you.",
}


def _naming(names, a, b):
    """"B names A", or which of A's parts B names."""
    raise NotImplementedError


def _reference_order_reason(evidence, a, b):
    """The reason sentence for a reference-order link."""
    raise NotImplementedError


def link_reason(evidence, prerequisite_title, dependent_title):
    """The sentence shown under a link on the review screen."""
    raise NotImplementedError
