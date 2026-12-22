PYTHON ?= python3.12
SKILL_DST ?= $(HOME)/.agents/skills/silent-cartographer
.PHONY: bootstrap install test wheel dev desktop-build desktop-test install-skill

bootstrap: install
	npm --prefix desktop install

install:
	$(PYTHON) -m venv .venv
	.venv/bin/python -m pip install --no-build-isolation -e . || .venv/bin/python -m pip install -e .

test:
	PYTHONPATH=src $(PYTHON) -m unittest discover -s tests -v

wheel:
	$(PYTHON) -m pip wheel --no-deps . -w dist

desktop-build:
	npm --prefix desktop run build

desktop-test: desktop-build
	SILENT_CARTOGRAPHER_TEST_BACKEND=fixture npm --prefix desktop test

dev: desktop-build
	npm --prefix desktop start

install-skill:
	mkdir -p "$(dir $(SKILL_DST))"
	ln -sfn "$(CURDIR)/skills/silent-cartographer" "$(SKILL_DST)"
	@echo "Linked Agent Skill to $(SKILL_DST)"
