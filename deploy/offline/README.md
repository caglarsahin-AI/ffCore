# Offline transport (package 19, the PoC subset of 12)

The PayCore server has no internet. Everything it needs for FFCore travels as an archive built
on an internet-connected preparation machine, and is checked on the server against lists kept in
this git repository, not against anything inside the archive.

| File | Where it runs | What it does |
|---|---|---|
| `images.txt` | (list) | every image: registry digest (checked after `docker pull`) and image id (checked after `docker load`) |
| `models.txt` | (list) | every model weight file: Hugging Face revision (commit), path, SHA-256, size; `make models` downloads exactly these commits (`REVISIONS` in `backend/ffcore/knowledge/models.py`, kept equal by a unit test), `ONLY=` takes a subset |
| `save.sh` | preparation machine | pull + provenance check, build ids printed for `images.txt`, `docker save`, `models.tar` (only the `models.txt` files), `manifest.sha256` |
| `load.sh` | server | `sha256sum -c` (transport), `docker load`, `models.tar` into the host models directory, then `verify.sh` |
| `verify.sh` | server | loaded image ids and model files against `images.txt` / `models.txt`; a hub model directory or snapshot file not in `models.txt` fails (named, never deleted) |
| `models-files.sh` | (helper) | the `models.txt` paths in the volume, for `save.sh` and `verify.sh` |

Why image ids on the server: `docker load` on the overlay2 image store does not keep
`RepoDigests`, so a registry digest cannot be read back after transport. The id (config digest)
survives save/load; the registry digest is checked where the registry is reachable.

Compose files refer to every image by the **tag** listed in `images.txt` (never `tag@digest`:
after `docker load` such a reference does not resolve and the service does not start). `save.sh`
pulls `repo@registry_digest` and tags the result with that name; on the server `verify.sh`'s
image id check takes the place of the digest in the reference.

`image_id` is always the **config digest**. On the classic image store (overlay2)
`docker image inspect` gives it as `.Id`. On the containerd image store (the PayCore server) `.Id`
is the manifest digest, so `verify.sh` reads the config digest from `docker save` instead: no
registry is needed, but every image is read in full, which takes minutes. `verify.sh` up to 0.2.3
does not know this and reports `id differs` for every image there. `save.sh` still needs the
classic store on the preparation machine; on containerd it stops at the first image.

`ffcore/backend` and `ffcore/frontend` are built from the release checkout. Until then their lines
are `<FFCORE_VERSION>` and `PENDING`, and `verify.sh` fails on `PENDING`. `save.sh` (or the
consumer's build job) prints the ids; commit them **with the release's tag in place of
`<FFCORE_VERSION>`**, so that no other release is compared with them. The release tag itself keeps
`PENDING`: the server takes `images.txt` from that later commit. Put the placeholder and `PENDING`
back before the next release is tagged.

Signatures (cosign/GPG) are package 12. The transport medium is assumed to stay in the user's
hands; `manifest.sha256` proves the archive arrived intact, the git lists prove it is the
pinned content.

Every script takes `--help` and `--dry-run`. The full server procedure is the paycoreLLM runbook
`docs/paycore/m3-sunucu.md`.
