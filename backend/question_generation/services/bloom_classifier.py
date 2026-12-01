"""Labels a question's Bloom level, LOTS/HOTS tier and category with the trained classifier."""

import logging
import os
import re

from django.conf import settings

logger = logging.getLogger(__name__)

BLOOM_TO_THINKING_ORDER = {
    "remember":    "LOT",
    "understand":  "LOT",
    "apply":       "LOT",
    "analyze":     "HOT",
    "evaluate":    "HOT",
    "create":      None,
}

BLOOM_TO_CATEGORY = {
    "remember":    "Facts and Information",
    "understand":  "Meaning",
    "apply":       "Skills",
    "analyze":     "Skills",
    "evaluate":    "Outcome",
    "create":      "Outcome",
}

BT_LABELS = {
    "bt1": "remember",
    "bt2": "understand",
    "bt3": "apply",
    "bt4": "analyze",
    "bt5": "evaluate",
    "bt6": "create",
}

MODEL_DIR = settings.BLOOM_MODEL_DIR

_classifier_cache = None


def get_classifier():
    """The one classifier for the server's lifetime, loaded on first use."""
    global _classifier_cache
    if _classifier_cache is None:
        _classifier_cache = BloomClassifier()
    return _classifier_cache


def classifier_loaded():
    return _classifier_cache is not None


class BloomClassifier:
    """Labels a question's Bloom level: fine-tuned RoBERTa, SVM fallback."""

    def __init__(self, backend: str = "auto"):
        self.backend = None

        if backend in ("auto", "roberta"):
            try:
                self._load_roberta()
                self.backend = "roberta"
            except Exception as e:
                if backend == "roberta":
                    raise
                logger.warning("[Questions] RoBERTa classifier unavailable (%s); using the SVM classifier", e)

        if self.backend is None:
            self._load_svm()
            self.backend = "svm"

        print(f"[Questions] LOTS/HOTS classifier loaded ({self.backend}); it stays loaded until the server restarts")

    def _load_roberta(self):
        import torch
        from transformers import AutoTokenizer, AutoModelForSequenceClassification
        from transformers.utils import logging as transformers_logging

        transformers_logging.disable_progress_bar()

        roberta_path = os.path.join(MODEL_DIR, "roberta_blooms_final")
        self.tokenizer = AutoTokenizer.from_pretrained(roberta_path)
        self.model = AutoModelForSequenceClassification.from_pretrained(roberta_path)
        self.model.eval()
        self.torch = torch

    def _classify_roberta(self, question_text: str):
        """(predicted level, {level: probability})."""
        inputs = self.tokenizer(
            question_text,
            return_tensors="pt",
            truncation=True,
            padding=True,
            max_length=128,
        )
        with self.torch.no_grad():
            logits = self.model(**inputs).logits
        probabilities = self.torch.softmax(logits, dim=-1)[0]
        by_level = {}
        for index, probability in enumerate(probabilities):
            level = self._normalize_level(self.model.config.id2label[index])
            by_level[level] = by_level.get(level, 0.0) + float(probability)
        pred_id = int(logits.argmax())
        return self.model.config.id2label[pred_id], by_level

    def _load_svm(self):
        import joblib
        from nltk.stem import WordNetLemmatizer

        svm_path = os.path.join(MODEL_DIR, "bloom_svm_pipeline.joblib")
        self.svm_pipeline = joblib.load(svm_path)
        self.lemmatizer = WordNetLemmatizer()

    def _preprocess_for_svm(self, text: str) -> str:
        """Must match the preprocessing used when the SVM was trained."""
        from nltk.tokenize import word_tokenize
        text = text.lower().strip()
        text = re.sub(r"[^a-zA-Z0-9\s?]", "", text)
        tokens = word_tokenize(text)
        tokens = [self.lemmatizer.lemmatize(t) for t in tokens]
        return " ".join(tokens)

    def _classify_svm(self, question_text: str) -> str:
        cleaned = self._preprocess_for_svm(question_text)
        return self.svm_pipeline.predict([cleaned])[0]

    def _normalize_level(self, raw_level: str) -> str:
        level = str(raw_level or "").strip().lower()
        level = BT_LABELS.get(level, level)
        if level not in BLOOM_TO_CATEGORY:
            return "understand"
        return level

    def classify(self, question_text: str) -> dict:
        """Bloom level, thinking order and category; thinking_order is None for "create".

        With RoBERTa it also gives hot_probability (analyze + evaluate) and
        hot_level (the likelier of the two); the SVM gives None for both.
        """
        hot_probability = hot_level = None
        if self.backend == "roberta":
            bloom_level, by_level = self._classify_roberta(question_text)
            hot_levels = [level for level, order in BLOOM_TO_THINKING_ORDER.items() if order == "HOT"]
            hot_probability = sum(by_level.get(level, 0.0) for level in hot_levels)
            hot_level = max(hot_levels, key=lambda level: by_level.get(level, 0.0))
        else:
            bloom_level = self._classify_svm(question_text)

        bloom_level = self._normalize_level(bloom_level)

        return {
            "bloom_level": bloom_level,
            "thinking_order": BLOOM_TO_THINKING_ORDER[bloom_level],
            "category": BLOOM_TO_CATEGORY[bloom_level],
            "hot_probability": hot_probability,
            "hot_level": hot_level,
        }

    def classify_draft(self, question_text: str, written_as: str = "") -> dict:
        """classify(), giving a draft written as HOTS the benefit of a near miss.

        A draft asked for as HOTS stays HOTS when the classifier gives the HOTS
        levels at least QUESTION_HOT_MIN_PROBABILITY, even if a LOTS level is
        the single likeliest; a confident LOTS label still wins.
        """
        classification = self.classify(question_text)
        threshold = settings.QUESTION_HOT_MIN_PROBABILITY
        if (
            written_as == "HOT"
            and classification["thinking_order"] == "LOT"
            and classification["hot_probability"] is not None
            and classification["hot_probability"] >= threshold
        ):
            level = classification["hot_level"]
            classification.update(
                bloom_level=level,
                thinking_order="HOT",
                category=BLOOM_TO_CATEGORY[level],
                near_miss=True,
            )
        return classification
