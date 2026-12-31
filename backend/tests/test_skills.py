import pytest

from app.agent import skills
from app.agent.commands import expand_command, list_commands
from app.agent.skills import SkillError, load_skills, model_skills, parse_skill


def write(root, name, front, body="Do the thing."):
    folder = root / name
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(f"---\n{front}\n---\n{body}\n")


def test_parse_reads_front_matter_and_body():
    s = parse_skill("demo", '---\nname: demo\ndescription: "Does it: carefully"\n---\n\nBody text.\n')
    assert (s.name, s.description, s.body) == ("demo", "Does it: carefully", "Body text.")
    assert s.user_invocable and s.model_invocable


def test_flags_are_read():
    s = parse_skill("demo", "---\nname: demo\ndescription: d\nuser-invocable: false\ndisable-model-invocation: true\n---\nB")
    assert not s.user_invocable and not s.model_invocable


def test_unknown_front_matter_keys_and_multiline_descriptions_are_accepted():
    s = parse_skill("demo", "---\nname: demo\ndescription: >\n  one\n  two\nlicense: MIT\nmetadata:\n  a: b\n---\nB")
    assert s.description == "one two"


@pytest.mark.parametrize("raw, message", [
    ("no front matter", "missing front matter"),
    ("---\nname: other\ndescription: d\n---\nB", "must equal the folder name"),
    ("---\nname: demo\n---\nB", "description is required"),
    ("---\nname: demo\ndescription: d\nuser-invocable: maybe\n---\nB", "must be true or false"),
    ("---\nname: demo\ndescription: [unclosed\n---\nB", "not valid YAML"),
    ("---\nname: demo\ndescription: " + "x" * 1025 + "\n---\nB", "longer than"),
])
def test_invalid_skills_are_rejected(raw, message):
    with pytest.raises(SkillError, match=message):
        parse_skill("demo", raw)


def test_folder_name_must_be_a_valid_name():
    with pytest.raises(SkillError, match="lowercase"):
        parse_skill("Demo_1", "---\nname: Demo_1\ndescription: d\n---\nB")


def test_a_broken_skill_is_skipped_and_the_others_still_load(tmp_path, caplog, monkeypatch):
    write(tmp_path, "good", "name: good\ndescription: fine")
    write(tmp_path, "bad", "name: wrong\ndescription: fine")
    (tmp_path / "no-file").mkdir()
    monkeypatch.setattr(skills, "SKILLS_DIR", tmp_path)
    assert set(load_skills()) == {"good"}
    assert "skipping skill bad" in caplog.text


def test_bundled_files_are_listed_and_readable_but_nothing_else(tmp_path, monkeypatch):
    write(tmp_path, "demo", "name: demo\ndescription: d")
    (tmp_path / "demo" / "formats.md").write_text("the format")
    (tmp_path / "demo" / "sub").mkdir()
    (tmp_path / "secret.txt").write_text("outside")
    monkeypatch.setattr(skills, "SKILLS_DIR", tmp_path)
    skill = load_skills()["demo"]
    assert skill.files == ("formats.md",)
    assert skills.read_bundled_file(skill, "formats.md") == "the format"
    for bad in ("../secret.txt", "SKILL.md", "sub", "missing.md"):
        with pytest.raises(KeyError):
            skills.read_bundled_file(skill, bad)


def test_user_only_and_model_only_skills(tmp_path, monkeypatch):
    write(tmp_path, "mine", "name: mine\ndescription: d\nuser-invocable: false", "Body.")
    write(tmp_path, "theirs", "name: theirs\ndescription: d\ndisable-model-invocation: true", "Body.")
    monkeypatch.setattr(skills, "SKILLS_DIR", tmp_path)
    assert [c["name"] for c in list_commands()] == ["theirs"] and expand_command("/mine") == "/mine"
    assert set(model_skills()) == {"mine"}


def test_a_new_skill_folder_becomes_a_command_and_a_model_skill(tmp_path, monkeypatch):
    write(tmp_path, "my-check", "name: my-check\ndescription: my own check", "Check it.")
    monkeypatch.setattr(skills, "SKILLS_DIR", tmp_path)
    assert list_commands() == [{"name": "my-check", "description": "my own check"}]
    assert expand_command("/my-check now") == "Check it.\n\nExtra instructions from the user: now"
    assert {n: (k.description, k.body) for n, k in model_skills().items()} == {"my-check": ("my own check", "Check it.")}


def test_the_shipped_skills_are_all_valid():
    folders = {p.parent.name for p in skills.SKILLS_DIR.glob("*/SKILL.md")}
    assert folders and folders == set(load_skills())


def test_links_are_not_followed_out_of_the_skills_directory(tmp_path, monkeypatch):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "SKILL.md").write_text("---\nname: linked\ndescription: d\n---\nB")
    (outside / "secret.md").write_text("secret")
    root = tmp_path / "skills"
    write(root, "demo", "name: demo\ndescription: d")
    (root / "linked").symlink_to(outside, target_is_directory=True)
    (root / "demo" / "link.md").symlink_to(outside / "secret.md")
    monkeypatch.setattr(skills, "SKILLS_DIR", root)
    assert set(load_skills()) == {"demo"}
    assert load_skills()["demo"].files == ()
