"""Contract-test helpers: the OpenAPI file in /specs is the source of truth.

- assert_app_matches_spec: every operation in the spec is implemented, and nothing
  undocumented is exposed.
- validate_response: a response body matches the schema declared in the spec.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import jsonschema
import yaml
from fastapi import FastAPI
from fastapi.routing import APIRoute

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}
IGNORED_PATHS = {"/health"}


@lru_cache(maxsize=16)
def load_spec(path: str) -> dict:
    return yaml.safe_load(Path(path).read_text())


def spec_operations(spec: dict) -> set[tuple[str, str]]:
    ops = set()
    for path, item in spec.get("paths", {}).items():
        for method in item:
            if method in HTTP_METHODS and path not in IGNORED_PATHS:
                ops.add((method, path))
    return ops


def app_operations(app: FastAPI) -> set[tuple[str, str]]:
    ops = set()
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path not in IGNORED_PATHS:
            for method in route.methods:
                ops.add((method.lower(), route.path))
    return ops


def assert_app_matches_spec(app: FastAPI, spec_path: str) -> None:
    spec_ops = spec_operations(load_spec(spec_path))
    app_ops = app_operations(app)
    missing = sorted(spec_ops - app_ops)
    undocumented = sorted(app_ops - spec_ops)
    assert not missing, f"Operations in spec but not implemented: {missing}"
    assert not undocumented, f"Operations implemented but not in spec: {undocumented}"


def validate_response(spec_path: str, method: str, path: str, status: int, body) -> None:
    spec = load_spec(spec_path)
    try:
        response = spec["paths"][path][method]["responses"][str(status)]
    except KeyError as exc:
        raise AssertionError(f"Spec does not declare {method.upper()} {path} -> {status}") from exc
    if "$ref" in response:  # e.g. '#/components/responses/Error'
        node = spec
        for part in response["$ref"].lstrip("#/").split("/"):
            node = node[part]
        response = node
    schema = response.get("content", {}).get("application/json", {}).get("schema")
    if schema is None:
        return
    root = {**schema, "components": spec.get("components", {})}
    jsonschema.Draft202012Validator(root).validate(body)
