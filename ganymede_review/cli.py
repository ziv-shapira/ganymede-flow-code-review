"""gmd-review: review pull requests against the repository's own PRD. Licensed under the Elastic License 2.0.

    gmd-review key                       check the licence key in GANYMEDE_REVIEW_KEY
    gmd-review init [--prd prd/PRD.md]   make .ganymede/review-rules.json from the PRD, for a person to check
    gmd-review run --base main           review this branch against those rules
"""
from __future__ import annotations

import argparse
import json
import sys
from contextlib import contextmanager
from pathlib import Path

from . import license_key, settings

PACK = Path(__file__).resolve().parent / "pack"
RULES = Path(".ganymede") / "review-rules.json"
JOURNAL = Path(".ganymede") / "review-journal.db"
PRD_GUESSES = ("prd/PRD.md", "PRD.md", "docs/PRD.md", "docs/prd.md")
GUIDANCE_GUESSES = ("CONTRIBUTING.md", "CLAUDE.md", "AGENTS.md", ".github/CONTRIBUTING.md")


def _relative(root: Path, path: str) -> str:
    p = Path(path)
    p = (p if p.is_absolute() else root / p).resolve()
    try:
        return p.relative_to(root).as_posix()
    except ValueError:
        raise SystemExit(f"{path} is not inside {root}") from None


@contextmanager
def _open(root: Path, args):
    """The pack, with the repository's own model settings (.ganymede/review.toml or --settings) if it has any."""
    import ganymede_flow

    journal = root / JOURNAL
    journal.parent.mkdir(parents=True, exist_ok=True)
    with settings.project(PACK, settings.find(root, args.settings)) as folder:
        with ganymede_flow.load(folder, journal=str(journal), mock=args.mock, model=args.model) as app:
            yield app


def cmd_key(root: Path, args) -> int:
    lic = license_key.require(root)
    print(f"Licence ok: plan {lic.plan}, for {', '.join(lic.scope)}, until {lic.expires_on}.")
    return 0


def cmd_init(root: Path, args) -> int:
    license_key.require(root)
    prd = args.prd or next((g for g in PRD_GUESSES if (root / g).is_file()), None)
    if not prd:
        raise SystemExit(f"no PRD found (looked for {', '.join(PRD_GUESSES)}): pass --prd PATH")
    prd = _relative(root, prd)
    guidance = [_relative(root, g) for g in args.guidance] if args.guidance else \
        [g for g in GUIDANCE_GUESSES if (root / g).is_file()]
    out = root / (args.out or RULES)
    if out.exists() and not args.force:
        raise SystemExit(f"{out} exists: pass --force to make it again")

    with _open(root, args) as app:
        rules = app.run("setup", root=str(root), prd_path=prd, guidance_paths=guidance[:5]).value()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rules, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    shown = out.relative_to(root).as_posix() if out.is_relative_to(root) else out
    print(f"Wrote {shown}: {len(rules['requirements'])} requirements, "
          f"{len(rules['non_goals'])} non-goals, {len(rules['process_rules'])} process rules.")
    print("Read it, fix what the model got wrong, and commit it: every review is checked against this file.")
    return 0


def cmd_run(root: Path, args) -> int:
    license_key.require(root)
    rules_file = root / (args.rules or RULES)
    if not rules_file.is_file():
        raise SystemExit(f"{rules_file} not found: run `gmd-review init` first")
    rules = json.loads(rules_file.read_text(encoding="utf-8-sig"))   # a BOM, from some Windows editors, is fine

    with _open(root, args) as app:
        review = app.run("review", root=str(root), base=args.base, rules=rules).value()
    verdict = "Approve" if review["verdict"] == "approve" else "Request changes"
    text = f"### ganymede-review: {verdict}\n\n{review['text'].strip()}\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 1 if args.strict and review["verdict"] == "request_changes" else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="gmd-review", description=__doc__.split("\n\n")[0])
    p.add_argument("--root", default=".", help="the repository to review (default: here)")
    p.add_argument("--mock", help="scripted model answers, as for `gmd run --mock`, to try it without a model")
    p.add_argument("--model", help="a model alias or id for every step, as for `gmd run --model`")
    p.add_argument("--settings", help=f"model and provider settings (default: {settings.FILE.as_posix()}, if it exists)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("key", help="check the licence key")

    i = sub.add_parser("init", help="make the review rules from the PRD")
    i.add_argument("--prd", help=f"the PRD (default: the first of {', '.join(PRD_GUESSES)})")
    i.add_argument("--guidance", action="append", help="a contributor-rules file; repeat for more (at most 5)")
    i.add_argument("--out", help=f"where to write the rules (default: {RULES.as_posix()})")
    i.add_argument("--force", action="store_true", help="replace existing rules")

    r = sub.add_parser("run", help="review this branch")
    r.add_argument("--base", required=True, help="the branch or commit to compare with, like main or origin/main")
    r.add_argument("--rules", help=f"the rules file (default: {RULES.as_posix()})")
    r.add_argument("--out", help="write the review comment here instead of printing it")
    r.add_argument("--strict", action="store_true", help="exit 1 when the review requests changes")

    args = p.parse_args(argv)
    root = Path(args.root).resolve()
    try:
        return {"key": cmd_key, "init": cmd_init, "run": cmd_run}[args.cmd](root, args)
    except license_key.LicenseError as e:
        print(f"gmd-review: {e}", file=sys.stderr)
        return 2
    except settings.SettingsError as e:
        print(f"gmd-review: {e}", file=sys.stderr)
        return 4
    except Exception as e:
        if type(e).__name__ != "RunFailed":
            raise
        # The run is journaled, so a model or provider failure can be looked at with `gmd show`.
        print(f"gmd-review: the review did not finish: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
