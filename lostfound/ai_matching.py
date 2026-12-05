"""
AI-based matching engine (pure Python, no Django model imports).

TEXT SIMILARITY  (scikit-learn TF-IDF + cosine similarity)
    Weighted comparison of: item name, description, category, colour,
    brand and location. A field missing on either side is skipped and the
    remaining weights are re-normalised.

IMAGE SIMILARITY (OpenCV classical features, no deep learning)
    50% HSV colour-histogram correlation
    20% difference-hash (dHash) of the grayscale image (coarse layout)
    30% ORB keypoint matching with Lowe's ratio test
    Returns None when either item has no readable photograph.

OVERALL = 0.6 * text + 0.4 * image   (text only when there is no image score)

LIMITATIONS (be honest in your viva):
    * Colour/shape features cannot recognise object identity. Two different
      black wallets on similar backgrounds can score high.
    * Photos of the same object under different lighting/angles can score low.
    * A deep-learning embedding (e.g. a pretrained CNN) would be better.
    * Scores are similarity, NOT proof of ownership. The system never
      approves ownership automatically; a human reviews every request.
"""
import logging
import os
from difflib import SequenceMatcher

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

try:
    import cv2
except ImportError:  # image matching is skipped, text matching still works
    cv2 = None

logger = logging.getLogger(__name__)

TEXT_WEIGHT = 0.6
IMAGE_WEIGHT = 0.4
MIN_STORE_SCORE = 30.0  # matches below this overall score are not stored

# Field weights for the text score (re-normalised over available fields)
FIELD_WEIGHTS = {
    'name': 0.25,
    'description': 0.30,
    'category': 0.15,
    'color': 0.10,
    'brand': 0.10,
    'location': 0.10,
}


# ---------------------------------------------------------------
# Text similarity
# ---------------------------------------------------------------
def _clean(value):
    return (value or '').strip().lower()


def _tfidf_matrix(lost_texts, found_texts, analyzer, **kwargs):
    """Cosine-similarity matrix (len(lost) x len(found)) from one TF-IDF space."""
    corpus = list(lost_texts) + list(found_texts)
    if not any(t.strip() for t in corpus):
        return np.zeros((len(lost_texts), len(found_texts)))
    try:
        vectorizer = TfidfVectorizer(analyzer=analyzer, sublinear_tf=True, **kwargs)
        matrix = vectorizer.fit_transform(corpus)
    except ValueError:  # empty vocabulary (e.g. only stop-words)
        return np.zeros((len(lost_texts), len(found_texts)))
    n_lost = len(lost_texts)
    return cosine_similarity(matrix[:n_lost], matrix[n_lost:])


def _short_text_similarity(a, b):
    """Exact match = 1, otherwise fuzzy ratio (for colour and brand)."""
    a, b = _clean(a), _clean(b)
    if not a or not b:
        return None
    if a == b:
        return 1.0
    return SequenceMatcher(None, a, b).ratio() * 0.8  # fuzzy is never a full match


def text_similarity_matrix(lost_items, found_items):
    """Return a (len(lost) x len(found)) array of text scores in the range 0-100."""
    name_sim = _tfidf_matrix(
        [_clean(i.item_name) for i in lost_items],
        [_clean(i.item_name) for i in found_items],
        analyzer='char_wb', ngram_range=(2, 4),
    )
    desc_sim = _tfidf_matrix(
        [_clean(i.description) for i in lost_items],
        [_clean(i.description) for i in found_items],
        analyzer='word', stop_words='english',
    )
    loc_sim = _tfidf_matrix(
        [_clean(i.location) for i in lost_items],
        [_clean(i.location) for i in found_items],
        analyzer='word', stop_words='english',
    )

    scores = np.zeros((len(lost_items), len(found_items)))
    for i, lost in enumerate(lost_items):
        for j, found in enumerate(found_items):
            parts = {
                'name': name_sim[i, j],
                'description': desc_sim[i, j],
                'category': 1.0 if lost.category == found.category else 0.0,
                'color': _short_text_similarity(lost.color, found.color),
                'brand': _short_text_similarity(lost.brand, found.brand),
                'location': loc_sim[i, j] if (_clean(lost.location) and _clean(found.location)) else None,
            }
            total_weight = 0.0
            total = 0.0
            for field, value in parts.items():
                if value is None:  # field missing on one side: skip it
                    continue
                total += FIELD_WEIGHTS[field] * float(value)
                total_weight += FIELD_WEIGHTS[field]
            scores[i, j] = 100.0 * total / total_weight if total_weight else 0.0
    return np.clip(scores, 0, 100)


