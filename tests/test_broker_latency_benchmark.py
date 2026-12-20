from akhand_arth.broker_latency_benchmark import (
    LatencySample,
    measure_read_only_get,
    percentile,
    summarize,
)


def test_percentile_interpolates_and_empty_returns_none():
    assert percentile([10.0, 20.0, 30.0], 50) == 20.0
    assert percentile([10.0, 20.0, 30.0], 75) == 25.0
    assert percentile([], 50) is None


def test_percentile_rejects_out_of_range():
    try:
        percentile([1.0], 101)
    except ValueError as exc:
        assert "between 0 and 100" in str(exc)
    else:
        raise AssertionError("invalid percentile must fail")


def test_summary_reports_tail_latency_and_errors():
    result = summarize(
        [
            LatencySample(10.0, 200, None),
            LatencySample(20.0, 200, None),
            LatencySample(25.0, 429, "rate limited"),
            LatencySample(30.0, 503, "server error"),
            LatencySample(40.0, None, "TimeoutError"),
        ]
    )
    assert result.sample_count == 5
    assert result.success_count == 2
    assert result.error_count == 3
    assert result.p50_ms == 15.0
    assert result.max_ms == 20.0


def test_read_only_get_uses_get_and_collects_observations():
    calls = []

    def fake_get(url, *, request_headers, timeout):
        calls.append((url, request_headers, timeout))
        return 200

    samples = measure_read_only_get(
        "https://broker.example.test/health",
        headers={"Authorization": "Bearer test-only"},
        runs=3,
        interval_seconds=0,
        request_get=fake_get,
    )
    assert len(samples) == 3
    assert all(sample.status_code == 200 for sample in samples)
    assert len(calls) == 3
    assert all(call[0].endswith("/health") for call in calls)


def test_read_only_get_rejects_non_https_and_invalid_run_count():
    for kwargs in (
        {"url": "http://broker.example.test/health"},
        {"url": "https://broker.example.test/health", "runs": 0},
    ):
        try:
            url = kwargs.pop("url")
            measure_read_only_get(url, **kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError("unsafe endpoint configuration must fail")
