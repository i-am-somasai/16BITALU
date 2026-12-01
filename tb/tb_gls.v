`timescale 1ns/1ps
`include "alu_defines.vh"

`ifndef TOP_MODULE
  `define TOP_MODULE alu16_ripple_top
`endif
`ifndef WIDTH
  `define WIDTH 16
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
`ifndef NUM_RAND
  `define NUM_RAND 1000
`endif

// Parameterized Gate-Level Netlist Self-Checking Testbench & Representative VCD Generator
module tb_gls;
    localparam integer WIDTH   = `WIDTH;
    localparam integer LATENCY = `LATENCY;
    localparam integer HAS_MUL = `HAS_MUL;
    localparam [WIDTH-1:0] ZERO_W = {WIDTH{1'b0}};
    localparam [WIDTH-1:0] ONES_W = {WIDTH{1'b1}};
    localparam [WIDTH-1:0] ONE_W  = {{(WIDTH-1){1'b0}}, 1'b1};
    localparam [WIDTH-1:0] SMIN_W = {1'b1, {(WIDTH-1){1'b0}}};
    localparam [WIDTH-1:0] SMAX_W = {1'b0, {(WIDTH-1){1'b1}}};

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

    reg [WIDTH-1:0] exp_res_q   [0:3];
    reg [WIDTH-1:0] exp_hi_q    [0:3];
    reg [4:0]       exp_flags_q [0:3];
    reg             exp_val_q   [0:3];
    reg [WIDTH-1:0] hold_res, hold_hi;
    reg [4:0]       hold_flags;

    integer pass_cnt, fail_cnt, rng_seed, i, op_i;

    task compute_golden;
        input  [WIDTH-1:0] in_a, in_b;
        input  [4:0]       in_op;
        input              in_cin;
        output [WIDTH-1:0] g_res, g_hi;
        output [4:0]       g_flags;

        reg [WIDTH:0]            tmp_add;
        reg [WIDTH-1:0]          op_a, op_b;
        reg                      op_cin, ovf, sh_c;
        reg [2*WIDTH-1:0]        tmp_mul;
        reg signed [2*WIDTH-1:0] tmp_muls;
        integer                  sh_amt;
        begin
            g_res = ZERO_W; g_hi = ZERO_W; g_flags = 5'd0;
            tmp_add = {(WIDTH+1){1'b0}}; op_a = in_a; op_b = in_b; op_cin = 1'b0; ovf = 1'b0;
            tmp_mul = {(2*WIDTH){1'b0}}; tmp_muls = {(2*WIDTH){1'b0}}; sh_amt = 0; sh_c = 1'b0;
            case (in_op)
                `OP_NOP: begin
                    g_res = ZERO_W; g_flags = {~^(ZERO_W), 4'b0001};
                end
                `OP_ADD, `OP_ADC, `OP_SUB, `OP_SBC, `OP_INC, `OP_DEC, `OP_NEG, `OP_CMP: begin
                    case (in_op)
                        `OP_ADD: begin op_a = in_a;   op_b = in_b;   op_cin = 1'b0; end
                        `OP_ADC: begin op_a = in_a;   op_b = in_b;   op_cin = in_cin; end
                        `OP_SUB,
                        `OP_CMP: begin op_a = in_a;   op_b = ~in_b;  op_cin = 1'b1; end
                        `OP_SBC: begin op_a = in_a;   op_b = ~in_b;  op_cin = in_cin; end
                        `OP_INC: begin op_a = in_a;   op_b = ZERO_W; op_cin = 1'b1; end
                        `OP_DEC: begin op_a = in_a;   op_b = ~ONE_W; op_cin = 1'b1; end
                        default: begin op_a = ZERO_W; op_b = ~in_a;  op_cin = 1'b1; end
                    endcase
                    tmp_add = {1'b0, op_a} + {1'b0, op_b} + {{WIDTH{1'b0}}, op_cin};
                    ovf     = (op_a[WIDTH-1] == op_b[WIDTH-1]) && (tmp_add[WIDTH-1] != op_a[WIDTH-1]);
                    g_res   = (in_op == `OP_CMP) ? ZERO_W : tmp_add[WIDTH-1:0];
                    g_flags = {~^tmp_add[WIDTH-1:0], ovf, tmp_add[WIDTH], tmp_add[WIDTH-1], (tmp_add[WIDTH-1:0] == ZERO_W)};
                end
                `OP_AND:   begin g_res = in_a & in_b;    g_flags = {~^g_res, 2'b00, g_res[WIDTH-1], (g_res == ZERO_W)}; end
                `OP_OR:    begin g_res = in_a | in_b;    g_flags = {~^g_res, 2'b00, g_res[WIDTH-1], (g_res == ZERO_W)}; end
                `OP_XOR:   begin g_res = in_a ^ in_b;    g_flags = {~^g_res, 2'b00, g_res[WIDTH-1], (g_res == ZERO_W)}; end
                `OP_NOT:   begin g_res = ~in_a;          g_flags = {~^g_res, 2'b00, g_res[WIDTH-1], (g_res == ZERO_W)}; end
                `OP_NAND:  begin g_res = ~(in_a & in_b); g_flags = {~^g_res, 2'b00, g_res[WIDTH-1], (g_res == ZERO_W)}; end
                `OP_NOR:   begin g_res = ~(in_a | in_b); g_flags = {~^g_res, 2'b00, g_res[WIDTH-1], (g_res == ZERO_W)}; end
                `OP_XNOR:  begin g_res = ~(in_a ^ in_b); g_flags = {~^g_res, 2'b00, g_res[WIDTH-1], (g_res == ZERO_W)}; end
                `OP_PASSB: begin g_res = in_b;           g_flags = {~^g_res, 2'b00, g_res[WIDTH-1], (g_res == ZERO_W)}; end
                `OP_MINU:  begin g_res = (in_a < in_b) ? in_a : in_b; g_flags = {~^g_res, 2'b00, g_res[WIDTH-1], (g_res == ZERO_W)}; end
                `OP_MAXU:  begin g_res = (in_a > in_b) ? in_a : in_b; g_flags = {~^g_res, 2'b00, g_res[WIDTH-1], (g_res == ZERO_W)}; end
                `OP_MINS:  begin g_res = ($signed(in_a) < $signed(in_b)) ? in_a : in_b; g_flags = {~^g_res, 2'b00, g_res[WIDTH-1], (g_res == ZERO_W)}; end
                `OP_MAXS:  begin g_res = ($signed(in_a) > $signed(in_b)) ? in_a : in_b; g_flags = {~^g_res, 2'b00, g_res[WIDTH-1], (g_res == ZERO_W)}; end
                `OP_SLL: begin
                    if (in_b >= WIDTH) begin g_res = ZERO_W; sh_c = (in_b == WIDTH) ? in_a[0] : 1'b0; end
                    else begin sh_amt = in_b; g_res = in_a << sh_amt; sh_c = (sh_amt == 0) ? 1'b0 : in_a[WIDTH - sh_amt]; end
                    g_flags = {~^g_res, 1'b0, sh_c, g_res[WIDTH-1], (g_res == ZERO_W)};
                end
                `OP_SRL: begin
                    if (in_b >= WIDTH) begin g_res = ZERO_W; sh_c = (in_b == WIDTH) ? in_a[WIDTH-1] : 1'b0; end
                    else begin sh_amt = in_b; g_res = in_a >> sh_amt; sh_c = (sh_amt == 0) ? 1'b0 : in_a[sh_amt - 1]; end
                    g_flags = {~^g_res, 1'b0, sh_c, g_res[WIDTH-1], (g_res == ZERO_W)};
                end
                `OP_SRA: begin
                    if (in_b >= WIDTH) begin g_res = {WIDTH{in_a[WIDTH-1]}}; sh_c = in_a[WIDTH-1]; end
                    else begin sh_amt = in_b; g_res = $signed(in_a) >>> sh_amt; sh_c = (sh_amt == 0) ? 1'b0 : in_a[sh_amt - 1]; end
                    g_flags = {~^g_res, 1'b0, sh_c, g_res[WIDTH-1], (g_res == ZERO_W)};
                end
                `OP_ROL: begin
                    sh_amt = (WIDTH <= 8) ? in_b[2:0] : (WIDTH <= 16) ? in_b[3:0] : in_b[4:0];
                    if (WIDTH == 24 && sh_amt >= 24) sh_amt = sh_amt - 24;
                    g_res  = (sh_amt == 0) ? in_a : ((in_a << sh_amt) | (in_a >> (WIDTH - sh_amt)));
                    sh_c   = (sh_amt == 0) ? 1'b0 : g_res[0];
                    g_flags = {~^g_res, 1'b0, sh_c, g_res[WIDTH-1], (g_res == ZERO_W)};
                end
                `OP_ROR: begin
                    sh_amt = (WIDTH <= 8) ? in_b[2:0] : (WIDTH <= 16) ? in_b[3:0] : in_b[4:0];
                    if (WIDTH == 24 && sh_amt >= 24) sh_amt = sh_amt - 24;
                    g_res  = (sh_amt == 0) ? in_a : ((in_a >> sh_amt) | (in_a << (WIDTH - sh_amt)));
                    sh_c   = (sh_amt == 0) ? 1'b0 : g_res[WIDTH-1];
                    g_flags = {~^g_res, 1'b0, sh_c, g_res[WIDTH-1], (g_res == ZERO_W)};
                end
                `OP_MUL: begin
                    if (HAS_MUL == 0) begin g_res = ZERO_W; g_hi = ZERO_W; g_flags = {~^(ZERO_W), 4'b0001}; end
                    else begin
                        tmp_mul = {{WIDTH{1'b0}}, in_a} * {{WIDTH{1'b0}}, in_b};
                        g_res = tmp_mul[WIDTH-1:0]; g_hi = tmp_mul[2*WIDTH-1:WIDTH];
                        g_flags = {~^g_res, |g_hi, |g_hi, tmp_mul[2*WIDTH-1], (tmp_mul == {(2*WIDTH){1'b0}})};
                    end
                end
                `OP_MULS: begin
                    if (HAS_MUL == 0) begin g_res = ZERO_W; g_hi = ZERO_W; g_flags = {~^(ZERO_W), 4'b0001}; end
                    else begin
                        tmp_muls = $signed({{WIDTH{in_a[WIDTH-1]}}, in_a}) * $signed({{WIDTH{in_b[WIDTH-1]}}, in_b});
                        g_res = tmp_muls[WIDTH-1:0]; g_hi = tmp_muls[2*WIDTH-1:WIDTH];
                        g_flags = {~^g_res, (g_hi != {WIDTH{g_res[WIDTH-1]}}), 1'b0, tmp_muls[2*WIDTH-1], (tmp_muls == {(2*WIDTH){1'b0}})};
                    end
                end
                default: begin g_res = ZERO_W; g_hi = ZERO_W; g_flags = {~^(ZERO_W), 4'b0001}; end
            endcase
        end
    endtask

    task step_and_check;
        input              in_en;
        input [WIDTH-1:0]  in_a, in_b;
        input [4:0]        in_op;
        input              in_cin;
        reg [WIDTH-1:0] g_res, g_hi;
        reg [4:0]       g_flags;
        integer         k;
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

    reg [WIDTH-1:0] ra, rb;
    reg [4:0]       rop;
    reg             rcin, ren;

    initial begin
        $dumpfile(`VCD_FILE);
        $dumpvars(0, dut);

        pass_cnt = 0; fail_cnt = 0; rng_seed = 32'hCAFE_BEEF;
        for (i = 0; i < 4; i = i + 1) begin
            exp_res_q[i] = ZERO_W; exp_hi_q[i] = ZERO_W; exp_flags_q[i] = 5'd0; exp_val_q[i] = 1'b0;
        end
        hold_res = ZERO_W; hold_hi = ZERO_W; hold_flags = 5'd0;

        rst_n = 1'b0; en = 1'b0; test_mode = 1'b0; a = ZERO_W; b = ZERO_W; opcode = 5'd0; carry_in = 1'b0;
        repeat (4) @(posedge clk);
        #2;
        rst_n = 1'b1;

        // Directed corners across all opcodes
        for (op_i = 0; op_i <= `OP_MULS; op_i = op_i + 1) begin
            step_and_check(1'b1, ZERO_W, ZERO_W, op_i[4:0], 1'b0);
            step_and_check(1'b1, ONES_W, ONE_W,  op_i[4:0], 1'b1);
            step_and_check(1'b1, SMIN_W, SMAX_W, op_i[4:0], 1'b0);
        end

        // Representative workload (default 75% active mixed ALU+MUL, 25% idle en=0)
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

        repeat (LATENCY + 1) step_and_check(1'b0, ZERO_W, ZERO_W, `OP_NOP, 1'b0);

        $display("GLS %s: %0d PASS, %0d FAIL", `TOP_NAME, pass_cnt, fail_cnt);
        if (fail_cnt != 0) $fatal(1, "GLS failed!");
        $finish;
    end
endmodule