# ---------------------------------------------------------------
# Image similarity
# ---------------------------------------------------------------
def _load_image(path):
    """Read an image robustly (works with spaces/unicode in Windows paths)."""
    try:
        data = np.fromfile(path, dtype=np.uint8)
        image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    except Exception:  # unreadable file
        return None
    if image is None:
        return None
    height, width = image.shape[:2]
    scale = 256.0 / max(height, width)
    if scale < 1:
        image = cv2.resize(image, (int(width * scale), int(height * scale)))
    return image


def _extract_features(path):
    image = _load_image(path)
    if image is None:
        return None
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [18, 8], [0, 180, 0, 256])
    cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
    dhash = (small[:, 1:] > small[:, :-1]).flatten()

    orb = cv2.ORB_create(nfeatures=500)
    keypoints, descriptors = orb.detectAndCompute(gray, None)
    return {'hist': hist, 'dhash': dhash, 'orb': descriptors}


def _compare_features(a, b):
    """Combine the three cues into one similarity in the range 0-1."""
    hist_sim = max(0.0, float(cv2.compareHist(a['hist'], b['hist'], cv2.HISTCMP_CORREL)))

    hamming = float(np.count_nonzero(a['dhash'] != b['dhash']))
    # Unrelated images differ in ~50% of bits, so rescale 0.5..1 -> 0..1
    dhash_sim = max(0.0, (1.0 - hamming / 64.0 - 0.5) * 2.0)

    orb_sim = 0.0
    da, db = a['orb'], b['orb']
    if da is not None and db is not None and len(da) >= 2 and len(db) >= 2:
        matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
        good = 0
        for pair in matcher.knnMatch(da, db, k=2):
            if len(pair) == 2 and pair[0].distance < 0.75 * pair[1].distance:
                good += 1
        orb_sim = min(1.0, good / max(1.0, 0.2 * min(len(da), len(db))))

    return 0.5 * hist_sim + 0.2 * dhash_sim + 0.3 * orb_sim


def image_similarity(path_a, path_b, cache=None):
    """Similarity of two image files in the range 0-100, or None if unavailable."""
    if cv2 is None or not path_a or not path_b:
        return None
    cache = cache if cache is not None else {}
    for path in (path_a, path_b):
        if path not in cache:
            cache[path] = _extract_features(path) if os.path.exists(path) else None
    if cache[path_a] is None or cache[path_b] is None:
        return None
    return round(100.0 * _compare_features(cache[path_a], cache[path_b]), 2)


def _image_path(item):
    try:
        return item.image.path if item.image else None
    except (ValueError, NotImplementedError):
        return None


# ---------------------------------------------------------------
# Public API
# ---------------------------------------------------------------
def overall_score(text_score, image_score):
    """0.6 text + 0.4 image; text only when no image score exists."""
    if image_score is None:
        return round(text_score, 2)
    return round(TEXT_WEIGHT * text_score + IMAGE_WEIGHT * image_score, 2)


def match_level(score):
    if score >= 85:
        return 'high'
    if score >= 60:
        return 'medium'
    return 'low'


def score_pairs(lost_items, found_items):
    """Score every lost x found combination.

    Returns a list of dicts sorted by overall score (highest first):
    {'lost', 'found', 'text', 'image', 'overall'}. All numbers come from the
    stored item data and uploaded photographs; nothing is random.
    """
    lost_items, found_items = list(lost_items), list(found_items)
    if not lost_items or not found_items:
        return []
    text_matrix = text_similarity_matrix(lost_items, found_items)
    cache = {}
    results = []
    for i, lost in enumerate(lost_items):
        for j, found in enumerate(found_items):
            text = round(float(text_matrix[i, j]), 2)
            image = image_similarity(_image_path(lost), _image_path(found), cache)
            results.append({
                'lost': lost, 'found': found, 'text': text, 'image': image,
                'overall': overall_score(text, image),
            })
    results.sort(key=lambda r: r['overall'], reverse=True)
    return results
