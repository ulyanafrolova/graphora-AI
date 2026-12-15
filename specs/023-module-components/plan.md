# Implementation Plan: Components that Follow the Project's Folders

**Branch**: `023-module-components` | **Spec**: [spec.md](spec.md)

Stacked on the local `demo-all` branch (020, 021, 022, graph-readability merged), because it changes the components
of 022 and the UI of #44/#49. The pull request targets `demo-all`; it is retargeted when those merge.

## Technical context

Backend `backend/src/graphora/graph/queries.py`: `_code_groups(code, root, weights)` becomes a folder walk
`_folder_groups`, falling back to the existing Louvain code for flat folders. Frontend: `names.ts`
(`componentLabels`), `ComponentPanel.tsx`, `elements.ts` (subfolder boxes as compound parents), `cy.ts` (layout of
the open component with its boxes), `style.ts`.

## Constitution check

- Deterministic: folders walked in sorted order, Louvain keeps its seed. ✔
- Facts by code: components stay a backend query; the UI only groups the paths it was given. ✔
- No format change of the graph; the components answer keeps its fields. ✔

## Design

```
groups(folder, files):
    own  = files directly in folder
    subs = files by next subfolder, sorted
    if len(files) <= 40: return [files named by common folder]
    if no sub has >= 3 files: return louvain(files) named folder · N
    result = []
    for sub with >= 3 files: result += groups(folder/sub, sub files)
    rest = own + files of subs with < 3 files
    if rest: result.append(rest named folder or ".")
```

A walk starts at each project folder (022); a single subfolder without own files is passed through by the
common-folder name.

UI labels: shortest suffix of the folder path (from the last meaningful folder backwards) that is unique.
Panel: subfolders relative to the component's common folder; depends-on / used-by lists from `links`.
Component level: compound nodes `box:<component>:<subfolder>` as parents of the files; the open component layout
runs fcose over files and boxes.
