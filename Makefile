.PHONY: run test docker
run:            ## one command: tests, then 100k-call labelled audit benchmark (~1 min)
	PYTHONPATH=src python -m pytest -q && PYTHONPATH=src python -m vva bench --calls 100000 --seed 7 --out out
test:
	PYTHONPATH=src python -m pytest -q
docker:
	docker build -t yubi-vva . && docker run --rm yubi-vva
