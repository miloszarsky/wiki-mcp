import pytest

from wiki_mcp.guards import GuardError, check_text, check_writable, summary

NS = ["navody", "projekty", "poznamky"]


def test_namespace_allowed():
    assert check_writable("navody:linux:acl", NS) == "navody:linux:acl"


def test_namespace_denied():
    for bad in ["start", "wiki:syntax", "sidebar", "", ":", "other:x"]:
        with pytest.raises(GuardError):
            check_writable(bad, NS)


def test_id_normalized():
    assert check_writable(":Poznamky/Todo", NS) == "poznamky:todo"


def test_empty_text_refused():
    for t in ["", "   \n\t"]:
        with pytest.raises(GuardError):
            check_text(t)


@pytest.mark.parametrize("text,kind", [
    ("token glpat-ABCDEFGHIJKLMNOPQRST12", "GitLab"),
    ("key AKIAR3J65UX7MEAUYQD7", "AWS"),
    ("-----BEGIN OPENSSH PRIVATE KEY-----\nabc", "private key"),
    ("ghp_" + "a" * 36, "GitHub"),
    ("xoxb-123-abc", "Slack"),
    ("password=Sup3rS3cretValue", "password"),
    ("heslo: ghjqI7V9x4OaCH8Qmn", "password"),
    ('TOKEN="abcdefghijkl"', "password"),
])
def test_secret_refused(text, kind):
    with pytest.raises(GuardError) as e:
        check_text("# T\n" + text)
    assert kind.lower() in str(e.value).lower()
    assert text.split()[-1][-6:] not in str(e.value)


def test_placeholder_allowed():
    check_text("# T\npassword=<HESLO>\nheslo: <HESLO>\n--password <TOKEN>\nexport TOKEN=$(cat file)")


def test_summary_prefix():
    assert summary("  fix typo ") == "[mcp] fix typo"
    assert len(summary("x" * 500)) == 255
