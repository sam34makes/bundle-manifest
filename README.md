# bundle-manifest

Check that an extracted release contains every expected file and matches the
original bytes. Useful for comparing build output across CI jobs, validating a
bundle after transfer, or catching files omitted from a release archive.

## Try it

Requires Python 3.10+ and no runtime dependencies. In an active virtual environment:

~~~sh
git clone https://github.com/sam34makes/bundle-manifest.git
cd bundle-manifest
python -m pip install .
bundle-manifest verify examples/bundle examples/manifest.json
~~~

Expected output: `PASS: verified 2 files.`

## Use it for a release

~~~sh
# At build time, record the contents of the complete release directory.
bundle-manifest snapshot release-files > release.manifest.json

# After downloading and extracting the release, compare the contents.
bundle-manifest verify extracted-release release.manifest.json --format json
~~~

Publish the manifest alongside the archive and keep it outside the directory
you inventory. Store your reference manifest somewhere you trust. A checksum
comparison verifies contents against that reference and does not establish
who built the bundle.

The version 1 JSON manifest records a byte count and SHA-256 digest for
each regular file, keyed by its relative path with forward slashes. It
includes hidden files and has no timestamps or absolute paths. Empty
directories, permissions, and ownership are outside the comparison. Keep the
tree still while scanning it. Symbolic links, Windows reparse points, and
special files cause an input error.

The verifier reports sorted lists of `missing`, `extra`, and `changed`
paths. Exit codes are **0** for a match, **1** for differences, and **2** for
an input or usage error.

## Contribute

See [CONTRIBUTING.md](CONTRIBUTING.md). MIT licensed.
