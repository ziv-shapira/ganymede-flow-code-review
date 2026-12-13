# ganymede-review

**Review pull requests against what your project promised.** ganymede-review reads your PRD once and turns it
into review rules: requirements with their ids, non-goals, and the process rules every change must follow. A
person checks those rules and commits them. Each pull request is then reviewed against them, file by file, and
gets one review comment that names the requirement or rule each finding concerns.

It runs on [ganymede-flow](https://github.com/ziv-shapira/ganymede-flow), so its worst case is known before it
runs: at most 90 model calls and 20 minutes per pull request, and it may only read files and run `git`.

ganymede-review is **source-available under the [Elastic License 2.0](LICENSE)** and needs a licence key.

## Use it

```powershell
pip install "git+https://github.com/ziv-shapira/ganymede-flow-code-review@v0.1.0"
$env:GANYMEDE_REVIEW_KEY = "gmdr_..."     # your licence key; in CI, a secret
$env:ANTHROPIC_API_KEY = "..."            # model access, as for ganymede-flow
gmd-review key                            # check the licence key
gmd-review init                           # make .ganymede/review-rules.json from the PRD
gmd-review run --base main                # review this branch
```

- `init` looks for `prd/PRD.md`, `PRD.md` or `docs/PRD.md` (or `--prd PATH`), and reads `CONTRIBUTING.md`,
  `CLAUDE.md` and `AGENTS.md` for process rules (or `--guidance PATH`, repeated). Read the rules it writes, fix
  what the model got wrong, and commit them.
- `run` prints the review comment in Markdown (`--out FILE` to write it), and with `--strict` exits 1 when it
  requests changes.
- Add `.ganymede/*.db` to your `.gitignore`: the run journal is kept there.
- For GitHub Actions, see [examples/github-action.yml](examples/github-action.yml). The comment is posted for a
  maintainer to act on; nothing is approved or merged for you.

ganymede-review is installed from this repository, not from PyPI. Each release is a tag; change `@v0.1.0` to
move to a newer one, and see the [releases](https://github.com/ziv-shapira/ganymede-flow-code-review/releases)
for what changed.

## The licence key

The key is read only from the `GANYMEDE_REVIEW_KEY` environment variable. It is tied to a repository
(`owner/repo`) or a whole organisation (`owner/*`), and it expires; renewals come with a new key. The
repository is `GITHUB_REPOSITORY` in GitHub Actions, otherwise your `origin` remote.

Keep your key out of your repository: store it as a CI secret.

## Development

```powershell
pip install -e ".[test]"
python -m pytest
cd ganymede_review/pack; gmd check; gmd test
```

The tests make a throwaway signing key on each run; no test key is stored, and the shipped `PUBLIC_KEYS` is
empty until the licensor adds a real one, so no key unlocks it by accident.
