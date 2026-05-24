from fastapi.testclient import TestClient

from app.main import app
from app.repair import MAX_INPUT_BYTES

client = TestClient(app)


def repair_payload(code: str, language: str = "python", indent_size: int = 4) -> dict:
    return {
        "code": code,
        "language": language,
        "indent_style": "spaces",
        "indent_size": indent_size,
    }


def auto_payload(code: str) -> dict:
    return {"code": code}


def test_health_works():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_empty_code_rejected():
    response = client.post("/repair", json=repair_payload("   \n\t"))

    assert response.status_code == 422
    assert "empty" in str(response.json()["detail"]).lower()


def test_unsupported_language_rejected():
    response = client.post("/repair", json=repair_payload("print('x')", "ruby"))

    assert response.status_code == 422
    assert "unsupported" in str(response.json()["detail"]).lower()


def test_invalid_indent_style_rejected():
    response = client.post(
        "/repair",
        json={
            "code": 'print("hi")',
            "language": "python",
            "indent_style": "dots",
            "indent_size": 4,
        },
    )

    assert response.status_code == 422


def test_invalid_indent_size_range_rejected():
    response = client.post(
        "/repair",
        json={
            "code": 'print("hi")',
            "language": "python",
            "indent_style": "spaces",
            "indent_size": 12,
        },
    )

    assert response.status_code == 422


def test_unsupported_space_indent_size_rejected():
    response = client.post(
        "/repair",
        json={
            "code": 'print("hi")',
            "language": "python",
            "indent_style": "spaces",
            "indent_size": 3,
        },
    )

    assert response.status_code == 400
    assert "indent_size" in response.json()["detail"]


def test_oversized_input_rejected():
    response = client.post("/repair", json=repair_payload("x" * (MAX_INPUT_BYTES + 1)))

    assert response.status_code == 413
    assert "maximum" in response.json()["detail"].lower()


def test_repair_api_works_with_code_only():
    response = client.post("/repair", json=auto_payload('def hello():\nprint("hi")'))

    assert response.status_code == 200
    data = response.json()
    assert data["detected_language"] == "python"
    assert data["indent_style"] == "spaces"
    assert data["indent_size"] == 4
    assert data["language_confidence"] > 0
    assert data["indentation_confidence"] > 0
    assert data["language_detection_reason"]
    assert data["indentation_detection_reason"]


