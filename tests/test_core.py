from mkschema.core import infer_type, infer_format, infer, merge, merge_all, generate


def test_infer_type_by_value():
    assert infer_type(None) == "null"
    assert infer_type(True) == "boolean"
    assert infer_type(5) == "integer"
    assert infer_type(5.0) == "integer"  # value-based, so Node & Python agree
    assert infer_type(5.5) == "number"
    assert infer_type("x") == "string"
    assert infer_type([]) == "array"
    assert infer_type({}) == "object"


def test_infer_format():
    assert infer_format("2026-06-19T08:00:00Z") == "date-time"
    assert infer_format("2026-06-19") == "date"
    assert infer_format("a@b.co") == "email"
    assert infer_format("550e8400-e29b-41d4-a716-446655440000") == "uuid"
    assert infer_format("10.0.0.1") == "ipv4"
    assert infer_format("https://x.io/y") == "uri"
    assert infer_format("just a string") is None


def test_infer_format_uri_userinfo_and_datetime_anchor():
    assert infer_format("https://user@github.com/repo") == "uri"   # uri tried before email
    assert infer_format("https://user:pw@host.com/p") == "uri"
    assert infer_format("a@b.co") == "email"                       # plain email unaffected
    assert infer_format("2026-06-19T08:00:00.5+02:00") == "date-time"  # fractional + offset
    assert infer_format("2026-06-19T08:00:00 then junk") is None   # anchored: trailing junk rejected


def test_infer_object_required_sorted_recurse():
    assert infer({"b": 1, "a": "x"}) == {
        "type": "object",
        "properties": {"a": {"type": "string"}, "b": {"type": "integer"}},
        "required": ["a", "b"],
    }


def test_infer_array_items_merged():
    assert infer([1, 2, 3]) == {"type": "array", "items": {"type": "integer"}}
    assert infer([1, "x"]) == {"type": "array", "items": {"type": ["integer", "string"]}}
    assert infer([]) == {"type": "array"}


def test_infer_string_format():
    assert infer("2026-06-19") == {"type": "string", "format": "date"}


def test_merge_integer_number_collapses():
    assert merge({"type": "integer"}, {"type": "number"}) == {"type": "number"}


def test_merge_mixed_types_to_sorted_array():
    assert merge({"type": "string"}, {"type": "object", "properties": {}}) == {"type": ["object", "string"]}


def test_merge_objects_union_props_intersect_required():
    a = infer({"id": 1, "name": "x"})
    b = infer({"id": 2, "email": "a@b.co"})
    m = merge(a, b)
    assert sorted(m["properties"].keys()) == ["email", "id", "name"]
    assert m["required"] == ["id"]


def test_merge_string_format_only_when_agree():
    assert merge({"type": "string", "format": "date"}, {"type": "string", "format": "date"}) == {"type": "string", "format": "date"}
    assert merge({"type": "string", "format": "date"}, {"type": "string", "format": "email"}) == {"type": "string"}
    assert merge({"type": "string", "format": "date"}, {"type": "string"}) == {"type": "string"}


def test_merge_all_required_across_all_samples():
    m = merge_all([infer({"a": 1, "b": 2}), infer({"a": 1, "b": 2}), infer({"a": 1})])
    assert m["required"] == ["a"]
    assert sorted(m["properties"].keys()) == ["a", "b"]


def test_generate_wraps_and_orders():
    s = generate([{"n": 1}], title="Thing", id="https://x/s.json")
    assert list(s.keys()) == ["$schema", "$id", "title", "type", "properties", "required"]
    assert s["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert s["title"] == "Thing"
    assert s["$id"] == "https://x/s.json"
    assert s["properties"] == {"n": {"type": "integer"}}
