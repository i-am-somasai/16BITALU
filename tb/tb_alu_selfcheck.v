`timescale 1ns/1ps
`include "alu_defines.vh"

// Parameterized Self-Checking Testbench for alu_top
// - Directed corner cases (0, all-1s, signed min/max overflow, carry chains, out-of-range shifts, reset, en gating)
// - Constrained-random regression (NUM_RANDOM cycles with fixed SEED)
// - Functional coverage (opcode x flag outcomes + operand corner classes)
module tb_alu_selfcheck;
    parameter integer WIDTH      = 16;
    parameter integer ADDER_ARCH = `ADDER_CLA;
    parameter integer MUL_ARCH   = `MUL_WALLACE;
    parameter integer PIPELINE   = 0;
    parameter integer LOW_POWER  = 0;
    parameter integer NUM_RANDOM = 100000;
    parameter integer SEED       = 32'h1357_2468;

    localparam integer LATENCY = (PIPELINE != 0) ? 3 : 2;
    localparam [WIDTH-1:0] ALL_ONES   = {WIDTH{1'b1}};
    localparam [WIDTH-1:0] SIGNED_MIN = {1'b1, {(WIDTH-1){1'b0}}};
    localparam [WIDTH-1:0] SIGNED_MAX = {1'b0, {(WIDTH-1){1'b1}}};

    reg              clk;
    reg              rst_n;
    reg              en;
    reg              test_mode;
    reg  [WIDTH-1:0] a;
    reg  [WIDTH-1:0] b;
    reg  [4:0]       opcode;
    reg              carry_in;

    wire [WIDTH-1:0] result;
    wire [WIDTH-1:0] result_hi;
    wire [4:0]       flags;
    wire             valid_out;

    alu_top #(
        .WIDTH      (WIDTH),
        .ADDER_ARCH (ADDER_ARCH),
        .MUL_ARCH   (MUL_ARCH),
        .PIPELINE   (PIPELINE),
        .LOW_POWER  (LOW_POWER)
    ) dut (
        .clk       (clk),
        .rst_n     (rst_n),
        .en        (en),
        .test_mode (test_mode),
        .a         (a),
        .b         (b),
        .opcode    (opcode),
        .carry_in  (carry_in),
        .result    (result),
        .result_hi (result_hi),
        .flags     (flags),
        .valid_out (valid_out)
    );

    initial begin
        clk = 1'b0;
        forever #5 clk = ~clk;
    end

    // Pipeline scoreboard queues (depth = LATENCY)
    reg [WIDTH-1:0] exp_res_q   [0:3];
    reg [WIDTH-1:0] exp_hi_q    [0:3];
    reg [4:0]       exp_flags_q [0:3];
    reg             exp_val_q   [0:3];

    reg [WIDTH-1:0] hold_res;
    reg [WIDTH-1:0] hold_hi;
    reg [4:0]       hold_flags;

    integer pass_cnt;
    integer fail_cnt;
    integer rng_seed;

    // Coverage counters
    integer cov_op_cnt     [0:31];
    integer cov_flag_one   [0:4];
    integer cov_flag_zero  [0:4];
    integer cov_op_flag1   [0:159]; // op * 5 + flag_bit
    integer cov_op_flag0   [0:159];
    integer cov_corner_zero;
    integer cov_corner_ones;
    integer cov_corner_smin;
    integer cov_corner_smax;
    integer cov_corner_msb;
    integer cov_corner_general;

    // Golden reference model task
    task compute_golden;
        input  [WIDTH-1:0] in_a;
        input  [WIDTH-1:0] in_b;
        input  [4:0]       in_op;
        input              in_cin;
        output [WIDTH-1:0] g_res;
        output [WIDTH-1:0] g_hi;
        output [4:0]       g_flags;

        reg [WIDTH:0]     tmp_add;
        reg [WIDTH-1:0]   op_a;
        reg [WIDTH-1:0]   op_b;
        reg               op_cin;
        reg               ovf;
        reg [2*WIDTH-1:0] tmp_mul;
        reg signed [2*WIDTH-1:0] tmp_muls;
        integer           sh_amt;
        reg [WIDTH-1:0]   sh_tmp;
        reg               sh_c;
        begin
            g_res   = {WIDTH{1'b0}};
            g_hi    = {WIDTH{1'b0}};
            g_flags = 5'd0;
            tmp_add = {(WIDTH+1){1'b0}};
            op_a    = in_a;
            op_b    = in_b;
            op_cin  = 1'b0;
            ovf     = 1'b0;
            tmp_mul = {(2*WIDTH){1'b0}};
            tmp_muls = {(2*WIDTH){1'b0}};
            sh_amt  = 0;
            sh_tmp  = {WIDTH{1'b0}};
            sh_c    = 1'b0;

            case (in_op)
                `OP_NOP: begin
                    g_res = {WIDTH{1'b0}};
                    g_flags[`FLAG_Z] = 1'b1;
                    g_flags[`FLAG_P] = ~^({WIDTH{1'b0}});
                end
                `OP_ADD, `OP_ADC, `OP_SUB, `OP_SBC, `OP_INC, `OP_DEC, `OP_NEG, `OP_CMP: begin
                    case (in_op)
                        `OP_ADD: begin op_a = in_a; op_b = in_b;  op_cin = 1'b0; end
                        `OP_ADC: begin op_a = in_a; op_b = in_b;  op_cin = in_cin; end
                        `OP_SUB,
                        `OP_CMP: begin op_a = in_a; op_b = ~in_b; op_cin = 1'b1; end
                        `OP_SBC: begin op_a = in_a; op_b = ~in_b; op_cin = in_cin; end
                        `OP_INC: begin op_a = in_a; op_b = {WIDTH{1'b0}}; op_cin = 1'b1; end
                        `OP_DEC: begin op_a = in_a; op_b = ~({{(WIDTH-1){1'b0}}, 1'b1}); op_cin = 1'b1; end
                        default: begin op_a = {WIDTH{1'b0}}; op_b = ~in_a; op_cin = 1'b1; end
                    endcase
                    tmp_add = {1'b0, op_a} + {1'b0, op_b} + {{WIDTH{1'b0}}, op_cin};
                    ovf     = (op_a[WIDTH-1] == op_b[WIDTH-1]) && (tmp_add[WIDTH-1] != op_a[WIDTH-1]);
                    g_res   = (in_op == `OP_CMP) ? {WIDTH{1'b0}} : tmp_add[WIDTH-1:0];
                    g_flags[`FLAG_Z] = (tmp_add[WIDTH-1:0] == {WIDTH{1'b0}});
                    g_flags[`FLAG_N] = tmp_add[WIDTH-1];
                    g_flags[`FLAG_C] = tmp_add[WIDTH];
                    g_flags[`FLAG_V] = ovf;
                    g_flags[`FLAG_P] = ~^(tmp_add[WIDTH-1:0]);
                end
                `OP_AND:   begin g_res = in_a & in_b;    g_flags = {~^g_res, 1'b0, 1'b0, g_res[WIDTH-1], (g_res == 0)}; end
                `OP_OR:    begin g_res = in_a | in_b;    g_flags = {~^g_res, 1'b0, 1'b0, g_res[WIDTH-1], (g_res == 0)}; end
                `OP_XOR:   begin g_res = in_a ^ in_b;    g_flags = {~^g_res, 1'b0, 1'b0, g_res[WIDTH-1], (g_res == 0)}; end
                `OP_NOT:   begin g_res = ~in_a;          g_flags = {~^g_res, 1'b0, 1'b0, g_res[WIDTH-1], (g_res == 0)}; end
                `OP_NAND:  begin g_res = ~(in_a & in_b); g_flags = {~^g_res, 1'b0, 1'b0, g_res[WIDTH-1], (g_res == 0)}; end
                `OP_NOR:   begin g_res = ~(in_a | in_b); g_flags = {~^g_res, 1'b0, 1'b0, g_res[WIDTH-1], (g_res == 0)}; end
                `OP_XNOR:  begin g_res = ~(in_a ^ in_b); g_flags = {~^g_res, 1'b0, 1'b0, g_res[WIDTH-1], (g_res == 0)}; end
                `OP_PASSB: begin g_res = in_b;           g_flags = {~^g_res, 1'b0, 1'b0, g_res[WIDTH-1], (g_res == 0)}; end
                `OP_MINU:  begin g_res = (in_a < in_b) ? in_a : in_b; g_flags = {~^g_res, 1'b0, 1'b0, g_res[WIDTH-1], (g_res == 0)}; end
                `OP_MAXU:  begin g_res = (in_a > in_b) ? in_a : in_b; g_flags = {~^g_res, 1'b0, 1'b0, g_res[WIDTH-1], (g_res == 0)}; end
                `OP_MINS:  begin g_res = ($signed(in_a) < $signed(in_b)) ? in_a : in_b; g_flags = {~^g_res, 1'b0, 1'b0, g_res[WIDTH-1], (g_res == 0)}; end
                `OP_MAXS:  begin g_res = ($signed(in_a) > $signed(in_b)) ? in_a : in_b; g_flags = {~^g_res, 1'b0, 1'b0, g_res[WIDTH-1], (g_res == 0)}; end
                `OP_SLL: begin
                    if (in_b >= WIDTH) begin
                        g_res = {WIDTH{1'b0}};
                        sh_c  = (in_b == WIDTH) ? in_a[0] : 1'b0;
                    end else begin
                        sh_amt = in_b;
                        g_res  = in_a << sh_amt;
                        sh_c   = (sh_amt == 0) ? 1'b0 : in_a[WIDTH - sh_amt];
                    end
                    g_flags = {~^g_res, 1'b0, sh_c, g_res[WIDTH-1], (g_res == 0)};
                end
                `OP_SRL: begin
                    if (in_b >= WIDTH) begin
                        g_res = {WIDTH{1'b0}};
                        sh_c  = (in_b == WIDTH) ? in_a[WIDTH-1] : 1'b0;
                    end else begin
                        sh_amt = in_b;
                        g_res  = in_a >> sh_amt;
                        sh_c   = (sh_amt == 0) ? 1'b0 : in_a[sh_amt - 1];
                    end
                    g_flags = {~^g_res, 1'b0, sh_c, g_res[WIDTH-1], (g_res == 0)};
                end
                `OP_SRA: begin
                    if (in_b >= WIDTH) begin
                        g_res = {WIDTH{in_a[WIDTH-1]}};
                        sh_c  = in_a[WIDTH-1];
                    end else begin
                        sh_amt = in_b;
                        g_res  = $signed(in_a) >>> sh_amt;
                        sh_c   = (sh_amt == 0) ? 1'b0 : in_a[sh_amt - 1];
                    end
                    g_flags = {~^g_res, 1'b0, sh_c, g_res[WIDTH-1], (g_res == 0)};
                end
                `OP_ROL: begin
                    sh_amt = (WIDTH <= 8) ? in_b[2:0] : (WIDTH <= 16) ? in_b[3:0] : in_b[4:0];
                    if (WIDTH == 24 && sh_amt >= 24) sh_amt = sh_amt - 24;
                    g_res = (sh_amt == 0) ? in_a : ((in_a << sh_amt) | (in_a >> (WIDTH - sh_amt)));
                    sh_c  = (sh_amt == 0) ? 1'b0 : g_res[0];
                    g_flags = {~^g_res, 1'b0, sh_c, g_res[WIDTH-1], (g_res == 0)};
                end
                `OP_ROR: begin
                    sh_amt = (WIDTH <= 8) ? in_b[2:0] : (WIDTH <= 16) ? in_b[3:0] : in_b[4:0];
                    if (WIDTH == 24 && sh_amt >= 24) sh_amt = sh_amt - 24;
                    g_res = (sh_amt == 0) ? in_a : ((in_a >> sh_amt) | (in_a << (WIDTH - sh_amt)));
                    sh_c  = (sh_amt == 0) ? 1'b0 : g_res[WIDTH-1];
                    g_flags = {~^g_res, 1'b0, sh_c, g_res[WIDTH-1], (g_res == 0)};
                end
                `OP_MUL: begin
                    if (MUL_ARCH == `MUL_NONE) begin
                        g_res = {WIDTH{1'b0}};
                        g_hi  = {WIDTH{1'b0}};
                        g_flags = {~^({WIDTH{1'b0}}), 1'b0, 1'b0, 1'b0, 1'b1};
                    end else begin
                        tmp_mul = {{WIDTH{1'b0}}, in_a} * {{WIDTH{1'b0}}, in_b};
                        g_res = tmp_mul[WIDTH-1:0];
                        g_hi  = tmp_mul[2*WIDTH-1:WIDTH];
                        g_flags[`FLAG_Z] = (tmp_mul == 0);
                        g_flags[`FLAG_N] = tmp_mul[2*WIDTH-1];
                        g_flags[`FLAG_C] = |g_hi;
                        g_flags[`FLAG_V] = |g_hi;
                        g_flags[`FLAG_P] = ~^g_res;
                    end
                end
                `OP_MULS: begin
                    if (MUL_ARCH == `MUL_NONE) begin
                        g_res = {WIDTH{1'b0}};
                        g_hi  = {WIDTH{1'b0}};
                        g_flags = {~^({WIDTH{1'b0}}), 1'b0, 1'b0, 1'b0, 1'b1};
                    end else begin
                        tmp_muls = $signed({{WIDTH{in_a[WIDTH-1]}}, in_a}) *
                                   $signed({{WIDTH{in_b[WIDTH-1]}}, in_b});
                        g_res = tmp_muls[WIDTH-1:0];
                        g_hi  = tmp_muls[2*WIDTH-1:WIDTH];
                        g_flags[`FLAG_Z] = (tmp_muls == 0);
                        g_flags[`FLAG_N] = tmp_muls[2*WIDTH-1];
                        g_flags[`FLAG_C] = 1'b0;
                        g_flags[`FLAG_V] = (g_hi != {WIDTH{g_res[WIDTH-1]}});
                        g_flags[`FLAG_P] = ~^g_res;
                    end
                end
                default: begin
                    g_res = {WIDTH{1'b0}};
                    g_flags[`FLAG_Z] = 1'b1;
                    g_flags[`FLAG_P] = ~^({WIDTH{1'b0}});
                end
            endcase
        end
    endtask

    task step_and_check;
        input             in_en;
        input             in_te;
        input [WIDTH-1:0] in_a;
        input [WIDTH-1:0] in_b;
        input [4:0]       in_op;
        input             in_cin;

        reg [WIDTH-1:0] g_res;
        reg [WIDTH-1:0] g_hi;
        reg [4:0]       g_flags;
        integer         k;
        begin
            en        = in_en;
            test_mode = in_te;
            a         = in_a;
            b         = in_b;
            opcode    = in_op;
            carry_in  = in_cin;

            compute_golden(in_a, in_b, in_op, in_cin, g_res, g_hi, g_flags);

            // Coverage update for valid inputs
            if (in_en) begin
                cov_op_cnt[in_op] = cov_op_cnt[in_op] + 1;
                for (k = 0; k < 5; k = k + 1) begin
                    if (g_flags[k]) begin
                        cov_flag_one[k]             = cov_flag_one[k] + 1;
                        cov_op_flag1[in_op*5 + k]   = cov_op_flag1[in_op*5 + k] + 1;
                    end else begin
                        cov_flag_zero[k]            = cov_flag_zero[k] + 1;
                        cov_op_flag0[in_op*5 + k]   = cov_op_flag0[in_op*5 + k] + 1;
                    end
                end
                if (in_a == 0 || in_b == 0)                   cov_corner_zero = cov_corner_zero + 1;
                if (in_a == ALL_ONES || in_b == ALL_ONES)     cov_corner_ones = cov_corner_ones + 1;
                if (in_a == SIGNED_MIN || in_b == SIGNED_MIN) cov_corner_smin = cov_corner_smin + 1;
                if (in_a == SIGNED_MAX || in_b == SIGNED_MAX) cov_corner_smax = cov_corner_smax + 1;
                if (in_a[WIDTH-1] || in_b[WIDTH-1])           cov_corner_msb  = cov_corner_msb + 1;
                cov_corner_general = cov_corner_general + 1;
            end

            @(posedge clk);
            #1;

            // Check output matching stage (LATENCY-2 cycles ago before advancing queue)
            if (valid_out !== exp_val_q[LATENCY-2]) begin
                $display("FAIL [valid_out] time=%0t got=%b exp=%b", $time, valid_out, exp_val_q[LATENCY-2]);
                fail_cnt = fail_cnt + 1;
            end else if (exp_val_q[LATENCY-2]) begin
                if (result !== exp_res_q[LATENCY-2] ||
                    result_hi !== exp_hi_q[LATENCY-2] ||
                    flags !== exp_flags_q[LATENCY-2]) begin
                    $display("FAIL [data] time=%0t res=%h (exp %h) hi=%h (exp %h) flags=%b (exp %b)",
                             $time, result, exp_res_q[LATENCY-2],
                             result_hi, exp_hi_q[LATENCY-2],
                             flags, exp_flags_q[LATENCY-2]);
                    fail_cnt = fail_cnt + 1;
                end else begin
                    pass_cnt = pass_cnt + 1;
                end
                hold_res   = result;
                hold_hi    = result_hi;
                hold_flags = flags;
            end else begin
                // Idle hold check: outputs must remain stable
                if (result !== hold_res || result_hi !== hold_hi || flags !== hold_flags) begin
                    $display("FAIL [hold] time=%0t res=%h (held %h) hi=%h (held %h) flags=%b (held %b)",
                             $time, result, hold_res, result_hi, hold_hi, flags, hold_flags);
                    fail_cnt = fail_cnt + 1;
                end else begin
                    pass_cnt = pass_cnt + 1;
                end
            end

            if (fail_cnt > 10) begin
                $display("ABORT: >10 failures.");
                $finish;
            end

            // Advance pipeline queue
            for (k = 3; k > 0; k = k - 1) begin
                exp_res_q[k]   = exp_res_q[k-1];
                exp_hi_q[k]    = exp_hi_q[k-1];
                exp_flags_q[k] = exp_flags_q[k-1];
                exp_val_q[k]   = exp_val_q[k-1];
            end
            exp_res_q[0]   = g_res;
            exp_hi_q[0]    = g_hi;
            exp_flags_q[0] = g_flags;
            exp_val_q[0]   = in_en;
        end
    endtask

    integer i, op_i;
    reg [WIDTH-1:0] r_a, r_b;
    reg [4:0]       r_op;
    reg             r_cin;
    reg             r_en;
    integer         covered_ops;
    integer         covered_flags;

    initial begin
        pass_cnt = 0;
        fail_cnt = 0;
        rng_seed = SEED;
        for (i = 0; i < 4; i = i + 1) begin
            exp_res_q[i]   = {WIDTH{1'b0}};
            exp_hi_q[i]    = {WIDTH{1'b0}};
            exp_flags_q[i] = 5'd0;
            exp_val_q[i]   = 1'b0;
        end
        for (i = 0; i < 32; i = i + 1) begin
            cov_op_cnt[i] = 0;
        end
        for (i = 0; i < 160; i = i + 1) begin
            cov_op_flag1[i] = 0;
            cov_op_flag0[i] = 0;
        end
        for (i = 0; i < 5; i = i + 1) begin
            cov_flag_one[i]  = 0;
            cov_flag_zero[i] = 0;
        end
        cov_corner_zero    = 0;
        cov_corner_ones    = 0;
        cov_corner_smin    = 0;
        cov_corner_smax    = 0;
        cov_corner_msb     = 0;
        cov_corner_general = 0;

        hold_res   = {WIDTH{1'b0}};
        hold_hi    = {WIDTH{1'b0}};
        hold_flags = 5'd0;

        // Synchronous reset sequence (including en=0 during reset to verify ICG reset)
        rst_n = 1'b0; en = 1'b0; test_mode = 1'b0;
        a = ALL_ONES; b = ALL_ONES; opcode = `OP_ADD; carry_in = 1'b1;
        repeat (4) begin
            @(posedge clk);
            #1;
        end
        if (result !== 0 || result_hi !== 0 || flags !== 0 || valid_out !== 0) begin
            $display("FAIL [reset]: non-zero state after reset");
            fail_cnt = fail_cnt + 1;
        end
        rst_n = 1'b1;

        // ---------------------------------------------------------------------
        // 1. Directed Corner-Case Suite
        // ---------------------------------------------------------------------
        // Full carry propagation chains & overflow corners
        step_and_check(1'b1, 1'b0, {WIDTH{1'b0}}, {WIDTH{1'b0}}, `OP_ADD, 1'b0);
        step_and_check(1'b1, 1'b0, ALL_ONES, {{(WIDTH-1){1'b0}}, 1'b1}, `OP_ADD, 1'b0);
        step_and_check(1'b1, 1'b0, SIGNED_MAX, {{(WIDTH-1){1'b0}}, 1'b1}, `OP_ADD, 1'b0);
        step_and_check(1'b1, 1'b0, SIGNED_MIN, ALL_ONES, `OP_ADD, 1'b0);
        step_and_check(1'b1, 1'b0, ALL_ONES, {WIDTH{1'b0}}, `OP_ADC, 1'b1);
        step_and_check(1'b1, 1'b0, {WIDTH{1'b0}}, {{(WIDTH-1){1'b0}}, 1'b1}, `OP_SUB, 1'b0);
        step_and_check(1'b1, 1'b0, SIGNED_MIN, {{(WIDTH-1){1'b0}}, 1'b1}, `OP_SUB, 1'b0);
        step_and_check(1'b1, 1'b0, SIGNED_MIN, {WIDTH{1'b0}}, `OP_SBC, 1'b0);
        step_and_check(1'b1, 1'b0, ALL_ONES, {WIDTH{1'b0}}, `OP_INC, 1'b0);
        step_and_check(1'b1, 1'b0, SIGNED_MAX, {WIDTH{1'b0}}, `OP_INC, 1'b0);
        step_and_check(1'b1, 1'b0, {WIDTH{1'b0}}, {WIDTH{1'b0}}, `OP_DEC, 1'b0);
        step_and_check(1'b1, 1'b0, SIGNED_MIN, {WIDTH{1'b0}}, `OP_DEC, 1'b0);
        step_and_check(1'b1, 1'b0, {WIDTH{1'b0}}, {WIDTH{1'b0}}, `OP_NEG, 1'b0);
        step_and_check(1'b1, 1'b0, SIGNED_MIN, {WIDTH{1'b0}}, `OP_NEG, 1'b0);

        // Shifts & rotates: 0, 1, WIDTH-1, WIDTH, >WIDTH
        for (op_i = `OP_SLL; op_i <= `OP_ROR; op_i = op_i + 1) begin
            step_and_check(1'b1, 1'b0, {1'b1, {(WIDTH-2){1'b0}}, 1'b1}, 0,           op_i[4:0], 1'b0);
            step_and_check(1'b1, 1'b0, {1'b1, {(WIDTH-2){1'b0}}, 1'b1}, 1,           op_i[4:0], 1'b0);
            step_and_check(1'b1, 1'b0, {1'b1, {(WIDTH-2){1'b0}}, 1'b1}, WIDTH - 1,   op_i[4:0], 1'b0);
            step_and_check(1'b1, 1'b0, {1'b1, {(WIDTH-2){1'b0}}, 1'b1}, WIDTH,       op_i[4:0], 1'b0);
            step_and_check(1'b1, 1'b0, {1'b1, {(WIDTH-2){1'b0}}, 1'b1}, WIDTH + 5,   op_i[4:0], 1'b0);
        end

        // Logic, CMP, MIN/MAX, MUL/MULS corner cases
        for (op_i = 0; op_i <= `OP_MULS; op_i = op_i + 1) begin
            step_and_check(1'b1, 1'b0, {WIDTH{1'b0}}, {WIDTH{1'b0}}, op_i[4:0], 1'b0);
            step_and_check(1'b1, 1'b0, ALL_ONES, ALL_ONES, op_i[4:0], 1'b1);
            step_and_check(1'b1, 1'b0, SIGNED_MIN, SIGNED_MAX, op_i[4:0], 1'b0);
            step_and_check(1'b1, 1'b0, SIGNED_MIN, SIGNED_MIN, op_i[4:0], 1'b1);
        end

        // Idle hold & ICG test_mode checks
        step_and_check(1'b0, 1'b0, ALL_ONES, SIGNED_MAX, `OP_ADD, 1'b1);
        step_and_check(1'b0, 1'b0, {WIDTH{1'b0}}, ALL_ONES, `OP_XOR, 1'b0);
        step_and_check(1'b0, 1'b1, SIGNED_MIN, SIGNED_MAX, `OP_SUB, 1'b0);
        step_and_check(1'b1, 1'b1, ALL_ONES, ALL_ONES, `OP_MUL, 1'b0);

        // ---------------------------------------------------------------------
        // 2. Constrained-Random Suite (NUM_RANDOM cycles)
        // ---------------------------------------------------------------------
        for (i = 0; i < NUM_RANDOM; i = i + 1) begin
            r_a   = $random(rng_seed);
            r_b   = $random(rng_seed);
            r_op  = ($urandom(rng_seed) % 30); // covers 0..27 valid + 28..29 reserved
            r_cin = $urandom(rng_seed) & 1'b1;
            r_en  = (($urandom(rng_seed) % 8) != 0); // ~87.5% active, 12.5% idle gating

            // Bias 15% of shift ops into valid [0..WIDTH] range
            if ((r_op >= `OP_SLL && r_op <= `OP_ROR) && (($urandom(rng_seed) % 4) != 0)) begin
                r_b = $urandom(rng_seed) % (WIDTH + 2);
            end
            // Bias 10% into corner values
            if (($urandom(rng_seed) % 10) == 0) begin
                case ($urandom(rng_seed) % 4)
                    0: r_a = {WIDTH{1'b0}};
                    1: r_a = ALL_ONES;
                    2: r_a = SIGNED_MIN;
                    default: r_a = SIGNED_MAX;
                endcase
            end

            step_and_check(r_en, 1'b0, r_a, r_b, r_op, r_cin);
        end

        // Drain pipeline
        repeat (LATENCY + 1) begin
            step_and_check(1'b0, 1'b0, {WIDTH{1'b0}}, {WIDTH{1'b0}}, `OP_NOP, 1'b0);
        end

        // Coverage summary
        covered_ops = 0;
        for (i = 0; i <= `OP_MULS; i = i + 1) begin
            if (cov_op_cnt[i] > 0) covered_ops = covered_ops + 1;
        end
        covered_flags = 0;
        for (i = 0; i < 5; i = i + 1) begin
            if (cov_flag_one[i] > 0 && cov_flag_zero[i] > 0)
                covered_flags = covered_flags + 1;
        end

        $display("================================================================");
        $display("SELF-CHECK CONFIG: WIDTH=%0d ADDER=%0d MUL=%0d PIPE=%0d LP=%0d",
                 WIDTH, ADDER_ARCH, MUL_ARCH, PIPELINE, LOW_POWER);
        $display("Vectors Checked : %0d PASS, %0d FAIL", pass_cnt, fail_cnt);
        $display("Opcode Coverage : %0d / 28 active opcodes hit", covered_ops);
        $display("Flag Coverage   : %0d / 5 flags hit both 0 and 1 (Z0=%0d Z1=%0d N1=%0d C1=%0d V1=%0d P1=%0d)",
                 covered_flags, cov_flag_zero[0], cov_flag_one[0], cov_flag_one[1],
                 cov_flag_one[2], cov_flag_one[3], cov_flag_one[4]);
        $display("Corner Classes  : zero=%0d ones=%0d smin=%0d smax=%0d msb=%0d total=%0d",
                 cov_corner_zero, cov_corner_ones, cov_corner_smin, cov_corner_smax,
                 cov_corner_msb, cov_corner_general);
        $display("Opcode x Flag(1): op | count | Z=1 | N=1 | C=1 | V=1 | P=1");
        for (i = 0; i <= `OP_MULS; i = i + 1) begin
            $display("  0x%02h | %5d | %4d | %4d | %4d | %4d | %4d",
                     i, cov_op_cnt[i],
                     cov_op_flag1[i*5+0], cov_op_flag1[i*5+1], cov_op_flag1[i*5+2],
                     cov_op_flag1[i*5+3], cov_op_flag1[i*5+4]);
        end

        if (fail_cnt == 0 && covered_ops == 28 && covered_flags == 5) begin
            $display("STATUS: PASS");
            $display("================================================================");
        end else begin
            $display("STATUS: FAIL");
            $display("================================================================");
            $fatal(1, "Verification failed or incomplete coverage!");
        end
        $finish;
    end
endmodule
