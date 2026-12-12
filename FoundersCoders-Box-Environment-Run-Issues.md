# Founders and Coders box: environment and run issues

Known problems when running the project on the team's shared container (the "box"), and what to do about them. This is about the box only: CI and laptops are not affected.

## Playwright / Chromium cannot start

**Symptom.** Browser tests in `demo/stochastic-store` fail before any test runs:

```
chrome-headless-shell: error while loading shared libraries: libnspr4.so: cannot open shared object file
```

**Cause.** Chromium needs system libraries (`libnspr4`, `libnss3`, `libgbm1`, `libasound2`, `libxkbcommon0`, `libatk1.0-0`, `libatk-bridge2.0-0`, `libdbus-1-3`, X11 extensions and others). The box doesn't have them, and team members have no root access to install them.

**What it affects on the box.**

| Command (in `demo/stochastic-store`) | Needs Chromium | Works on the box today |
|---|---|---|
| `npm run test:unit`, `npm run test:api` | no | yes |
| `npm run lint` | no | yes |
| `npm run test:component` | yes | no |
| `npm test`, `npm run coverage` (include the component tests since STOS-19) | yes | no |
| `npm run test:e2e`, `npm run qa` | yes | no |
| `npm run mutate` (Stryker, Node tests only) | no | yes |

**Not affected.**
- **CI:** the workflow runs `npx playwright install --with-deps chromium`, which installs the libraries.
- **Laptops:** `npx playwright install --with-deps` sets everything up as usual.

**Fix (needs root, once).** Whoever manages the box runs this from `demo/stochastic-store`, or adds it to the container image:

```bash
npx playwright install-deps chromium
```

**Until then.** On the box, run `npm run test:unit` and `npm run test:api`, and leave the browser tests to CI or a laptop.

During STOS-19, Claude unpacked the missing Debian packages into a temporary per-session folder and pointed `LD_LIBRARY_PATH` at it to run the tests. That is a one-off workaround, not a setup to copy: it disappears with the session and isn't in the repo.

## Microsoft PICT has no Linux build

The official PICT releases ship a Windows binary only, and `pypict` has no wheels for Python 3.11+. Don't build PICT from source on the box. The harness uses `covertable` (pure Python, reads PICT model syntax) instead, so nothing needs installing.
