REPO_ROOT := $(abspath ../..)
TOPLEVEL_LANG ?= verilog
SIM ?= verilator

VERILOG_SOURCES = \
	$(REPO_ROOT)/rtl/adders/adder_ripple.v \
	$(REPO_ROOT)/rtl/adders/adder_cla4.v \
	$(REPO_ROOT)/rtl/adders/adder_cla.v \
	$(REPO_ROOT)/rtl/adders/adder_csel.v \
	$(REPO_ROOT)/rtl/adders/adder_kogge_stone.v \
	$(REPO_ROOT)/rtl/adders/adder_brent_kung.v \
	$(REPO_ROOT)/rtl/adders/adder_unit.v \
	$(REPO_ROOT)/rtl/multipliers/mul_array.v \
	$(REPO_ROOT)/rtl/multipliers/mul_wallace.v \
	$(REPO_ROOT)/rtl/multipliers/mul_booth.v \
	$(REPO_ROOT)/rtl/multipliers/mul_unit.v \
	$(REPO_ROOT)/rtl/alu_barrel_shifter.v \
	$(REPO_ROOT)/rtl/alu_icg.v \
	$(REPO_ROOT)/rtl/alu_result_mux.v \
	$(REPO_ROOT)/rtl/alu_top.v \
	$(REPO_ROOT)/rtl/wrappers/$(TOPLEVEL).v

COMPILE_ARGS += -I$(REPO_ROOT)/rtl
ifeq ($(SIM),verilator)
EXTRA_ARGS += -Wno-UNOPTFLAT
endif
TOPLEVEL ?= alu16_mul_top
COCOTB_TEST_MODULES ?= test_alu
SIM_BUILD ?= $(REPO_ROOT)/sim/cocotb_$(TOPLEVEL)

include $(shell cocotb-config --makefiles)/Makefile.sim
