# Ubuntu 24.04 amd64 DEB candidate

Published v0.4.4 Linux binaries were rejected by the ABI gate: GLIBC 2.43 exceeds Ubuntu 24.04's 2.39. The published release is not modified.

Use exact #77 candidate `5ccd90bc1dd0e4614ea36a87d7406ae24613f620` from [successful native CI 49362122194](https://github.com/smresponsibilities/diypets/actions/runs/49362122194), artifact 16798125271. Outer ZIP SHA-256 `35c2a532d79bbcfaec7d204ae55f608665c660113a851a56fd54131f2aac6903`; inner tarball SHA-256 `6517118cfb318197ec861cbec96e8766c5d583b06bb4913e9d9df34367710b9a`. The artifact was downloaded and independently inspected: the runner, Settings and Creator each require at most GLIBC 2.39. Verify run, artifact, exact file set (including the unused skill bundle), outer and inner digests, source ancestry and unchanged build inputs again in CI.

Build an unpublished DEB with version `0.4.4~ci49362122194-1`, which sorts below a normal 0.4.4 release package. Keep the ABI gate, calculated dependencies, clean Ubuntu container install/purge, native desktop capture and removal. The successful source run is not proof of DEB acceptance. Do not publish the package or claim support for other distributions. After #77 merges and a new compatible stable release is published, replace this expiring artifact pin with that release in a separate reviewed change.

## Main integration provenance

#77 was squash-merged as `79760e15b544dc0d60da1fafa310aa2fd4316b3b`. The original tested source and the approved main merge have identical complete Git tree `0f816be67973376be565392a0ebae042451d3d7d`. Require the approved merge in HEAD ancestry and verify that build inputs remain unchanged; do not require the superseded source commit itself to be a HEAD ancestor. The artifact metadata still must identify the original tested source. Five real Git fixture tests cover exact squash, documentation-only changes, source drift, wrong tree and unapproved history.
