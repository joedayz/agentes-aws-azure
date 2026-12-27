"""Chat with the agent. The shared `messages` list keeps context between questions."""
from agent import ask

QUESTIONS = [
    "What is the status of order 1001?",
    "How many vacation days do I have per year?",
    "Open a ticket: my invoice is wrong.",
    "And what was the first order I asked about, and is it still on its way?",
    "What is the CEO's salary?",
]

messages = []
for question in QUESTIONS:
    print(f"Q: {question}")
    print(f"A: {ask(messages, question)}\n")
