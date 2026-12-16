VERSION := 1

.PHONY: build test

build:
	node tools/build.js

test: build
	python3 -m app.main
