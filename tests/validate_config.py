from pathlib import Path
import yaml

config = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
required_top_level = {"site", "app", "film_formats", "film_brands"}
missing = required_top_level - set(config)
assert not missing, f"Missing top-level config keys: {sorted(missing)}"

assert isinstance(config["app"].get("max_rolls"), int)
assert isinstance(config["app"].get("default_rolls"), int)
assert config["app"]["default_rolls"] <= config["app"]["max_rolls"]

format_values = set()
for item in config["film_formats"]:
    assert item["label"]
    assert item["value"] not in format_values, f"Duplicate format value: {item['value']}"
    format_values.add(item["value"])
    assert item["area_sqmm"] > 0

allowed_types = {"color", "bw", "slide"}
for brand in config["film_brands"]:
    assert brand["brand"]
    assert brand["films"], f"{brand['brand']} has no films"
    for film in brand["films"]:
        assert film["name"]
        assert isinstance(film["iso"], int) and film["iso"] > 0
        assert film["type"] in allowed_types, f"Unexpected film type: {film['type']}"
