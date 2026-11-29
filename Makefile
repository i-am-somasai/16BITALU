SHELL := /bin/bash
PYTHON := $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
OSS_PATH := /home/somasai/oss-cad-suite/bin
export PATH := $(abspath .venv/bin):$(OSS_PATH):$(PATH)

.PHONY: setup lint sim formal cocotb pd dataset ml clean

setup:
	python3 -m venv .venv
	TMPDIR=$(HOME)/.cache/pip_tmp .venv/bin/pip install --upgrade pip
	TMPDIR=$(HOME)/.cache/pip_tmp .venv/bin/pip install -r requirements.txt

lint:
	@for w in rtl/wrappers/*.v; do \
		verilator --lint-only -Wall -Irtl -Irtl/adders -Irtl/multipliers -y rtl -y rtl/adders -y rtl/multipliers $$w || exit 1; \
	done
	@echo "LINT PASS"

formal:
	sby -f tb/formal/equiv_adders.sby -d sim/equiv_adders

cocotb:
	$(MAKE) -C tb/cocotb TOPLEVEL=alu16_mul_top ALU_HAS_MUL=1 ALU_LATENCY=2

sim:
	$(PYTHON) scripts/run_sim.py

pd:
	@echo "Phase 3 OpenLane 2 RTL-to-GDS runner will be wired in scripts/run_pd.py"

dataset:
	@echo "Phase 4 sweep dataset generator will be wired in scripts/sweep_ppa.py"

ml:
	@echo "Phase 5 ML training & evaluation will be wired in ml/train.py"

clean:
	rm -rf sim/obj_* sim/*.vvp sim/*.vcd sim/equiv_adders sim/cocotb_* tb/cocotb/results.xml
