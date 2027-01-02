# Contributing

Bug reports, fixes and ideas are welcome. For anything large, open an issue first, so we can agree on the approach before you spend time on it.

## Set up

You need Blood 0.0.30, git and curl. On macOS, you also need the Xcode Command Line Tools, and on Linux Clang 18 or newer.

```sh
git clone https://github.com/akhil-gautam/vein.git
cd vein
blood check
blood test --skip-tag postgres --skip-tag services
mkdir -p bin && blood build vein_cli.main -o bin/vein
```

[How Vein works](docs/architecture.md) is a tour of the code. [AGENTS.md](AGENTS.md) has the project's rules and the traps we've already fallen into. It's written for AI agents, but it's just as useful to you.

## Before you open a pull request

```sh
blood check
blood test --skip-tag postgres --skip-tag services
blood lint
scripts/check_services.py
scripts/e2e.sh
```

CI runs the same on macOS and Linux. Add a test for what you changed, update the docs if behaviour changed, and add a line to `CHANGELOG.md`.

The projects `vein new` creates use the published release, not your checkout. `scripts/e2e.sh` shows how to point one at your own copy: it replaces the Git URL in `package.blood` with a `file://` one.

## Reporting a bug

Include the output of `vein version` and `blood --version`, what you ran, what you expected and what happened. The smallest `routes.blood`, model or request that shows the problem helps the most.

## Releasing

1. Change the version in `package.blood` of `vein`, `vein_pulse`, `vein_storage` and `vein_mail`, `VERSION` in `vein_cli/generate.blood` and the first line of `docs/agents.md`.
2. Move the notes in `CHANGELOG.md` under the new version and its date.
3. Merge to `main` and wait for CI.
4. Tag it: `git tag v0.4.0 && git push origin v0.4.0`.

The tag starts the release workflow. It checks that the tag matches the versions in the code, builds `vein` for each platform, and publishes the programs with their checksums. Never move a published tag: apps record its commit in `package.lock`.

To support a new Blood version, also change `toolchain` in `workspace.blood`, `TOOLCHAIN` in `vein_cli/generate.blood`, `BLOOD_VERSION` in both workflows and the version in the docs, then run `blood pkg update`.
