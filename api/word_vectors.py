"""Word vectors (GloVe 6B, 300 dimensions) for the suggestions of additional learning material.

Loading the pickle takes many seconds and 700 MB of memory in every single process of the site. The same numbers as
plain numpy files are only mapped into memory: nothing to load at the start, and all processes share one copy.
The files are made once, on the server, with: python manage.py convert_word_vectors
"""
import os
import pickle

import numpy as np
from django.conf import settings

FOLDER = os.path.join(settings.BASE_DIR, 'static/spoken/embedding')
PICKLE_FILE = os.path.join(FOLDER, 'pickled glove 6b 300d.pkl')
WORDS_FILE = os.path.join(FOLDER, 'glove-6b-300d-words.npy')
VECTORS_FILE = os.path.join(FOLDER, 'glove-6b-300d-vectors.npy')


class WordVectors:
    """Behaves like the dictionary in the pickle: vectors[word], KeyError for unknown words."""
    _words = _vectors = _dictionary = None

    def _open(self):
        if os.path.exists(WORDS_FILE) and os.path.exists(VECTORS_FILE):
            self._vectors = np.load(VECTORS_FILE, mmap_mode='r')
            self._words = np.load(WORDS_FILE, mmap_mode='r')
        else:
            with open(PICKLE_FILE, 'rb') as f:
                self._dictionary = pickle.load(f)

    def __getitem__(self, word):
        if self._words is None and self._dictionary is None:
            self._open()
        if self._dictionary is not None:
            return self._dictionary[word]
        key = word.encode('utf-8')
        if key and len(key) <= self._words.itemsize:
            i = int(np.searchsorted(self._words, np.bytes_(key)))
            if i < len(self._words) and self._words[i] == key:
                return np.array(self._vectors[i])
        raise KeyError(word)


def convert():
    """Writes the two numpy files from the pickle. Words are sorted, so that they can be found without a dictionary."""
    with open(PICKLE_FILE, 'rb') as f:
        dictionary = pickle.load(f)
    words = sorted(dictionary, key=lambda word: word.encode('utf-8'))
    np.save(WORDS_FILE + '.part.npy', np.array([word.encode('utf-8') for word in words]))
    np.save(VECTORS_FILE + '.part.npy', np.stack([dictionary[word] for word in words]))
    os.replace(WORDS_FILE + '.part.npy', WORDS_FILE)
    os.replace(VECTORS_FILE + '.part.npy', VECTORS_FILE)
    return len(words)
