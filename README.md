# autonomous-vector-reconstruction
An AI-agent skill for editable SVG reconstruction, Adobe Illustrator automation, and evidence-based visual quality assurance.

The installable skill keeps its existing identifier, **autonomous-local-vector-studio**. The GitHub repository uses **autonomous-vector-reconstruction**.

The skill guides an agent through authored SVG reconstruction, structural audit, rendered comparisons and local delivery. Visual fidelity depends on the input and editable geometry. The skill is an independent project.

## Installation

Clone or download this repository. For Codex, copy the skill files into a directory named `autonomous-local-vector-studio` in your skills directory, keeping `SKILL.md`, `config/`, `references/` and `scripts/` together. Use Python 3.11 or later in a virtual environment and install dependencies with `python -m pip install -r requirements.txt`. CairoSVG requires a working native Cairo installation for SVG rendering. To run comparisons with an existing same-size PNG, supply `--candidate-png`.

Project management and packaging CLI entry points target Windows and require `--root` pointing to an existing absolute local directory. For example, run `python scripts/project.py --root "<absolute project root>" preflight`. Use `--help` for each script. The optional Illustrator step requires desktop Adobe Illustrator and Windows COM. Native save, reopen and visual comparison require a live Illustrator test.

Run `python scripts/self_test.py` in an isolated environment with the dependencies installed. The suite uses synthetic artwork and checks Illustrator script generation without launching Illustrator. Read [SECURITY.md](SECURITY.md) before processing inputs.

## Release validation

The full image-comparison suite and native Illustrator save, reopen, and rendering were not tested for this release. Windows smoke checks covered project allocation, SVG audit, Illustrator script generation, and ZIP packaging.