def test_repair_api_still_accepts_manual_overrides():
    response = client.post(
        "/repair",
        json={
            "code": 'function test(){\nconsole.log("hi");\n}',
            "language": "javascript",
            "indent_style": "spaces",
            "indent_size": 4,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["detected_language"] == "javascript"
    assert data["language_confidence"] == 100
    assert data["indentation_confidence"] == 100
    assert '    console.log("hi");' in data["repaired_code"]


def test_detects_python_language():
    response = client.post("/repair", json=auto_payload('def hello():\nprint("hi")'))

    assert response.status_code == 200
    assert response.json()["detected_language"] == "python"


def test_detects_javascript_language():
    code = 'function test(){\nconsole.log("hi");\n}'

    response = client.post("/repair", json=auto_payload(code))

    assert response.status_code == 200
    assert response.json()["detected_language"] == "javascript"


def test_detects_typescript_language():
    code = "interface User {\nname: string;\n}\nconst user: User = { name: 'Ada' };"

    response = client.post("/repair", json=auto_payload(code))

    assert response.status_code == 200
    assert response.json()["detected_language"] == "typescript"


def test_detects_typescript_heavy_sample_before_javascript():
    code = """interface User {
name: string;
role: "admin" | "student";
permissions: string[];
}

type CardRenderer = ReturnType<typeof createRenderer>;

class UserCard {
private rootId: string;

render(users: User[]): void {
const activeUsers: User[] = users.filter((user: User) => user.role === "admin");
console.log(activeUsers);
}
}"""

    response = client.post("/repair", json=auto_payload(code))

    assert response.status_code == 200
    data = response.json()
    assert data["detected_language"] == "typescript"
    assert "Detected TypeScript" in data["language_detection_reason"]
    assert "interface" in data["language_detection_reason"]
    assert "ReturnType" in data["language_detection_reason"]


def test_plain_javascript_still_detects_javascript():
    code = """function renderCard(card) {
const element = document.createElement("article");
element.innerHTML = `
<h2>${card.title}</h2>
<p>Status: ${card.status}</p>
`;
console.log(card.status);
return element;
}"""

    response = client.post("/repair", json=auto_payload(code))

    assert response.status_code == 200
    assert response.json()["detected_language"] == "javascript"


def test_detects_html_language():
    code = "<main>\n<section>\n<p>Hello</p>\n</section>\n</main>"

    response = client.post("/repair", json=auto_payload(code))

    assert response.status_code == 200
    assert response.json()["detected_language"] == "html"


def test_detects_json_language():
    response = client.post("/repair", json=auto_payload('{"a":1,"b":2}'))

    assert response.status_code == 200
    assert response.json()["detected_language"] == "json"


def test_detects_cpp_language():
    code = "#include <iostream>\nint main(){\nstd::cout << \"hi\";\n}"

    response = client.post("/repair", json=auto_payload(code))

    assert response.status_code == 200
    assert response.json()["detected_language"] == "cpp"


def test_detects_csharp_language():
    code = "using System;\npublic class App {\nstatic void Main(){\nConsole.WriteLine(\"hi\");\n}\n}"

    response = client.post("/repair", json=auto_payload(code))

    assert response.status_code == 200
    assert response.json()["detected_language"] == "csharp"


def test_uncertain_language_returns_warning():
    response = client.post("/repair", json=auto_payload("plain text\nmore plain text"))

    assert response.status_code == 200
    data = response.json()
    assert data["detected_language"] == "plain"
    assert "Language detection is uncertain. Repair was applied using generic indentation rules." in data["warnings"]


def test_indentation_detection_detects_tabs():
    response = client.post("/repair", json=auto_payload("def hello():\n\tprint('hi')"))

    assert response.status_code == 200
    data = response.json()
    assert data["indent_style"] == "tabs"
    assert data["indent_size"] == 1


def test_indentation_detection_detects_2_spaces():
    code = 'function test(){\n  console.log("hi");\n}'

    response = client.post("/repair", json=auto_payload(code))

    assert response.status_code == 200
    data = response.json()
    assert data["indent_style"] == "spaces"
    assert data["indent_size"] == 2


def test_indentation_detection_detects_4_spaces():
    response = client.post("/repair", json=auto_payload("def hello():\n    print('hi')"))

    assert response.status_code == 200
    data = response.json()
    assert data["indent_style"] == "spaces"
    assert data["indent_size"] == 4


def test_indentation_detection_defaults_reasonably_when_uncertain():
    response = client.post("/repair", json=auto_payload('def hello():\nprint("hi")'))

    assert response.status_code == 200
    data = response.json()
    assert data["detected_language"] == "python"
    assert data["indent_style"] == "spaces"
    assert data["indent_size"] == 4
    assert "defaulted to 4 spaces" in data["indentation_detection_reason"]


def test_python_indents_after_colon():
    code = 'def hello():\nprint("hi")\nif True:\nprint("yes")'

    response = client.post("/repair", json=repair_payload(code))

    assert response.status_code == 200
    data = response.json()
    assert data["repaired_code"] == 'def hello():\n    print("hi")\n    if True:\n        print("yes")'
    assert data["ambiguous_blocks"] > 0


def test_python_dedents_else_elif_except_finally():
    code = "try:\nrun()\nexcept Exception:\nrecover()\nfinally:\ncleanup()"

    response = client.post("/repair", json=repair_payload(code))

    assert response.status_code == 200
    repaired = response.json()["repaired_code"].splitlines()
    assert repaired[0] == "try:"
    assert repaired[1] == "    run()"
    assert repaired[2] == "except Exception:"
    assert repaired[3] == "    recover()"
    assert repaired[4] == "finally:"
    assert repaired[5] == "    cleanup()"


def test_python_dedents_else_and_elif():
    code = "if value:\nprint(value)\nelif fallback:\nprint(fallback)\nelse:\nprint('missing')"

    response = client.post("/repair", json=repair_payload(code))

    assert response.status_code == 200
    repaired = response.json()["repaired_code"].splitlines()
    assert repaired[2] == "elif fallback:"
    assert repaired[3] == "    print(fallback)"
    assert repaired[4] == "else:"
    assert repaired[5] == "    print('missing')"


def test_python_detects_ambiguous_structure():
    code = "if ready:\nrun()\nfinish()"

    response = client.post("/repair", json=repair_payload(code))

    assert response.status_code == 200
    data = response.json()
    assert data["ambiguous_blocks"] >= 1
    assert any("Python indentation is semantic" in warning for warning in data["warnings"])


def test_python_preserves_comments_and_blank_lines():
    code = "def build():\n# keep this\n\nreturn 1"

    response = client.post("/repair", json=repair_payload(code))

    assert response.status_code == 200
    repaired = response.json()["repaired_code"].splitlines()
    assert repaired[1] == "    # keep this"
    assert repaired[2] == ""
    assert repaired[3] == "    return 1"


def test_python_mixed_tabs_spaces_warning():
    code = "def hello():\n\tprint('tab')\n  print('space')"

    response = client.post("/repair", json=repair_payload(code))

    assert response.status_code == 200
    warnings = response.json()["warnings"]
    assert "Mixed tabs and spaces detected." in warnings


def test_braces_repairs_nested_braces():
    code = 'function test(){\nconsole.log("hi");\nif(true){\nconsole.log("yes");\n}\n}'

    response = client.post("/repair", json=repair_payload(code, "javascript"))

    assert response.status_code == 200
    assert response.json()["repaired_code"] == (
        'function test(){\n'
        '    console.log("hi");\n'
        "    if(true){\n"
        '        console.log("yes");\n'
        "    }\n"
        "}"
    )


def test_braces_handles_else_on_same_line():
    code = "if (ready) {\nrun();\n} else {\nwait();\n}"

    response = client.post("/repair", json=repair_payload(code, "typescript"))

    assert response.status_code == 200
    repaired = response.json()["repaired_code"].splitlines()
    assert repaired[2] == "} else {"
    assert repaired[3] == "    wait();"


def test_braces_handles_switch_case_default():
    code = "switch(x){\ncase 1:\nrun();\nbreak;\ndefault:\nstop();\n}"

    response = client.post("/repair", json=repair_payload(code, "java"))

    assert response.status_code == 200
    repaired = response.json()["repaired_code"].splitlines()
    assert repaired[1] == "    case 1:"
    assert repaired[2] == "        run();"
    assert repaired[4] == "    default:"
    assert repaired[5] == "        stop();"


def test_braces_preserves_comments():
    code = "if (ready) {\n// keep\nrun();\n}"

    response = client.post("/repair", json=repair_payload(code, "csharp"))

    assert response.status_code == 200
    assert "    // keep" in response.json()["repaired_code"]


def test_braces_keeps_template_literal_content_compact():
    code = """function render(card){
element.innerHTML = `
<h2>${card.title}</h2>
<p>Status: ${card.status}</p>
<p>Permissions: ${card.permissions.join(", ")}</p>
`;
return element;
}"""

    response = client.post(
        "/repair",
        json={
            "code": code,
            "language": "typescript",
            "indent_style": "spaces",
            "indent_size": 2,
        },
    )

    assert response.status_code == 200
    repaired = response.json()["repaired_code"].splitlines()
    assert "Preserved multiline template literal indentation" in response.json()["summary"]
    assert repaired[1] == "  element.innerHTML = `"
    assert repaired[2] == "  <h2>${card.title}</h2>"
    assert repaired[3] == "  <p>Status: ${card.status}</p>"
    assert repaired[4] == '  <p>Permissions: ${card.permissions.join(", ")}</p>'
    assert repaired[5] == "  `;"
    assert repaired[5][:2] == repaired[1][:2]
    assert all(not line.startswith("      <") for line in repaired)


def test_braces_aligns_template_literal_closing_backtick_to_assignment():
    code = """element.innerHTML = `
<h2>${card.title}</h2>
<p>Status: ${card.status}</p>
<p>Permissions: ${card.permissions.join(", ")}</p>
      `;"""

    response = client.post(
        "/repair",
        json={
            "code": code,
            "language": "typescript",
            "indent_style": "spaces",
            "indent_size": 2,
        },
    )

    assert response.status_code == 200
    repaired = response.json()["repaired_code"].splitlines()
    assert "Preserved multiline template literal indentation" in response.json()["summary"]
    assert repaired == [
        "element.innerHTML = `",
        "  <h2>${card.title}</h2>",
        "  <p>Status: ${card.status}</p>",
        '  <p>Permissions: ${card.permissions.join(", ")}</p>',
        "`;",
    ]


def test_html_indents_nested_tags():
    code = "<div>\n<span>\nHello\n</span>\n</div>"

    response = client.post("/repair", json=repair_payload(code, "html", 2))

    assert response.status_code == 200
    assert response.json()["repaired_code"] == "<div>\n  <span>\n    Hello\n  </span>\n</div>"


def test_xml_handles_closing_and_self_closing_tags():
    code = "<root>\n<item />\n<child>\ntext\n</child>\n</root>"

    response = client.post("/repair", json=repair_payload(code, "xml"))

    assert response.status_code == 200
    repaired = response.json()["repaired_code"].splitlines()
    assert repaired[1] == "    <item />"
    assert repaired[4] == "    </child>"


def test_html_handles_void_tags():
    code = "<div>\n<img src=\"x.png\">\n<br>\n<span>Text</span>\n</div>"

    response = client.post("/repair", json=repair_payload(code, "html"))

    assert response.status_code == 200
    repaired = response.json()["repaired_code"].splitlines()
    assert repaired[1] == "    <img src=\"x.png\">"
    assert repaired[2] == "    <br>"


def test_valid_json_pretty_indented():
    response = client.post("/repair", json=repair_payload('{"a":1,"b":{"c":2}}', "json", 2))

    assert response.status_code == 200
    data = response.json()
    assert data["repaired_code"] == '{\n  "a": 1,\n  "b": {\n    "c": 2\n  }\n}'
    assert "Valid JSON formatted successfully" in data["summary"]


def test_invalid_json_returns_warning_and_skips_repair():
    response = client.post("/repair", json=repair_payload('{"a":1,}', "json"))

    assert response.status_code == 200
    data = response.json()
    assert data["repaired_code"] == '{"a":1,}'
    assert "Invalid JSON. CodeAlign cannot repair invalid JSON structure safely." in data["warnings"]


def test_large_multiline_input_handles_without_failure():
    code = "function run(){\n" + "\n".join("console.log(i);" for _ in range(3000)) + "\n}"

    response = client.post("/repair", json=repair_payload(code, "javascript"))

    assert response.status_code == 200
    data = response.json()
    assert data["original_line_count"] == 3002
    assert data["repaired_line_count"] == 3002
