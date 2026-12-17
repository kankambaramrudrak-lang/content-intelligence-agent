# Beginner's Complete Learning Guide (Document B)

Built up gradually. Each concept: plain explanation, example, where it appears in our project.

## 1. What is an API?
An API is a menu a program offers to other programs. You send a request ("create a memory bank called X") and get a response back, over the internet.
Example: asking Groq "answer this question" is an API request.
Where: `scripts/smoke_test.py` calls the Hindsight API and the Groq API.

## 2. What is an SDK / client library?
An SDK is code the service's makers wrote so you do not hand-craft raw internet requests. `pip install hindsight-client` gives us a `Hindsight` Python object with methods like `retain` and `recall`.
Where: `from hindsight_client import Hindsight` in `scripts/smoke_test.py`.
Why we checked signatures: a method's signature lists exactly what it accepts. We read the installed package instead of trusting blog posts, because docs and packages can differ by version.

## 3. What are environment variables and a .env file?
Secrets such as API keys must never be written inside code that goes to GitHub. A `.env` file keeps them on your machine; `.gitignore` tells Git never to upload it; `.env.example` shows the names with fake values.
Where: `.env.example`, `.gitignore`, `load_dotenv()` in the smoke test.

## 4. What is persistent memory, and what are retain / recall / reflect?
A normal chatbot forgets when the chat ends. Persistent memory stores facts outside the chat so later sessions can use them.
- Retain: save information ("Brand Alpha posts customer-story carousels").
- Recall: search the saved information for what is relevant to a question.
- Reflect: have the system reason over many memories to produce an answer or pattern with citations.
Where: steps [2], [3], [5] of `scripts/smoke_test.py`. The real design is in PLAN.md section 6.

## 5. What is a memory bank, and what is a tag?
A bank is a separate memory store. We use one bank per client brand so one brand's data cannot show up for another. Tags are labels on individual memories (like `brand:alpha`) used to filter results.
Where: `create_bank` and `tags=[...]` in the smoke test; step [4] tests that banks do not leak.

## 6. What is a smoke test?
The smallest possible test that checks "does the whole thing turn on?" before you build on top of it. If it fails, everything built after it would fail too.
Where: `scripts/smoke_test.py`. It stops at the first failure on purpose.

## 7. Why "the call worked" is not the same as "the test passed"
An API can answer "200 OK" and still hand back nothing useful. Our first test treated any answer as success and printed an empty reply. A good test checks the *content*, not just that no error was thrown.
Where: `scripts/groq_check.py` (`validate_reply`) and `tests/test_groq_check.py`.

## 8. Reasoning models and token budgets
Some LLMs (like `openai/gpt-oss-120b`) "think" first, and that thinking uses tokens from the same budget as the visible answer. If the budget is tiny, the model can run out while still thinking and show nothing. A token is a small chunk of text (roughly a short word or word-piece).
Where: `max_completion_tokens` and `reasoning_effort` in `scripts/smoke_test.py` step [6].

## 9. Closing resources
A network client keeps a connection open so repeat requests are fast. When the program ends, you must close it, like hanging up a phone. Otherwise Python warns "Unclosed client session". We close the Hindsight client explicitly instead of hiding the warning.
Where: `_cleanup` (an `ExitStack`) in `scripts/smoke_test.py`.

Coming later (written after the code exists): LLMs, prompts and context windows, tokens, embeddings and vector search, agents, JSON, frontend/backend, Streamlit, isolation, testing.
