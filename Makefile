.PHONY: run test build
IMAGE := yubi-p2

run:            ## end-to-end on sample data (~5 s): writes results/report.{json,html}
	PYTHONPATH=src python3 -m yubi_p2.run

test:
	PYTHONPATH=src python3 -m pytest -q

build:
	docker build -t $(IMAGE) .
