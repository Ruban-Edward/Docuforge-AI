import pytest

from app.services.mapping import (
    SYSTEM_PROMPT,
    MappingError,
    SectionSpec,
    _normalise,
    map_content,
    quote_in_source,
)
from tests.fakes import FakeProvider, section

SPECS = [
    SectionSpec("overview", "Task Overview", "Short summary", True, "text"),
    SectionSpec("testing", "Testing", "How it was verified", True, "text"),
    SectionSpec("risks", "Risks", "Known risks", False, "list"),
]

SOURCE = """# Cache fix

Users saw stale prices for up to an hour.

## QA

- Ran the “price refresh” integration suite, all green.
- Load-tested at 500 rps on staging."""


async def test_maps_sections_in_template_order_and_fills_gaps():
    provider = FakeProvider(
        {
            "sections": [
                section("testing", "Integration suite passed.", ["Ran the “price refresh” integration suite, all green."]),
                section("overview", "Fixes stale prices.", ["Users saw stale prices for up to an hour."]),
                section("bogus_key", "ignored", ["Users saw stale prices"]),
                section("overview", "duplicate, ignored", ["Users saw stale prices"]),
                # "risks" omitted entirely
            ],
            "unmapped_content": ["  Mentions a load test.  ", ""],
        }
    )
    outcome = await map_content(provider, SOURCE, SPECS)

    assert [s.key for s in outcome.sections] == ["overview", "testing", "risks"]
    overview, testing, risks = outcome.sections
    assert overview.found and overview.content == "Fixes stale prices." and overview.order_index == 0
    assert testing.found and testing.confidence == "high" and testing.evidence_verified is True
    assert not risks.found and risks.content is None and risks.evidence == []
    assert outcome.unmapped_content == ["Mentions a load test."]
    assert any("risks" in w for w in outcome.warnings)  # omitted section is reported
    assert outcome.usage.input_tokens == 100


async def test_found_without_content_counts_as_missing():
    provider = FakeProvider(
        {"sections": [{**section("overview", "x", ["Users saw stale prices"]), "content": "   "}], "unmapped_content": []}
    )
    outcome = await map_content(provider, SOURCE, SPECS)
    assert outcome.sections[0].found is False


async def test_fabricated_evidence_is_flagged_and_downgraded():
    provider = FakeProvider(
        {
            "sections": [
                section("overview", "Fixes stale prices.", ["Users saw stale prices for up to an hour."]),
                section("risks", "- Cache stampede under load", ["Risk of cache stampede when keys expire"]),
            ],
            "unmapped_content": [],
        }
    )
    outcome = await map_content(provider, SOURCE, SPECS)
    risks = outcome.sections[2]
    assert risks.found  # kept for the user to judge...
    assert risks.evidence_verified is False and risks.confidence == "low"  # ...but clearly flagged
    assert any("Risks" in w and "check" in w for w in outcome.warnings)


async def test_found_section_with_no_evidence_is_unverified():
    provider = FakeProvider({"sections": [section("overview", "Fixes stale prices.", [])], "unmapped_content": []})
    outcome = await map_content(provider, SOURCE, SPECS)
    assert outcome.sections[0].evidence_verified is False
    assert outcome.sections[0].confidence == "low"


async def test_repeated_section_title_is_stripped_from_content():
    provider = FakeProvider(
        {"sections": [section("testing", "## Testing\nSuite passed.", ["Load-tested at 500 rps on staging."])], "unmapped_content": []}
    )
    outcome = await map_content(provider, SOURCE, SPECS)
    assert outcome.sections[1].content == "Suite passed."


async def test_retries_once_on_malformed_output_and_sums_usage():
    provider = FakeProvider(
        "not json",
        {"sections": [section("overview", "ok", ["Users saw stale prices"])], "unmapped_content": []},
    )
    outcome = await map_content(provider, SOURCE, SPECS)
    assert len(provider.calls) == 2
    assert outcome.usage.input_tokens == 200 and outcome.usage.output_tokens == 100


async def test_gives_up_after_two_malformed_outputs():
    provider = FakeProvider("not json", {"sections": "wrong shape"})
    with pytest.raises(MappingError) as exc:
        await map_content(provider, SOURCE, SPECS)
    assert exc.value.usage.input_tokens == 200  # tokens spent are still reported


async def test_prompt_and_schema_carry_the_template():
    provider = FakeProvider({"sections": [], "unmapped_content": []})
    await map_content(provider, SOURCE, SPECS)
    call = provider.calls[0]
    assert call["system"] == SYSTEM_PROMPT
    assert "key: risks | title: Risks | type: list | required: no" in call["prompt"]
    assert "description: How it was verified" in call["prompt"]
    assert f"<source_document>\n{SOURCE}\n</source_document>" in call["prompt"]
    keys_enum = call["json_schema"]["properties"]["sections"]["items"]["properties"]["section_key"]["enum"]
    assert keys_enum == ["overview", "testing", "risks"]


@pytest.mark.parametrize(
    "quote, expected",
    [
        ("Users saw stale prices for up to an hour.", True),
        ("users  saw STALE prices", True),  # case and whitespace
        ('Ran the "price refresh" integration suite', True),  # straight vs curly quotes
        ("- Load-tested at 500 rps on staging.", True),  # list marker
        ("Users saw ... up to an hour", True),  # ellipsis for omitted text
        ("Users saw stale prices for a day", False),  # altered fact
        ("Users", False),  # too short to mean anything
        ("", False),
    ],
)
def test_quote_in_source(quote, expected):
    assert quote_in_source(quote, _normalise(SOURCE)) is expected
