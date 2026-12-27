"""RAG: retrieve the best chunks with hybrid search, answer only from them, and cite the sources."""
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery

from config import DEPLOYMENT, INDEX_NAME, embed, get_client, get_credential, require_search

search = SearchClient(require_search(), INDEX_NAME, get_credential())
llm = get_client()

SYSTEM = (
    "Answer using ONLY the numbered sources. Cite them like [1]. "
    "If the sources do not contain the answer, say you do not know. Be brief."
)


def retrieve(question: str, top: int = 3) -> list[dict]:
    vector = VectorizedQuery(vector=embed([question])[0], k_nearest_neighbors=top, fields="content_vector")
    results = search.search(search_text=question, vector_queries=[vector], select=["title", "content"], top=top,
                            query_type="semantic", semantic_configuration_name="semantic-config")
    return [{"title": r["title"], "content": r["content"]} for r in results]


def answer(question: str) -> str:
    sources = retrieve(question)
    # >>> SOLUTION: build a numbered context from the sources and call the chat model with SYSTEM, the context and the question
    context = "\n".join(f"[{i}] ({s['title']}) {s['content']}" for i, s in enumerate(sources, 1))
    response = llm.chat.completions.create(
        model=DEPLOYMENT,
        messages=[{"role": "system", "content": SYSTEM},
                  {"role": "user", "content": f"Sources:\n{context}\n\nQuestion: {question}"}],
        max_completion_tokens=800,
    )
    # <<< SOLUTION
    cited = ", ".join(f"[{i}] {s['title']}" for i, s in enumerate(sources, 1))
    return f"{response.choices[0].message.content.strip()}\n  sources: {cited}"


for question in [
    "How many days a week can I work from home and is internet paid?",
    "What is the meal allowance when traveling?",
    "What is the CEO's salary?",
]:
    print(f"Q: {question}\nA: {answer(question)}\n")
