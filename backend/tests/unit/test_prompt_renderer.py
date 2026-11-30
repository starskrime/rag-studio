import pytest

from app.prompts import (
    SECURITY_BOUNDARIES,
    PromptError,
    PromptVersionData,
    check_template,
    render,
)

OK_USER = "{{section_path}} {{original_text}}"


def tpl(system: str = "Be exact.", user: str = OK_USER) -> dict[str, str]:
    return {"system": system, "user": user}


def codes(template: dict[str, str], purpose: str = "search_text") -> list[str]:
    return [i.code for i in check_template(purpose, template)]


@pytest.mark.parametrize(
    "user",
    [
        "{{ section_path }} {{original_text}}",
        "{{section_path}} {{original_text}} {{section_path}}",
        r"\frac{a}{b} {{section_path}} {{original_text}}",
        '{"k": 1} {{section_path}} {{original_text}}',
        "{{{section_path}}} {{original_text}}",
    ],
)
def test_grammar_accepts(user: str) -> None:
    """Closed placeholder grammar accepts spaces, repeats, LaTeX, JSON and triple braces."""
    assert codes(tpl(user=user)) == []


@pytest.mark.parametrize(
    ("bad", "position"),
    [
        ("{{ }}", 0),
        ("{{x.y}}", 0),
        ("{{1+1}}", 0),
        ("{{a}", 0),
        ("ab {{ cd", 3),
        ("ab }} cd", 3),
    ],
)
def test_grammar_rejects(bad: str, position: int) -> None:
    """Anything brace-pair-like that is not a valid placeholder is invalid_placeholder with its offset."""
    issues = check_template("search_text", tpl(user=bad + OK_USER))
    invalid = [i for i in issues if i.code == "invalid_placeholder"]
    assert invalid[0].position == position
    assert invalid[0].field == "user"


def test_unknown_placeholder_code() -> None:
    """A well-formed name outside the purpose registry is unknown_placeholder."""
    assert "unknown_placeholder" in codes(tpl(user=OK_USER + "{{nope}}"))


def test_missing_required_placeholder_code() -> None:
    """A required variable absent from both templates is missing_required_placeholder."""
    assert codes(tpl(user="{{section_path}}")) == ["missing_required_placeholder"]


def test_required_variable_may_sit_in_either_template() -> None:
    """Required variables count across both templates; trusted ones may sit in system."""
    assert codes(tpl(system="{{section_path}}", user="{{original_text}}")) == []


def test_untrusted_in_system_code() -> None:
    """An untrusted variable in the system template is untrusted_in_system."""
    assert "untrusted_in_system" in codes(tpl(system="{{original_text}}"))


def test_rubric_allowed_in_either_template() -> None:
    """The non-untrusted rubric is accepted in system and in user."""
    base = "{{question}} {{answer_criteria}} {{candidate_answer}}"
    assert codes({"system": "{{rubric}}", "user": base}, "eval_judge") == []
    assert codes({"system": "ok", "user": base + "{{rubric}}"}, "eval_judge") == []


def test_empty_and_whitespace_templates_rejected() -> None:
    """Blank system or user text is empty_template on that field."""
    issues = check_template("search_text", {"system": "", "user": "  \n"})
    assert [(i.code, i.field) for i in issues if i.code == "empty_template"] == [
        ("empty_template", "system"),
        ("empty_template", "user"),
    ]


def test_template_over_cap_rejected() -> None:
    """A template longer than the configured cap is template_too_long."""
    assert "template_too_long" in codes(tpl(system="x" * 20001))


def test_check_reports_all_issues_at_once() -> None:
    """Every problem is returned in one call, not just the first."""
    got = codes(tpl(system="{{original_text}} {{", user="{{nope}}"))
    assert {
        "untrusted_in_system",
        "invalid_placeholder",
        "unknown_placeholder",
        "missing_required_placeholder",
    } <= set(got)


def test_render_is_single_pass() -> None:
    """A value that looks like a placeholder stays literal."""
    out = render(version(), {"section_path": "{{original_text}}", "original_text": "o"})
    assert out["user"] == "{{original_text}} o"


@pytest.mark.parametrize("value", [r"\1", "$1", r"\g<0>"])
def test_render_keeps_backslashes_and_dollar(value: str) -> None:
    """Replacement-escape characters in values are inserted verbatim."""
    assert (
        render(version(), {"section_path": value, "original_text": "o"})["user"]
        == f"{value} o"
    )


def test_render_triple_braces() -> None:
    """{{{x}}} renders as an opening brace, the value and a closing brace."""
    v = version(user="{{{section_path}}} {{original_text}}")
    assert render(v, {"section_path": "S", "original_text": "o"})["user"] == "{S} o"


def test_render_ignores_unreferenced_variables() -> None:
    """Supplied names the template does not reference are dropped without error."""
    assert (
        render(version(), {"section_path": "s", "original_text": "o", "extra": "z"})[
            "user"
        ]
        == "s o"
    )


def test_render_missing_variable_raises() -> None:
    """A referenced variable that was not supplied raises missing_variable."""
    with pytest.raises(PromptError) as exc:
        render(version(), {"section_path": "s"})
    assert exc.value.code == "missing_variable"


def test_render_empty_optional_value_allowed() -> None:
    """An empty string is a valid value."""
    assert render(version(), {"section_path": "", "original_text": "o"})["user"] == " o"


def test_render_appends_boundary_after_blank_line() -> None:
    """The code-owned boundary closes system after one blank line."""
    out = render(version(), {"section_path": "s", "original_text": "o"})
    assert out["system"] == "Be exact.\n\n" + SECURITY_BOUNDARIES["search_text"]


def test_render_uses_stored_schema_not_live_registry() -> None:
    """A snapshot dict whose schema holds a variable the registry lacks still renders."""
    snapshot = {
        "purpose": "search_text",
        "template": tpl(user="{{legacy}} {{original_text}}"),
        "variable_schema": [
            {"name": "legacy", "required": False, "untrusted": False},
            {"name": "original_text", "required": True, "untrusted": True},
        ],
    }
    assert render(snapshot, {"legacy": "L", "original_text": "o"})["user"] == "L o"


def test_render_rejects_variable_missing_from_stored_schema() -> None:
    """A referenced name absent from the stored schema is unknown_variable."""
    snapshot = {
        "purpose": "search_text",
        "template": tpl(user="{{x}}"),
        "variable_schema": [],
    }
    with pytest.raises(PromptError) as exc:
        render(snapshot, {"x": "1"})
    assert exc.value.code == "unknown_variable"


def version(user: str = OK_USER) -> PromptVersionData:
    return PromptVersionData(
        id="v1",
        purpose="search_text",
        template=tpl(user=user),
        variable_schema=[
            {"name": "section_path", "required": True, "untrusted": False},
            {"name": "original_text", "required": True, "untrusted": True},
        ],
        content_hash="h",
    )
