"""Compare keyword, vector, hybrid and hybrid + semantic ranking on the same questions."""
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery

from config import INDEX_NAME, embed, get_credential, require_search

search = SearchClient(require_search(), INDEX_NAME, get_credential())
SELECT = ["title", "content"]

QUESTIONS = [
    "How many holidays am I entitled to annually?",        # no shared words with "vacation" or "paid time off"
    "reimbursement for dinner when on a business trip",     # the document says "meals" and "traveling"
    "my laptop was stolen, what do I do",                   # keyword and vector disagree; the reranker decides
]


def show(label: str, results) -> None:
    rows = [(r["title"], r.get("@search.reranker_score") or r["@search.score"]) for r in results]
    print(f"  {label:<18}", " | ".join(f"{t} ({s:.2f})" for t, s in rows) or "no results")


for question in QUESTIONS:
    print(f"\n{question}")
    vector = VectorizedQuery(vector=embed([question])[0], k_nearest_neighbors=3, fields="content_vector")

    # >>> SOLUTION: run the four modes: keyword (search_text only), vector (vector_queries only), hybrid (both) and hybrid with query_type="semantic"
    show("keyword", search.search(search_text=question, select=SELECT, top=3))
    show("vector", search.search(search_text=None, vector_queries=[vector], select=SELECT, top=3))
    show("hybrid", search.search(search_text=question, vector_queries=[vector], select=SELECT, top=3))
    show("hybrid+semantic", search.search(search_text=question, vector_queries=[vector], select=SELECT, top=3,
                                          query_type="semantic", semantic_configuration_name="semantic-config"))
    # <<< SOLUTION

print("\nFilter by category + hybrid:")
vector = VectorizedQuery(vector=embed(["how long do I have to file it"])[0], k_nearest_neighbors=3, fields="content_vector")
show("expenses only", search.search(search_text="how long do I have to file it", vector_queries=[vector],
                                    filter="category eq 'expenses'", select=SELECT, top=3))
