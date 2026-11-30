`timescale 1ns/1ps
`include "alu_defines.vh"

`ifndef TOP_MODULE
  `define TOP_MODULE alu16_ripple_top
`endif
`ifndef HAS_MUL
  `define HAS_MUL 0
`endif
`ifndef LATENCY
  `define LATENCY 2
`endif
`ifndef TOP_NAME
  `define TOP_NAME "alu16_ripple_top"
`endif
`ifndef VCD_FILE
  `define VCD_FILE "sim/gls.vcd"
`endif
`ifndef CLK_HALF_PERIOD
  `define CLK_HALF_PERIOD 5.0
`endif

// Gate-Level Netlist Self-Checking Testbench & Representative VCD Generator
module tb_gls;
    localparam integer WIDTH   = 16;
    localparam integer LATENCY = `LATENCY;
    localparam integer HAS_MUL = `HAS_MUL;

    reg         clk;
    reg         rst_n;
    reg         en;
    reg         test_mode;
    reg  [15:0] a;
    reg  [15:0] b;
    reg  [4:0]  opcode;
    reg         carry_in;

    wire [15:0] result;
    wire [15:0] result_hi;
    wire [4:0]  flags;
    wire        valid_out;

    `TOP_MODULE dut (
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
        forever #(`CLK_HALF_PERIOD) clk = ~clk;
    end

    reg [15:0] exp_res_q   [0:3];
    reg [15:0] exp_hi_q    [0:3];
    reg [4:0]  exp_flags_q [0:3];
    reg        exp_val_q   [0:3];
    reg [15:0] hold_res, hold_hi;
    reg [4:0]  hold_flags;

    integer pass_cnt, fail_cnt, rng_seed, i, op_i;

    task compute_golden;
        input  [15:0] in_a, in_b;
        input  [4:0]  in_op;
        input         in_cin;
        output [15:0] g_res, g_hi;
        output [4:0]  g_flags;

        reg [16:0] tmp_add;
        reg [15:0] op_a, op_b;
        reg        op_cin, ovf, sh_c;
        reg [31:0] tmp_mul;
        reg signed [31:0] tmp_muls;
        integer    sh_amt;
        begin
            g_res = 16'd0; g_hi = 16'd0; g_flags = 5'd0;
            tmp_add = 17'd0; op_a = in_a; op_b = in_b; op_cin = 1'b0; ovf = 1'b0;
            tmp_mul = 32'd0; tmp_muls = 32'sd0; sh_amt = 0; sh_c = 1'b0;
            case (in_op)
                `OP_NOP: begin
                    g_res = 16'd0; g_flags = {~^(16'd0), 4'b0001};
                end
                `OP_ADD, `OP_ADC, `OP_SUB, `OP_SBC, `OP_INC, `OP_DEC, `OP_NEG, `OP_CMP: begin
                    case (in_op)
                        `OP_ADD: begin op_a = in_a;  op_b = in_b;    op_cin = 1'b0; end
                        `OP_ADC: begin op_a = in_a;  op_b = in_b;    op_cin = in_cin; end
                        `OP_SUB,
                        `OP_CMP: begin op_a = in_a;  op_b = ~in_b;   op_cin = 1'b1; end
                        `OP_SBC: begin op_a = in_a;  op_b = ~in_b;   op_cin = in_cin; end
                        `OP_INC: begin op_a = in_a;  op_b = 16'd0;   op_cin = 1'b1; end
                        `OP_DEC: begin op_a = in_a;  op_b = ~16'd1;  op_cin = 1'b1; end
                        default: begin op_a = 16'd0; op_b = ~in_a;   op_cin = 1'b1; end
                    endcase
                    tmp_add = {1'b0, op_a} + {1'b0, op_b} + {16'd0, op_cin};
                    ovf     = (op_a[15] == op_b[15]) && (tmp_add[15] != op_a[15]);
                    g_res   = (in_op == `OP_CMP) ? 16'd0 : tmp_add[15:0];
                    g_flags = {~^tmp_add[15:0], ovf, tmp_add[16], tmp_add[15], (tmp_add[15:0] == 16'd0)};
                end
                `OP_AND:   begin g_res = in_a & in_b;    g_flags = {~^g_res, 2'b00, g_res[15], (g_res == 0)}; end
                `OP_OR:    begin g_res = in_a | in_b;    g_flags = {~^g_res, 2'b00, g_res[15], (g_res == 0)}; end
                `OP_XOR:   begin g_res = in_a ^ in_b;    g_flags = {~^g_res, 2'b00, g_res[15], (g_res == 0)}; end
                `OP_NOT:   begin g_res = ~in_a;          g_flags = {~^g_res, 2'b00, g_res[15], (g_res == 0)}; end
                `OP_NAND:  begin g_res = ~(in_a & in_b); g_flags = {~^g_res, 2'b00, g_res[15], (g_res == 0)}; end
                `OP_NOR:   begin g_res = ~(in_a | in_b); g_flags = {~^g_res, 2'b00, g_res[15], (g_res == 0)}; end
                `OP_XNOR:  begin g_res = ~(in_a ^ in_b); g_flags = {~^g_res, 2'b00, g_res[15], (g_res == 0)}; end
                `OP_PASSB: begin g_res = in_b;           g_flags = {~^g_res, 2'b00, g_res[15], (g_res == 0)}; end
                `OP_MINU:  begin g_res = (in_a < in_b) ? in_a : in_b; g_flags = {~^g_res, 2'b00, g_res[15], (g_res == 0)}; end
                `OP_MAXU:  begin g_res = (in_a > in_b) ? in_a : in_b; g_flags = {~^g_res, 2'b00, g_res[15], (g_res == 0)}; end
                `OP_MINS:  begin g_res = ($signed(in_a) < $signed(in_b)) ? in_a : in_b; g_flags = {~^g_res, 2'b00, g_res[15], (g_res == 0)}; end
                `OP_MAXS:  begin g_res = ($signed(in_a) > $signed(in_b)) ? in_a : in_b; g_flags = {~^g_res, 2'b00, g_res[15], (g_res == 0)}; end
                `OP_SLL: begin
                    if (in_b >= 16) begin g_res = 0; sh_c = (in_b == 16) ? in_a[0] : 1'b0; end
                    else begin sh_amt = in_b; g_res = in_a << sh_amt; sh_c = (sh_amt == 0) ? 1'b0 : in_a[16 - sh_amt]; end
                    g_flags = {~^g_res, 1'b0, sh_c, g_res[15], (g_res == 0)};
                end
                `OP_SRL: begin
                    if (in_b >= 16) begin g_res = 0; sh_c = (in_b == 16) ? in_a[15] : 1'b0; end
                    else begin sh_amt = in_b; g_res = in_a >> sh_amt; sh_c = (sh_amt == 0) ? 1'b0 : in_a[sh_amt - 1]; end
                    g_flags = {~^g_res, 1'b0, sh_c, g_res[15], (g_res == 0)};
                end
                `OP_SRA: begin
                    if (in_b >= 16) begin g_res = {16{in_a[15]}}; sh_c = in_a[15]; end
                    else begin sh_amt = in_b; g_res = $signed(in_a) >>> sh_amt; sh_c = (sh_amt == 0) ? 1'b0 : in_a[sh_amt - 1]; end
                    g_flags = {~^g_res, 1'b0, sh_c, g_res[15], (g_res == 0)};
                end
                `OP_ROL: begin
                    sh_amt = in_b[3:0];
                    g_res  = (sh_amt == 0) ? in_a : ((in_a << sh_amt) | (in_a >> (16 - sh_amt)));
                    sh_c   = (sh_amt == 0) ? 1'b0 : g_res[0];
                    g_flags = {~^g_res, 1'b0, sh_c, g_res[15], (g_res == 0)};
                end
                `OP_ROR: begin
                    sh_amt = in_b[3:0];
                    g_res  = (sh_amt == 0) ? in_a : ((in_a >> sh_amt) | (in_a << (16 - sh_amt)));
                    sh_c   = (sh_amt == 0) ? 1'b0 : g_res[15];
                    g_flags = {~^g_res, 1'b0, sh_c, g_res[15], (g_res == 0)};
                end
                `OP_MUL: begin
                    if (HAS_MUL == 0) begin g_res = 0; g_hi = 0; g_flags = 5'b10001; end
                    else begin
                        tmp_mul = {16'd0, in_a} * {16'd0, in_b};
                        g_res = tmp_mul[15:0]; g_hi = tmp_mul[31:16];
                        g_flags = {~^g_res, |g_hi, |g_hi, tmp_mul[31], (tmp_mul == 0)};
                    end
                end
                `OP_MULS: begin
                    if (HAS_MUL == 0) begin g_res = 0; g_hi = 0; g_flags = 5'b10001; end
                    else begin
                        tmp_muls = $signed({{16{in_a[15]}}, in_a}) * $signed({{16{in_b[15]}}, in_b});
                        g_res = tmp_muls[15:0]; g_hi = tmp_muls[31:16];
                        g_flags = {~^g_res, (g_hi != {16{g_res[15]}}), 1'b0, tmp_muls[31], (tmp_muls == 0)};
                    end
                end
                default: begin g_res = 0; g_hi = 0; g_flags = 5'b10001; end
            endcase
        end
    endtask

    task step_and_check;
        input        in_en;
        input [15:0] in_a, in_b;
        input [4:0]  in_op;
        input        in_cin;
        reg [15:0] g_res, g_hi;
        reg [4:0]  g_flags;
        integer    k;
        begin
            en = in_en; test_mode = 1'b0; a = in_a; b = in_b; opcode = in_op; carry_in = in_cin;
            compute_golden(in_a, in_b, in_op, in_cin, g_res, g_hi, g_flags);

            @(posedge clk);
            #2;

            if (valid_out !== exp_val_q[LATENCY-2]) begin
                $display("GLS FAIL [valid_out] t=%0t got=%b exp=%b", $time, valid_out, exp_val_q[LATENCY-2]);
                fail_cnt = fail_cnt + 1;
            end else if (exp_val_q[LATENCY-2]) begin
                if (result !== exp_res_q[LATENCY-2] || result_hi !== exp_hi_q[LATENCY-2] || flags !== exp_flags_q[LATENCY-2]) begin
                    $display("GLS FAIL [data] t=%0t res=%h(exp %h) hi=%h(exp %h) flags=%b(exp %b)",
                             $time, result, exp_res_q[LATENCY-2], result_hi, exp_hi_q[LATENCY-2], flags, exp_flags_q[LATENCY-2]);
                    fail_cnt = fail_cnt + 1;
                end else begin
                    pass_cnt = pass_cnt + 1;
                end
                hold_res = result; hold_hi = result_hi; hold_flags = flags;
            end else begin
                if (result !== hold_res || result_hi !== hold_hi || flags !== hold_flags) begin
                    $display("GLS FAIL [hold] t=%0t", $time);
                    fail_cnt = fail_cnt + 1;
                end else begin
                    pass_cnt = pass_cnt + 1;
                end
            end
            if (fail_cnt > 10) $fatal(1, "GLS aborted after >10 failures");

            for (k = 3; k > 0; k = k - 1) begin
                exp_res_q[k]   = exp_res_q[k-1];
                exp_hi_q[k]    = exp_hi_q[k-1];
                exp_flags_q[k] = exp_flags_q[k-1];
                exp_val_q[k]   = exp_val_q[k-1];
            end
            exp_res_q[0] = g_res; exp_hi_q[0] = g_hi; exp_flags_q[0] = g_flags; exp_val_q[0] = in_en;
        end
    endtask

    reg [15:0] ra, rb;
    reg [4:0]  rop;
    reg        rcin, ren;

    initial begin
        $dumpfile(`VCD_FILE);
        $dumpvars(0, dut);

        pass_cnt = 0; fail_cnt = 0; rng_seed = 32'hCAFE_BEEF;
        for (i = 0; i < 4; i = i + 1) begin
            exp_res_q[i] = 0; exp_hi_q[i] = 0; exp_flags_q[i] = 0; exp_val_q[i] = 0;
        end
        hold_res = 0; hold_hi = 0; hold_flags = 0;

        rst_n = 1'b0; en = 1'b0; test_mode = 1'b0; a = 0; b = 0; opcode = 0; carry_in = 0;
        repeat (4) @(posedge clk);
        #2;
        rst_n = 1'b1;

        // Directed corners across all opcodes
        for (op_i = 0; op_i <= `OP_MULS; op_i = op_i + 1) begin
            step_and_check(1'b1, 16'h0000, 16'h0000, op_i[4:0], 1'b0);
            step_and_check(1'b1, 16'hFFFF, 16'h0001, op_i[4:0], 1'b1);
            step_and_check(1'b1, 16'h8000, 16'h7FFF, op_i[4:0], 1'b0);
        end

`ifndef NUM_RAND
  `define NUM_RAND 1000
`endif
        // Representative workload (default 75% active mixed ALU+MUL, 25% idle en=0) for power VCD
        for (i = 0; i < `NUM_RAND; i = i + 1) begin
            ra   = $random(rng_seed);
            rb   = $random(rng_seed);
            rop  = ($urandom(rng_seed) % 28);
            rcin = $urandom(rng_seed) & 1'b1;
`ifdef ACTIVE_PCT
            ren  = (($urandom(rng_seed) % 100) < `ACTIVE_PCT);
`else
            ren  = (($urandom(rng_seed) % 4) != 0);
`endif
            step_and_check(ren, ra, rb, rop, rcin);
        end

        repeat (LATENCY + 1) step_and_check(1'b0, 16'd0, 16'd0, `OP_NOP, 1'b0);

        $display("GLS %s: %0d PASS, %0d FAIL", `TOP_NAME, pass_cnt, fail_cnt);
        if (fail_cnt != 0) $fatal(1, "GLS failed!");
        $finish;
    end
endmodule
