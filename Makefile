.PHONY: run test robustness value all build
IMAGE := yubi-p2
PY ?= python3

run:            ## end-to-end on sample data (~10 s): writes results/report.{json,html}, results/latency.json
	PYTHONPATH=src $(PY) -m yubi_p2.run

test:           ## 47 unit / property / invariant / regression tests (~30 s)
	PYTHONPATH=src $(PY) -m pytest -q

robustness:     ## 25 unseen markets (~2-3 min): writes results/robustness.json, refreshes report.html
	PYTHONPATH=src $(PY) -m yubi_p2.robustness

value:          ## example: value one bond from its term sheet (JSON to stdout)
	PYTHONPATH=src $(PY) -m yubi_p2.value --rating A --sector Financials --maturity 2031-06-30 \
		--coupon 0.085 --liquidity 0.8 --issue-size 900

all: test run robustness

build:
	docker build -t $(IMAGE) .
