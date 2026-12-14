# Ubuntu 24.04 amd64 package candidate

The old candidate used a prepublication CI artifact from #77's superseded renderer branch. This revision instead pins the real published v0.4.4 release at `e7a3f98046af43aaf654da735c470be8a06ff79b`, Linux archive SHA-256 `4bec0b5ef5a8664cbc4be40c12ad70b3bc5f7d616ad6cefa618f293a4c791c0e`, and published checksum file SHA-256 `75b5c4e2f8dbb9f0d77c7e3956ac2074f26a472a48101195f695cdf7a4019b12`. It checks live stable release and tag metadata, asset size, both digests, checksum filename, archive layout, source version and ELF ABI before assembling a DEB. The package is for Ubuntu 24.04 amd64 only.

The workflow builds the candidate, calculates dependencies using dpkg-shlibdeps, installs only declared dependencies in a clean Ubuntu container, runs built-in checks, purges, then installs and captures the native desktop on a separate hosted runner and removes the package. This is candidate evidence, not an apt repository or a public package submission. No publication is enabled. The previous successful CI was for a different artifact and does not certify this revision.

Reconciled against #77 candidate `5ccd90bc1dd0e4614ea36a87d7406ae24613f620`; leave stacked and draft until fresh package acceptance passes and #77 is reviewed.
