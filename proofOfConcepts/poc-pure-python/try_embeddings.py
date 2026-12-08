"""Step 3 experiment: how similar does the embedding model think these texts are?

Run:  python try_embeddings.py   (first run downloads the model, ~1.2 GB)
"""
from sentence_transformers import SentenceTransformer

from config import settings

questions = {
    "Q-en": "How do I register my address in The Hague?",
    "Q-es": "¿Cómo registro mi dirección en La Haya?",
}
texts = {
    "registration": "When you move to The Hague, you must register at the municipality within 5 days. "
                    "Make an appointment and bring your passport and rental contract.",
    "health-ins":   "Everyone who lives or works in the Netherlands must take out Dutch basic health insurance "
                    "within 4 months.",
    "recipe":       "Mix two eggs with a cup of flour and bake the cake for 30 minutes.",
}

model = SentenceTransformer(settings.embedding_model, model_kwargs={"dtype": "auto"})


def show(title: str, q_vectors, t_vectors) -> None:
    scores = model.similarity(q_vectors, t_vectors)  # cosine similarity, 1.0 = same direction
    print(f"\n{title}")
    print(" " * 8 + "".join(f"{name:>14}" for name in texts))
    for i, q in enumerate(questions):
        print(f"{q:8}" + "".join(f"{scores[i][j]:14.3f}" for j in range(len(texts))))


t_vectors = model.encode(list(texts.values()))  # documents: no instruction
print(f"Each text became a vector of {t_vectors.shape[1]} numbers, e.g. {t_vectors[0][:4].round(3)} ...")

# 1) questions WITH the query instruction (how the model was trained to be used)
show("Questions with query instruction:",
     model.encode(list(questions.values()), prompt_name="web_search_query"), t_vectors)

# 2) the same questions WITHOUT the instruction
show("Questions without instruction:", model.encode(list(questions.values())), t_vectors)
