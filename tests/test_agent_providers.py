import unittest

from agent_runtime.providers import (
    ModelRequest,
    ModelResponse,
    ProviderError,
    ProviderRouter,
)


class FakeProvider:
    def __init__(self, provider_id, *, error=None, content="grounded response"):
        self.provider_id = provider_id
        self.error = error
        self.content = content
        self.calls = []

    def complete(self, request):
        self.calls.append(request)
        if self.error:
            raise self.error
        return ModelResponse(
            provider_id=self.provider_id,
            model=request.model,
            request_id=request.request_id,
            content=self.content,
            output_schema_version=request.output_schema_version,
            created_at="2026-12-20T00:00:00+00:00",
        )


class ProviderRouterTests(unittest.TestCase):
    def setUp(self):
        self.request = ModelRequest.create(
            [{"role": "user", "content": "Analyze supplied evidence"}],
            "openai",
            "test-model",
            timeout_seconds=2,
        )

    def test_routes_to_injected_provider(self):
        provider = FakeProvider("openai")
        response = ProviderRouter({"openai": provider}).complete(self.request)
        self.assertEqual(response.content, "grounded response")
        self.assertEqual(len(provider.calls), 1)
        self.assertEqual(provider.calls[0].timeout_seconds, 2)

    def test_fallback_only_after_transient_error(self):
        primary = FakeProvider("openai", error=ProviderError("temporary", transient=True))
        fallback = FakeProvider("ollama")
        response = ProviderRouter({"openai": primary, "ollama": fallback}).complete(
            self.request, fallback_provider_ids=("ollama",)
        )
        self.assertEqual(response.provider_id, "ollama")
        self.assertEqual(len(primary.calls), 1)
        self.assertEqual(len(fallback.calls), 1)

    def test_does_not_fallback_after_non_transient_error(self):
        primary = FakeProvider("openai", error=ProviderError("authentication rejected"))
        fallback = FakeProvider("ollama")
        with self.assertRaisesRegex(ProviderError, "authentication rejected"):
            ProviderRouter({"openai": primary, "ollama": fallback}).complete(
                self.request, fallback_provider_ids=("ollama",)
            )
        self.assertEqual(fallback.calls, [])

    def test_rejects_empty_response(self):
        provider = FakeProvider("openai", content="  ")
        with self.assertRaisesRegex(ProviderError, "empty content"):
            ProviderRouter({"openai": provider}).complete(self.request)

    def test_rejects_response_request_mismatch(self):
        class MismatchedProvider(FakeProvider):
            def complete(self, request):
                return ModelResponse(
                    provider_id=self.provider_id,
                    model=request.model,
                    request_id="wrong-request",
                    content="response",
                    output_schema_version=request.output_schema_version,
                    created_at="2026-12-20T00:00:00+00:00",
                )

        with self.assertRaisesRegex(ProviderError, "request_id mismatch"):
            ProviderRouter({"openai": MismatchedProvider("openai")}).complete(self.request)

    def test_rejects_duplicate_fallback_route(self):
        provider = FakeProvider("openai")
        with self.assertRaisesRegex(ValueError, "duplicates"):
            ProviderRouter({"openai": provider}).complete(
                self.request, fallback_provider_ids=("openai",)
            )

    def test_unavailable_provider_fails_closed(self):
        with self.assertRaisesRegex(ProviderError, "provider unavailable"):
            ProviderRouter({}).complete(self.request)


if __name__ == "__main__":
    unittest.main()
