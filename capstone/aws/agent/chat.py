"""Chat with the capstone agent. `python chat.py --demo` runs a scripted conversation."""
import sys

from support import call_counts, clean, make_supervisor, specialists_used

DEMO = [
    "Where is order 1002?",
    "And how many days a week can I work from home?",
    "Open a ticket: the invoice for that order is wrong.",
    "Which stock should I buy this week?",
]


def main() -> None:
    supervisor = make_supervisor()  # one object = one conversation with memory
    counts: dict[str, int] = {}
    questions = DEMO if "--demo" in sys.argv else iter(lambda: input("you> "), "exit")
    for question in questions:
        if "--demo" in sys.argv:
            print(f"you> {question}")
        result = supervisor(question)
        used = specialists_used(result, counts)
        counts = call_counts(result)
        print(f"     [{', '.join(used) or 'no specialist'} | stop={result.stop_reason}]")
        print(f"agent> {clean(result)}\n")


if __name__ == "__main__":
    main()
