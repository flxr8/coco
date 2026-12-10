
import chromadb
from pathlib import Path
from collections import OrderedDict

from llama_index.core import VectorStoreIndex
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.llms.ollama import Ollama
from llama_index.vector_stores.chroma import ChromaVectorStore


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "vector_db"

TOP_K = 10


def setup_rag():
    print("Loading embedding model...")

    embed_model = HuggingFaceEmbedding(
        model_name="sentence-transformers/all-MiniLM-L6-v2"
    )

    client = chromadb.PersistentClient(path=str(DB_PATH))
    collection = client.get_collection("coco_documents")

    vector_store = ChromaVectorStore(
        chroma_collection=collection
    )

    index = VectorStoreIndex.from_vector_store(
        vector_store,
        embed_model=embed_model
    )

    print(f"Connected to {collection.count()} stored chunks.")
    print("Connecting to Ollama...")

    llm = Ollama(
        model="llama3.1:8b",
        request_timeout=600.0,
        context_window=4096
    )

    return index, llm


def get_source_scope(title, url, content):
    text = f"{title} {url} {content}".lower()

    if "privileged status" in text:
        return "PRIVILEGED STATUS HOLDERS ONLY"

    if "asylum seeker" in text:
        return "ASYLUM SEEKERS"

    if "highly-skilled migrant" in text or "highly skilled migrant" in text:
        return "HIGHLY SKILLED MIGRANTS"

    if "eu/eea" in text or "eu-eea" in text or "swiss" in text:
        return "EU/EEA/SWISS NATIONALS"

    if "residence permit" in text:
        return "RESIDENCE PERMIT HOLDERS"

    if "government.nl" in url.lower():
        return "GENERAL NATIONAL INFORMATION"

    return "NOT SPECIFIED"


def answer_question(question, retriever, llm):
    results = retriever.retrieve(question)

    if not results:
        return "I couldn't find relevant information in my sources."

    # Group chunks by URL and preserve their original ranking.
    sources = OrderedDict()

    for result in results:
        metadata = result.node.metadata

        title = metadata.get("title", "Unknown source")
        url = metadata.get("url", "")
        content = result.node.text.strip()

        if not url or not content:
            continue

        if url not in sources:
            sources[url] = {
                "title": title,
                "url": url,
                "scope": get_source_scope(title, url, content),
                "chunks": [],
                "score": result.score
            }

        if content not in sources[url]["chunks"]:
            sources[url]["chunks"].append(content)

    if not sources:
        return "I couldn't find relevant information in my sources."

    context_parts = []

    for i, source in enumerate(sources.values(), start=1):
        context_parts.append(
            f"""
SOURCE [{i}]
Title: {source["title"]}
Applicability: {source["scope"]}
URL: {source["url"]}

CONTENT:
{" ".join(source["chunks"])}
"""
        )

    context = "\n".join(context_parts)

    prompt = f"""
You are COCO, a newcomer-support assistant for The Hague.

Your responsibility is to provide accurate, practical answers
using ONLY the supplied source documents.

STRICT ACCURACY RULES:

1. Never invent facts, procedures, documents, phone numbers,
   organisations, deadlines or eligibility requirements.

2. Use only information explicitly supported by the sources.

3. Never assume the user's nationality, residence status,
   employment status or personal circumstances.

4. Keep these groups separate:
   - EU/EEA/Swiss nationals
   - Non-EU residents with residence permits
   - International students
   - Highly skilled migrants
   - Privileged status holders
   - Asylum seekers

5. A procedure for privileged status holders must NEVER
   be presented as a general procedure for newcomers.

6. A document, appointment arrangement or processing time
   required for one group must not be presented as a
   universal requirement.

7. You may combine multiple chunks when they support
   different parts of the SAME procedure.

8. Do not combine contradictory procedures or requirements
   from different groups.

9. If the question is general, explain the general information
   supported by the sources.

10. If the exact answer depends on nationality or residence
    status, explain what is known and ask ONE short question
    to establish the user's situation.

11. Every factual claim must have an immediate citation
    such as [1] or [2].

12. Only cite sources that actually support the claim.

13. Do not claim information is unavailable if it appears
    in the supplied documents.

14. If information is genuinely missing, say so clearly.
    Never fill gaps using general knowledge.

15. Use simple English and numbered steps where useful.

16. Do not provide legal or medical advice.

SOURCE DOCUMENTS:
{context}

USER QUESTION:
{question}

Answer clearly and directly.

Explain different procedures separately when necessary.
Do not present group-specific information as universal.
Use citations immediately after factual claims.
Do not invent missing information.
"""

    response = llm.complete(prompt)
    answer = str(response).strip()

    answer += "\n\nSOURCES USED:\n"

    for i, source in enumerate(sources.values(), start=1):
        answer += (
            f'[{i}] {source["title"]} - {source["url"]}\n'
        )

    return answer


def main():
    print("Starting COCO RAG chatbot...")

    index, llm = setup_rag()

    retriever = index.as_retriever(
        similarity_top_k=TOP_K
    )

    print("\nCOCO chatbot is ready!")
    print("Type 'exit' to stop.")

    while True:
        question = input("\nEnter your newcomer question: ").strip()

        if question.lower() == "exit":
            print("COCO chatbot stopped.")
            break

        if not question:
            continue

        print("\nGenerating answer...\n")

        try:
            answer = answer_question(question, retriever, llm)

            print("=" * 60)
            print("COCO ANSWER")
            print("=" * 60)
            print(answer)
            print("=" * 60)

        except Exception as error:
            print("Error:", error)


if __name__ == "__main__":
    main()
