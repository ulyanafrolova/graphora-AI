# Implementation Plan: TypeScript Project References

**Branch**: `021-tsconfig-references` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md)

## Summary

`resolve/tsconfig.py` `Configs.for_file` finds the nearest config as today. If that config has `references`, the
first referenced config whose `files`/`include`/`exclude` covers the file supplies the options (its `extends`
chain included). Glob matching is a small regex translation. `js-resolver` goes to 0.3.0.

## Constitution Check

| Principle | Check |
|---|---|
| I. Never execute | Pass. Configs parsed as JSONC; no `tsc`, no Node. |
| II. Deterministic | Pass. References in file order; first match wins. |
| IV. Honest confidence | Pass. `resolved` only when the alias target file exists, as today. |
| VIII. Golden tests | Pass. New hand-written `ts-vite-references`; existing fixtures unchanged. |

## Source Code

```text
backend/src/graphora/resolve/tsconfig.py   references, coverage of include/files/exclude, for_file
backend/src/graphora/resolve/js.py         RESOLVER_VERSION 0.3.0
backend/tests/unit/test_tsconfig.py        references cases
backend/tests/unit/extractor_versions.json js-resolver@0.3.0
fixtures/repos/ts-vite-references/         repo/ + expected.json (hand-written)
```
