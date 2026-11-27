# Verification Matrix

Use this reference when the repository stack is unfamiliar, mixed, or only partially documented.

## Discovery Order

1. Prefer the project's own wrappers first.
   - `Makefile`, `justfile`, `Taskfile.yml`, `magefile.go`
   - CI workflows and repo scripts
   - `package.json` scripts, `tox`, `nox`, `poetry`, `uv`, `cargo xtask`, Gradle tasks
2. Reuse the commands that CI or documented local setup already runs.
3. Only fall back to framework-default commands when the repo does not expose its own entry points.

## JavaScript and TypeScript

- Discovery files: `package.json`, lockfiles, workspace manifests, `tsconfig*.json`, framework configs
- Usual checks:
  - tests: `npm test`, `pnpm test`, `yarn test`, framework-specific e2e scripts
  - lint: `npm run lint`
  - typecheck: `npm run typecheck`, `tsc --noEmit`
  - build: `npm run build`
- Warning sources:
  - TypeScript diagnostics
  - bundler warnings
  - ESLint warnings
  - React hydration or strict-mode warnings
  - test runner warnings about async leaks, act warnings, retries, snapshots

## Python

- Discovery files: `pyproject.toml`, `requirements*.txt`, `tox.ini`, `noxfile.py`, `pytest.ini`
- Usual checks:
  - tests: `pytest`, `uv run pytest`, `python -m pytest`
  - lint: `ruff check`, `flake8`, `pylint`
  - format check: `ruff format --check`, `black --check`
  - typecheck: `mypy`, `pyright`
- Warning sources:
  - `pytest` warnings summary
  - deprecation warnings
  - SQLAlchemy, FastAPI, Pydantic, Celery, asyncio runtime warnings
  - migration warnings and import cycle noise

## Go

- Discovery files: `go.mod`, `go.work`, `Makefile`
- Usual checks:
  - tests: `go test ./...`
  - lint: `golangci-lint run` if configured
  - build: `go build ./...`
  - vet: `go vet ./...`
- Warning sources:
  - vet findings
  - race hints from flaky tests
  - module or toolchain version warnings

## Rust

- Discovery files: `Cargo.toml`, `Cargo.lock`, workspace members
- Usual checks:
  - tests: `cargo test`
  - lint: `cargo clippy -- -D warnings` when viable
  - format check: `cargo fmt -- --check`
  - build: `cargo build`
- Warning sources:
  - compiler warnings
  - clippy diagnostics
  - feature-flag mismatch warnings
  - unsafe or lifetime-related notes

## Java and Kotlin

- Discovery files: `pom.xml`, `build.gradle`, `settings.gradle`, wrapper scripts
- Usual checks:
  - tests: `./gradlew test`, `mvn test`
  - broader verification: `./gradlew check`, `mvn verify`
  - build: `./gradlew build`, `mvn package`
- Warning sources:
  - compiler warnings
  - deprecation notices
  - unchecked cast warnings
  - Spring or Hibernate startup warnings

## Ruby

- Discovery files: `Gemfile`, `Rakefile`
- Usual checks:
  - tests: `bundle exec rspec`, `bundle exec rake test`
  - lint: `bundle exec rubocop`
- Warning sources:
  - Rails boot warnings
  - deprecations
  - pending migration warnings

## PHP

- Discovery files: `composer.json`, framework console scripts
- Usual checks:
  - tests: `vendor/bin/phpunit`, `composer test`
  - lint or static analysis: `vendor/bin/phpstan`, `vendor/bin/psalm`
- Warning sources:
  - deprecations
  - autoload issues
  - framework cache or config warnings

## C and C++

- Discovery files: `CMakeLists.txt`, `Makefile`, Meson or Bazel configs
- Usual checks:
  - build: `cmake --build`, `make`
  - tests: `ctest`, project-specific harnesses
  - lint: configured static analyzers such as `clang-tidy`
- Warning sources:
  - compiler warnings
  - sanitizer output
  - linker warnings

## Containers and Integration Systems

- Discovery files: `docker-compose.yml`, `compose.yml`, Helm charts, devcontainer files, migration configs
- Usual checks:
  - `docker compose config`
  - `docker compose ps`
  - service-specific smoke tests after boot
- Warning sources:
  - compose schema warnings
  - missing env var notices
  - healthcheck failures
  - database, cache, broker startup warnings

## Manual Review Targets

Even when automated checks are green, inspect:

- input validation and coercion
- auth and role checks
- time handling
- partial failure behavior
- empty and null branches
- error presentation and logging
- stale docs or stale test expectations

## Escalation Rule

If a repo-level command fails because required services, network, credentials, browsers, or local infrastructure are missing, do not fake coverage. Record the exact blocker, run the best narrower checks still available, and call out the unverified surface in the report.
