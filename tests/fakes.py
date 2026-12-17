"""In-memory Hindsight substitute used by the offline store tests."""

from __future__ import annotations

from types import SimpleNamespace


class FakeHindsight:
    def __init__(self):
        self.calls: dict[str, list[dict]] = {}
        self.failures: dict[str, int] = {}
        self.recall_results = []
        self.reflect_response = None
        self.closed = False

    def _call(self, name: str, kwargs: dict):
        self.calls.setdefault(name, []).append(kwargs)
        if self.failures.get(name, 0) > 0:
            self.failures[name] -= 1
            raise RuntimeError("https://example.invalid/?api_key=test-hindsight-key-value")

    def create_bank(self, **kwargs):
        self._call("create_bank", kwargs)
        return SimpleNamespace()

    def retain(self, **kwargs):
        self._call("retain", kwargs)
        return SimpleNamespace(success=True, items_count=1)

    def retain_batch(self, **kwargs):
        self._call("retain_batch", kwargs)
        return SimpleNamespace(success=True, items_count=len(kwargs["items"]))

    def recall(self, **kwargs):
        self._call("recall", kwargs)
        return SimpleNamespace(results=list(self.recall_results))

    def reflect(self, **kwargs):
        self._call("reflect", kwargs)
        if self.reflect_response is not None:
            return self.reflect_response
        active_tags = kwargs.get("tags", [])
        return SimpleNamespace(
            text="A short reflection.",
            based_on=SimpleNamespace(
                memories=[
                    result("reflect-1", "Brand memory one.", tags=active_tags),
                    result("reflect-2", "Brand memory two.", tags=active_tags),
                ],
                mental_models=[],
                directives=[],
            ),
        )

    def delete_bank(self, **kwargs):
        self._call("delete_bank", kwargs)

    def close(self):
        self.closed = True


def result(item_id="memory-1", text="A memory.", tags=None):
    return SimpleNamespace(
        id=item_id,
        text=text,
        type="world",
        tags=tags,
        document_id=None,
        scores=None,
    )
