# Compatibility and deprecation

Starting with 1.0.0, you can upgrade within 1.x and keep using the
[public API](api.md#public-api-contract) on supported installations.
For changes since 0.9.x, see the [migration guide](api.md#migration-from-09x).

## What stays compatible

The guarantee covers `curved_text()` and `CurvedText` imported from
`curved_text`, their documented arguments, defaults, return values and
exceptions, and the supported artist operations in the API reference.
It includes documented restrictions. For example, `set_color()` changes the
glyphs only, and changing the text requires a new label. Private modules
and undocumented behavior inherited from Matplotlib are outside this scope.

Rendering follows the documented placement and layout rules. For example,
`offset` is measured in points. A fix that restores the correct offset can
change an image. Fonts, backends and dependency versions can also affect the
result. We do not guarantee identical pixels or file bytes.

## Release numbers and notice

We follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

- **Patch** releases can include compatible fixes, maintenance and performance
  improvements.
- **Minor** releases can add backward-compatible features and deprecate
  existing ones.
- **Major** releases are required to remove public functionality or otherwise
  break the documented API, including changing the meaning of a default.

Deprecate existing behavior before making a breaking change. Keep it
working for at least two minor releases. Count the
announcement release and exclude patches and prereleases. For example,
a feature deprecated in 1.2.0 must remain usable in 1.2.x and 1.3.x.
Once 1.3.0 ships, the earliest removal is 2.0.0.

Issue a `DeprecationWarning` at the caller's location when the feature is
used. Give the deprecation version, earliest removal version and migration
steps in the warning, API reference and changelog. If a security problem or
upstream break makes full notice impractical, the maintainer must approve
and explain the shorter notice in the changelog. An incompatible API change
still requires a major release.

## Supported installations

We support Linux, Windows and macOS. Choose mutually compatible versions of
Python (3.9 or later), Matplotlib (3.5 or later) and NumPy (1.20 or later).
The API reference identifies features that require a newer Matplotlib.

The [CI matrix](https://github.com/thiebes/curved-text/blob/main/CONTRIBUTING.md#continuous-integration)
tests Python 3.9 through 3.13 on Linux, including the minimum versions
together on Python 3.9, and Python 3.13 on Windows and macOS.

Upstream end of support triggers a review. Before raising a minimum or
retiring a platform, obtain maintainer approval and announce the change
in the changelog at least one minor release in advance. Name the last
supported release series and explain how to upgrade.

If a security vulnerability or upstream incompatibility makes advance
notice impractical, the maintainer may approve a shorter notice period.
Document the reason, affected versions and migration path in the changelog.
Even with shorter notice, support drops take effect only in a minor or major
release.

Update package metadata, CI and documentation together. If an upstream
change breaks an installation, document the affected versions and a
workaround or last working combination in the changelog.

## Reviewing changes

For each pull request that affects compatibility, identify affected users,
the required release type and any migration steps. Add regression tests for
changed behavior, including warnings. Review the same-environment gallery
comparison even when CI passes. Explain intentional visual changes in the
pull request and changelog, and resolve unintended differences before merging.
