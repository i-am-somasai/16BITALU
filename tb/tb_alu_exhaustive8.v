`timescale 1ns/1ps
`include "alu_defines.vh"

// Exhaustive 8-bit Verification across all 5 Adder Architectures and 3 Multiplier Architectures
// Tests all 256 x 256 = 65,536 operand pairs for ADD/SUB (x2 carry-in) and MUL/MULS.
module tb_alu_exhaustive8;
    reg  [7:0]  a, b;
    reg         cin;
    reg         is_signed;

    wire [7:0]  s_rca, s_cla, s_csel, s_ks, s_bk;
    wire        c_rca, c_cla, c_csel, c_ks, c_bk;

    wire [15:0] ms_arr, mc_arr, p_arr;
    wire [15:0] ms_wal, mc_wal, p_wal;
    wire [15:0] ms_bth, mc_bth, p_bth;

    adder_unit #(.WIDTH(8), .ADDER_ARCH(`ADDER_RIPPLE))      u_rca  (.a(a), .b(b), .cin(cin), .sum(s_rca),  .cout(c_rca));
    adder_unit #(.WIDTH(8), .ADDER_ARCH(`ADDER_CLA))         u_cla  (.a(a), .b(b), .cin(cin), .sum(s_cla),  .cout(c_cla));
    adder_unit #(.WIDTH(8), .ADDER_ARCH(`ADDER_CSEL))        u_csel (.a(a), .b(b), .cin(cin), .sum(s_csel), .cout(c_csel));
    adder_unit #(.WIDTH(8), .ADDER_ARCH(`ADDER_KOGGE_STONE)) u_ks   (.a(a), .b(b), .cin(cin), .sum(s_ks),   .cout(c_ks));
    adder_unit #(.WIDTH(8), .ADDER_ARCH(`ADDER_BRENT_KUNG))  u_bk   (.a(a), .b(b), .cin(cin), .sum(s_bk),   .cout(c_bk));

    mul_unit #(.WIDTH(8), .MUL_ARCH(`MUL_ARRAY))   u_arr (.a(a), .b(b), .is_signed(is_signed), .sum_vec(ms_arr), .carry_vec(mc_arr), .prod(p_arr));
    mul_unit #(.WIDTH(8), .MUL_ARCH(`MUL_WALLACE)) u_wal (.a(a), .b(b), .is_signed(is_signed), .sum_vec(ms_wal), .carry_vec(mc_wal), .prod(p_wal));
    mul_unit #(.WIDTH(8), .MUL_ARCH(`MUL_BOOTH))   u_bth (.a(a), .b(b), .is_signed(is_signed), .sum_vec(ms_bth), .carry_vec(mc_bth), .prod(p_bth));

    integer ia, ib, ic, isgn;
    reg [8:0]  exp_add;
    reg [15:0] exp_mul;
    reg signed [15:0] exp_muls;
    integer total_checks;
    integer fail_cnt;

    initial begin
        total_checks = 0;
        fail_cnt     = 0;
        is_signed    = 1'b0;

        // Exhaustive 8-bit Adder check: 2 * 256 * 256 = 131,072 vectors across 5 adders
        for (ic = 0; ic < 2; ic = ic + 1) begin
            cin = ic[0];
            for (ia = 0; ia < 256; ia = ia + 1) begin
                a = ia[7:0];
                for (ib = 0; ib < 256; ib = ib + 1) begin
                    b = ib[7:0];
                    #1;
                    exp_add = {1'b0, a} + {1'b0, b} + {8'd0, cin};
                    if ({c_rca, s_rca} !== exp_add || {c_cla, s_cla} !== exp_add ||
                        {c_csel, s_csel} !== exp_add || {c_ks, s_ks} !== exp_add ||
                        {c_bk, s_bk} !== exp_add) begin
                        $display("FAIL [8b adder] a=%h b=%h cin=%b exp=%h rca=%h cla=%h csel=%h ks=%h bk=%h",
                                 a, b, cin, exp_add, {c_rca, s_rca}, {c_cla, s_cla},
                                 {c_csel, s_csel}, {c_ks, s_ks}, {c_bk, s_bk});
                        fail_cnt = fail_cnt + 1;
                        if (fail_cnt > 10) $fatal(1, "Exhaustive 8-bit adder failed");
                    end
                    total_checks = total_checks + 5;
                end
            end
        end

        // Exhaustive 8-bit Multiplier check (unsigned & signed): 2 * 65,536 vectors across 3 multipliers
        cin = 1'b0;
        for (isgn = 0; isgn < 2; isgn = isgn + 1) begin
            is_signed = isgn[0];
            for (ia = 0; ia < 256; ia = ia + 1) begin
                a = ia[7:0];
                for (ib = 0; ib < 256; ib = ib + 1) begin
                    b = ib[7:0];
                    #1;
                    if (is_signed) begin
                        exp_muls = $signed({{8{a[7]}}, a}) * $signed({{8{b[7]}}, b});
                        exp_mul  = exp_muls;
                    end else begin
                        exp_mul  = {8'd0, a} * {8'd0, b};
                    end
                    if (p_arr !== exp_mul || p_wal !== exp_mul || p_bth !== exp_mul) begin
                        $display("FAIL [8b mul sgn=%b] a=%h b=%h exp=%h arr=%h wal=%h bth=%h",
                                 is_signed, a, b, exp_mul, p_arr, p_wal, p_bth);
                        fail_cnt = fail_cnt + 1;
                        if (fail_cnt > 10) $fatal(1, "Exhaustive 8-bit multiplier failed");
                    end
                    total_checks = total_checks + 3;
                end
            end
        end

        $display("EXHAUSTIVE 8-BIT CHECK: %0d unit evaluations PASS, %0d FAIL", total_checks, fail_cnt);
        if (fail_cnt != 0) $fatal(1, "Exhaustive 8-bit failed!");
        $finish;
    end
endmodule
