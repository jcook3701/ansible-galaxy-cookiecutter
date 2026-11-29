# Collection changelog

Include a new YAML fragment in `changelogs/fragments/` in each feature
pull request to `develop`. Use a unique descriptive filename and an Antsibull
category such as `bugfixes` or `minor_changes`.

Maintainers may apply the `skip-changelog` label when no release note is
needed. Promotions to `main` reuse the existing fragments. The validation
workflow is read-only and never pushes to protected branches.

Run `make changelog-lint` to validate fragments and
`make update-changelog` to render recorded release notes without consuming
pending fragments. Run `make changelog` only during explicit release
preparation.
