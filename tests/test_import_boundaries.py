"""import-linter checks only the packages that pyproject.toml lists."""

import tomllib

import harness


def test_every_package_is_held_to_the_import_boundaries():
    packages = {
        init.parent.name
        for pattern in ["*/src/*/__init__.py", "suppliers/*/src/*/__init__.py"]
        for init in harness.ROOT.glob(pattern)
    }
    pyproject = tomllib.loads((harness.ROOT / "pyproject.toml").read_text())
    linter = pyproject["tool"]["importlinter"]
    contracts = linter["contracts"]
    [independence] = [c for c in contracts if c["type"] == "independence"]
    [contract_only] = [c for c in contracts if c.get("source_modules") == ["contract"]]

    assert set(linter["root_packages"]) == packages
    assert set(independence["modules"]) == packages - {"contract"}
    assert set(contract_only["forbidden_modules"]) == packages - {"contract"}
