"""Curated relation rules for knowledge-pack builds.

Only pairs whose commands exist in the corpus are kept at build time.
"""

COMPLEMENTARY_PAIRS = [
    ("find", "xargs"),
    ("xargs", "grep"),
    ("grep", "sort"),
    ("grep", "cut"),
    ("grep", "wc"),
    ("grep", "tee"),
    ("sort", "uniq"),
    ("sort", "head"),
    ("sort", "tail"),
    ("uniq", "wc"),
    ("cat", "grep"),
    ("cat", "sort"),
    ("ls", "grep"),
    ("cut", "sort"),
    ("head", "grep"),
    ("tar", "gzip"),
    ("printf", "xargs"),
    ("df", "sort"),
    ("du", "sort"),
    ("dmesg", "grep"),
]

ALTERNATIVE_PAIRS = [
    ("diff", "cmp"),
    ("diff", "sdiff"),
    ("diff3", "diff"),
    ("cat", "more"),
    ("md5sum", "sha256sum"),
    ("whereis", "which"),
    ("ls", "dir"),
    ("chmod", "chown"),
]

STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "with",
    "is", "are", "by", "from", "one", "its", "it", "that", "this", "all",
    "your", "into", "using", "specified", "given", "can", "you", "each",
    "other", "than", "also", "more", "most", "such", "any", "some", "when",
    "which", "while", "their", "them", "they", "use", "used", "uses",
    "information", "info", "https", "http", "www", "gnu", "org", "com",
    "software", "manual", "html", "see", "page", "pages",
}

SIMILARITY_THRESHOLD = 0.12
SIMILAR_MAX_PER_COMMAND = 5
