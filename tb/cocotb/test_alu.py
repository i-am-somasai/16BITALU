"""Cocotb golden-model verification suite for 16-bit ALU wrappers."""
import os
import random
from collections import deque

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

OP_NOP   = 0x00
OP_ADD   = 0x01
OP_SUB   = 0x02
OP_ADC   = 0x03
OP_SBC   = 0x04
OP_INC   = 0x05
OP_DEC   = 0x06
OP_NEG   = 0x07
OP_AND   = 0x08
OP_OR    = 0x09
OP_XOR   = 0x0A
OP_NOT   = 0x0B
OP_NAND  = 0x0C
OP_NOR   = 0x0D
OP_XNOR  = 0x0E
OP_PASSB = 0x0F
OP_SLL   = 0x10
OP_SRL   = 0x11
OP_SRA   = 0x12
OP_ROL   = 0x13
OP_ROR   = 0x14
OP_CMP   = 0x15
OP_MINU  = 0x16
OP_MAXU  = 0x17
OP_MINS  = 0x18
OP_MAXS  = 0x19
OP_MUL   = 0x1A
OP_MULS  = 0x1B


def parity_even(val: int, width: int) -> int:
    return 1 - (bin(val & ((1 << width) - 1)).count("1") % 2)


def s16(x: int) -> int:
    return x - 0x10000 if (x & 0x8000) else x


def golden_alu(a: int, b: int, op: int, cin: int, has_mul: bool, width: int = 16):
    mask = (1 << width) - 1
    mask2 = (1 << (2 * width)) - 1
    msb = 1 << (width - 1)
    a &= mask
    b &= mask
    res, res_hi = 0, 0
    z = n = c = v = 0

    def adder_flags(oa: int, ob: int, oc: int, is_cmp: bool = False):
        s_full = (oa & mask) + (ob & mask) + (oc & 1)
        s = s_full & mask
        cout = (s_full >> width) & 1
        ovf = int(((oa & msb) == (ob & msb)) and ((s & msb) != (oa & msb)))
        fl = (
            (parity_even(s, width) << 4)
            | (ovf << 3)
            | (cout << 2)
            | ((1 if (s & msb) else 0) << 1)
            | (1 if s == 0 else 0)
        )
        return (0 if is_cmp else s), 0, fl

    def basic_flags(val: int, cout: int = 0):
        val &= mask
        return (
            (parity_even(val, width) << 4)
            | (cout << 2)
            | ((1 if (val & msb) else 0) << 1)
            | (1 if val == 0 else 0)
        )

    if op == OP_ADD:
        return adder_flags(a, b, 0)
    if op == OP_ADC:
        return adder_flags(a, b, cin)
    if op == OP_SUB:
        return adder_flags(a, (~b) & mask, 1)
    if op == OP_CMP:
        return adder_flags(a, (~b) & mask, 1, is_cmp=True)
    if op == OP_SBC:
        return adder_flags(a, (~b) & mask, cin)
    if op == OP_INC:
        return adder_flags(a, 0, 1)
    if op == OP_DEC:
        return adder_flags(a, (~1) & mask, 1)
    if op == OP_NEG:
        return adder_flags(0, (~a) & mask, 1)

    if op == OP_AND:
        res = a & b
        return res, 0, basic_flags(res)
    if op == OP_OR:
        res = a | b
        return res, 0, basic_flags(res)
    if op == OP_XOR:
        res = a ^ b
        return res, 0, basic_flags(res)
    if op == OP_NOT:
        res = (~a) & mask
        return res, 0, basic_flags(res)
    if op == OP_NAND:
        res = (~(a & b)) & mask
        return res, 0, basic_flags(res)
    if op == OP_NOR:
        res = (~(a | b)) & mask
        return res, 0, basic_flags(res)
    if op == OP_XNOR:
        res = (~(a ^ b)) & mask
        return res, 0, basic_flags(res)
    if op == OP_PASSB:
        res = b
        return res, 0, basic_flags(res)

    if op == OP_MINU:
        res = a if a < b else b
        return res, 0, basic_flags(res)
    if op == OP_MAXU:
        res = a if a > b else b
        return res, 0, basic_flags(res)
    if op == OP_MINS:
        res = a if s16(a) < s16(b) else b
        return res, 0, basic_flags(res)
    if op == OP_MAXS:
        res = a if s16(a) > s16(b) else b
        return res, 0, basic_flags(res)

    if op == OP_SLL:
        if b >= width:
            res = 0
            c = (a & 1) if b == width else 0
        else:
            res = (a << b) & mask
            c = 0 if b == 0 else ((a >> (width - b)) & 1)
        return res, 0, basic_flags(res, c)
    if op == OP_SRL:
        if b >= width:
            res = 0
            c = ((a >> (width - 1)) & 1) if b == width else 0
        else:
            res = (a >> b) & mask
            c = 0 if b == 0 else ((a >> (b - 1)) & 1)
        return res, 0, basic_flags(res, c)
    if op == OP_SRA:
        sgn = (a >> (width - 1)) & 1
        if b >= width:
            res = mask if sgn else 0
            c = sgn
        else:
            res = (s16(a) >> b) & mask
            c = 0 if b == 0 else ((a >> (b - 1)) & 1)
        return res, 0, basic_flags(res, c)
    if op == OP_ROL:
        rot = b & (width - 1)
        res = a if rot == 0 else (((a << rot) | (a >> (width - rot))) & mask)
        c = 0 if rot == 0 else (res & 1)
        return res, 0, basic_flags(res, c)
    if op == OP_ROR:
        rot = b & (width - 1)
        res = a if rot == 0 else (((a >> rot) | (a << (width - rot))) & mask)
        c = 0 if rot == 0 else ((res >> (width - 1)) & 1)
        return res, 0, basic_flags(res, c)

    if op in (OP_MUL, OP_MULS):
        if not has_mul:
            return 0, 0, (parity_even(0, width) << 4) | 1
        if op == OP_MUL:
            prod = (a * b) & mask2
            res = prod & mask
            res_hi = (prod >> width) & mask
            c = 1 if res_hi != 0 else 0
            v = c
        else:
            prod = (s16(a) * s16(b)) & mask2
            res = prod & mask
            res_hi = (prod >> width) & mask
            c = 0
            sign_ext = mask if (res & msb) else 0
            v = 1 if res_hi != sign_ext else 0
        z = 1 if prod == 0 else 0
        n = (prod >> (2 * width - 1)) & 1
        fl = (parity_even(res, width) << 4) | (v << 3) | (c << 2) | (n << 1) | z
        return res, res_hi, fl

    return 0, 0, (parity_even(0, width) << 4) | 1


