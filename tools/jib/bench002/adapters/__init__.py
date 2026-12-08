"""Real-world adapters for Bench002Engine: answerer, raters, adjudicator, retrieval, references, CLI.
All network calls go through tools/ai/ask.py and are injectable (``caller``) so tests never hit the network."""
