# ec-fields-check

Offline field, opening, diagram, and elevation consistency checker for FEMA Elevation Certificate JSON records.

[![Checks](https://github.com/bde-labs/ec-fields-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/ec-fields-check/actions/workflows/checks.yml) ![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.12+, zero dependencies):

```sh
# Run without installing on a certificate JSON file
uvx --from git+https://github.com/bde-labs/ec-fields-check ec-fields-check certificates.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/ec-fields-check
ec-fields-check --json certificates.json

# Or clone the repository and run on the bundled synthetic samples
git clone https://github.com/bde-labs/ec-fields-check.git && cd ec-fields-check
python3 -B -m ec_fields_check samples/valid.json
```

Example output from `samples/valid.json` (exits 0):

```text
samples/valid.json:SYN-SLAB-3 format info: Form FF-206-FY-22-152 printed expiration date 06/30/2026 applies to the blank form only; a form print date after 06/30/2026 is not a defect in a completed certificate
samples/valid.json:SYN-CRAWL-8 format info: Form FF-206-FY-22-152 printed expiration date 06/30/2026 applies to the blank form only; a form print date after 06/30/2026 is not a defect in a completed certificate
samples/valid.json:SYN-VE-5 format info: Form FF-206-FY-22-152 printed expiration date 06/30/2026 applies to the blank form only; a form print date after 06/30/2026 is not a defect in a completed certificate
```

## Overview

An offline engineering demo using made-up data. This is not a certification and is not for flood insurance rating, permits, or compliance. Diagram choice and survey accuracy are out of scope. Elevations in Puerto Rico are in meters.

Requires Python 3.12 or newer and no external packages.

Run from this directory:

```sh
python3 -B -m ec_fields_check samples/valid.json
python3 -B -m ec_fields_check --json samples/bad.json
bash check
```

The CLI accepts one or more files. Exit status is 0 for no errors, 1 for findings with errors, and 2 for invalid input. The package also exposes the in-memory functions `check_certificate` and `check_document`, which return findings and raise `InputError` for invalid input.

## Contributing

Bug reports and feature requests are welcome in [Issues](https://github.com/bde-labs/ec-fields-check/issues). Questions and general discussion belong in [Discussions](https://github.com/bde-labs/ec-fields-check/discussions).
