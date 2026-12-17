# Releasing FreeHandWork

This fork ships a Windows CLI source preview. The packaged version is retained for compatibility; identify the
exact source using its Git commit. Keep `main` and the first `fhw-stable` on the same reviewed commit at launch.
See [managed updates](updates.md) and the [distribution boundary](fhw.md#distribution-boundary).

1. Check the exact candidate in a clean clone. Review the source archive, licenses and release notes.
2. Publish approved branches to the intended `FreeHandWork` repository only after owner approval. Protect stable
   against deletion and force pushes. Require review and successful checks before subsequent promotions.
3. Verify GitHub CI, the ZIP install and the HTTPS stable channel. Test updates and rollback separately.
4. With approval, use a tag of the form `vX.Y.Z-fhw.N`, for example `v0.1.5-fhw.1`. The tag workflow validates
   the CLI version and runs CI. It does not publish to PyPI, create a GitHub release or upload Desktop binaries.
5. Once checks pass, publish a GitHub pre-release with the reviewed source ZIP and its SHA-256 file.
   GitHub-generated source archives and the attached ZIP may have different checksums.

Do not distribute experimental Desktop builds. No hosted channel is implied before the branches are published.
