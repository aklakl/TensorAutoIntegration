# TensorAutoIntegration

> **Author:** Ming Li \<mingli19850915@gmail.com\>

Monorepo for TensorAuto integration tools. Each sub-project lives in its own directory with independent code, tests, and documentation.

## Repository Structure

```
TensorAutoIntegration/
├── .github/
│   └── workflows/
│       ├── _python-test.yml              # Reusable workflow template
│       └── <subproject>-<workflow>.yml    # Per-project caller workflows
├── TensorAutoBuildMap/                    # Sub-project: Map building tools
│   ├── .ci/
│   │   └── test.sh                       # Project-specific CI scripts
│   ├── docs/
│   ├── upload_postprocessed_rtk_to_s3.py
│   └── ...
├── <FutureProject>/                       # Add more sub-projects here
│   └── .ci/
│       └── test.sh
└── MONOREPO_DOC_EN.md
```

## Sub-Projects

| Directory | Description | CI Workflow |
|-----------|-------------|-------------|
| `TensorAutoBuildMap/` | Automation tools for the Tensor US map building pipeline | `buildmap-test.yml` |

## CI / GitHub Actions

### Architecture

The CI system uses a **reusable workflow** pattern to keep things DRY:

```
.github/workflows/
├── _python-test.yml            ← Reusable template (shared logic)
├── buildmap-test.yml           ← Caller for TensorAutoBuildMap
└── newproject-test.yml         ← Caller for a future project
```

Each sub-project can also store project-specific CI scripts in its own `.ci/` directory:

```
TensorAutoBuildMap/
└── .ci/
    └── test.sh                 ← Project-owned test script
```

- **`_python-test.yml`** — Reusable template handling Python setup, dependency install, and test execution. Accepts parameters: `project_dir`, `python_versions`, `test_command`, `ci_script`.
- **`<subproject>-<workflow>.yml`** — Thin caller workflow per sub-project. Only contains trigger config and parameters.
- **`<subproject>/.ci/`** — Optional directory for project-specific CI scripts, owned by the sub-project team.

### Naming Convention

| File | Pattern | Example |
|------|---------|---------|
| Reusable template | `_<type>.yml` | `_python-test.yml` |
| Project workflow | `<subproject>-<workflow>.yml` | `buildmap-test.yml` |
| Project CI script | `<subproject>/.ci/<script>.sh` | `TensorAutoBuildMap/.ci/test.sh` |

### Adding a New Sub-Project

1. Create your sub-project directory at the repo root (e.g. `MyNewProject/`).
2. (Optional) Add a `.ci/test.sh` script in your project for custom test logic.
3. Add a caller workflow `.github/workflows/mynewproject-test.yml`:

**Option A — Inline test command:**

```yaml
name: "MyNewProject: Run Tests"

on:
  push:
    branches: [main, master]
    paths:
      - "MyNewProject/**"
  pull_request:
    branches: [main, master]
    paths:
      - "MyNewProject/**"

jobs:
  test:
    uses: ./.github/workflows/_python-test.yml
    with:
      project_dir: MyNewProject
      python_versions: '["3.9", "3.10", "3.11", "3.12"]'
      test_command: "python -m pytest -v"
```

**Option B — Using a project CI script:**

```yaml
name: "MyNewProject: Run Tests"

on:
  push:
    branches: [main, master]
    paths:
      - "MyNewProject/**"
  pull_request:
    branches: [main, master]
    paths:
      - "MyNewProject/**"

jobs:
  test:
    uses: ./.github/workflows/_python-test.yml
    with:
      project_dir: MyNewProject
      ci_script: ".ci/test.sh"
```

4. Update the **Sub-Projects** table in this README.
