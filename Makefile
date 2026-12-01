SHELL := /bin/bash
PYTHON := $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
OSS_PATH ?= /home/somasai/oss-cad-suite/bin
export PATH := $(abspath .venv/bin):$(if $(wildcard $(OSS_PATH)),$(OSS_PATH):,)$(PATH)

.PHONY: setup lint sim formal cocotb pd dataset ml clean

setup:
	python3 -m venv .venv
	mkdir -p $(HOME)/.cache/pip_tmp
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
ifdef DESIGN
	$(PYTHON) scripts/run_pd.py --designs $(DESIGN) --jobs $(if $(JOBS),$(JOBS),8)
else
	$(PYTHON) scripts/run_pd.py --designs alu16_ripple_top alu16_cla_top alu16_ks_top alu16_lp_top alu16_mul_top alu16_pipe_top --jobs $(if $(JOBS),$(JOBS),8)
endif
	$(PYTHON) scripts/parse_ppa.py

dataset:
	$(PYTHON) scripts/sweep_ppa.py --help >/dev/null
	$(PYTHON) ml/prepare_data.py

ml:
	$(PYTHON) ml/prepare_data.py
	$(PYTHON) ml/train.py --seeds $(if $(SEEDS),$(SEEDS),3)
	$(PYTHON) ml/evaluate.py

clean:
	rm -rf sim/obj_* sim/*.vvp sim/*.vcd sim/equiv_adders sim/cocotb_* tb/cocotb/results.xml
