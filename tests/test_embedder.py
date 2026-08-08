from app.embeddings.embedder import HashingEmbedder


def test_hashing_normalized():
    h = HashingEmbedder(384)
    vec = h.embed_texts(["hello world", "hello world"])
    norm = sum(x * x for x in vec[0]) ** 0.5
    assert abs(norm - 1.0) < 1e-3
    assert vec[0] == vec[1]


def test_hashing_overlap_scoring():
    h = HashingEmbedder(384)
    a, b, c = h.embed_texts(["budget approval policy", "budget approval policy 2026", "unrelated topic"])
    def cos(u, v):
        return sum(x * y for x, y in zip(u, v))
    assert cos(a, b) > cos(a, c)