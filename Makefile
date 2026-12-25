SHELL := /bin/bash
PYTHON ?= .venv/bin/python
CHAT ?= @SourceForging

.PHONY: help setup test assets deploy publish verify repair release watchdog social-publish

help:
	@printf '%s\n' \
	  'make setup    install runtime, test and asset dependencies' \
	  'make test     run the platform test suite' \
	  'make assets   rebuild the promo image, video and YouTube thumbnail' \
	  'make deploy   build and start the Compose stack' \
	  'make publish  rebuild/redeploy web, Android and backend through the API' \
	  'make verify   check public URLs, containers and social assets' \
	  'make repair   verify and attempt one automatic repair' \
	  'make release  test, rebuild assets, deploy, publish and verify' \
	  'make watchdog run the health loop in the foreground' \
	  'make social-publish CHAT=@channel publish the album and pin it'

setup:
	python3 -m venv .venv
	.venv/bin/pip install -r platform/requirements.txt -r platform/requirements-dev.txt

test:
	$(PYTHON) -m pytest -q platform/tests

assets:
	$(PYTHON) platform/social/render_assets.py

deploy:
	platform/stackctl.sh start

publish:
	platform/deploy_all.sh

verify:
	platform/verify_stack.sh

repair:
	platform/verify_stack.sh --repair

release: test assets deploy publish verify

watchdog:
	platform/watchdog.sh

social-publish:
	$(PYTHON) platform/social/publish.py --chat "$(CHAT)" --pin