@cocotb.test()
async def test_alu_cocotb_golden(dut):
    """Verify DUT against Python golden model across all opcodes and 2,000 random vectors."""
    has_mul = os.environ.get("ALU_HAS_MUL", "0") == "1"
    latency = int(os.environ.get("ALU_LATENCY", "2"))

    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())

    dut.rst_n.value = 0
    dut.en.value = 0
    dut.test_mode.value = 0
    dut.a.value = 0
    dut.b.value = 0
    dut.opcode.value = 0
    dut.carry_in.value = 0
    for _ in range(3):
        await RisingEdge(dut.clk)
    dut.rst_n.value = 1

    q = deque([(0, 0, 0, 0)] * (latency - 1), maxlen=latency - 1)
    held = (0, 0, 0)
    rng = random.Random(2026)

    vectors = []
    # All 28 opcodes on corner operands
    for op in range(28):
        for a, b, cin in [(0, 0, 0), (0xFFFF, 1, 1), (0x8000, 0x7FFF, 0), (0x5555, 16, 1)]:
            vectors.append((1, a, b, op, cin))
    # 2000 random vectors
    for _ in range(2000):
        en = 0 if rng.randint(0, 9) == 0 else 1
        a = rng.randint(0, 0xFFFF)
        b = rng.randint(0, 0xFFFF)
        op = rng.randint(0, 29)
        cin = rng.randint(0, 1)
        vectors.append((en, a, b, op, cin))
    # Drain
    vectors.extend([(0, 0, 0, 0, 0)] * (latency + 1))

    checked = 0
    for en, a, b, op, cin in vectors:
        dut.en.value = en
        dut.a.value = a
        dut.b.value = b
        dut.opcode.value = op
        dut.carry_in.value = cin

        exp = golden_alu(a, b, op, cin, has_mul)
        await RisingEdge(dut.clk)
        await Timer(1, unit="ns")

        exp_en, exp_r, exp_hi, exp_f = q[0]
        got_v = int(dut.valid_out.value)
        assert got_v == exp_en, f"valid_out mismatch: got {got_v}, exp {exp_en}"
        if exp_en:
            got_r = int(dut.result.value)
            got_hi = int(dut.result_hi.value)
            got_f = int(dut.flags.value)
            assert (got_r, got_hi, got_f) == (exp_r, exp_hi, exp_f), (
                f"Mismatch got=({got_r:#x}, {got_hi:#x}, {got_f:#07b}) "
                f"exp=({exp_r:#x}, {exp_hi:#x}, {exp_f:#07b})"
            )
            held = (got_r, got_hi, got_f)
        else:
            assert (int(dut.result.value), int(dut.result_hi.value), int(dut.flags.value)) == held

        q.append((en, exp[0], exp[1], exp[2]))
        checked += 1

    dut._log.info(f"cocotb golden check PASSED ({checked} cycles verified)")
