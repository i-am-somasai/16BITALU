`timescale 1ns/1ps
// 16-bit Carry Lookahead Adder/Subtractor (2-level lookahead)
module cla16_addsub (
    input  wire [15:0] a,
    input  wire [15:0] b,
    input  wire        sub,      // 0: add, 1: subtract (a - b)
    output wire [15:0] sum,
    output wire        cout
);
    wire [15:0] b_xor;
    wire c0, c4, c8, c12, c16;
    wire [3:0] grp_p, grp_g;
    /* verilator lint_off UNUSEDSIGNAL */
    wire [3:0] unused_cout;
    /* verilator lint_on UNUSEDSIGNAL */

    assign b_xor = b ^ {16{sub}}; // if sub=1 => invert b
    assign c0    = sub;           // add 1 for subtraction

    // 4-bit blocks
    cla4 u0 (.a(a[3:0]),   .b(b_xor[3:0]),   .cin(c0),
             .sum(sum[3:0]),   .cout(unused_cout[0]), .grp_p(grp_p[0]), .grp_g(grp_g[0]));

    cla4 u1 (.a(a[7:4]),   .b(b_xor[7:4]),   .cin(c4),
             .sum(sum[7:4]),   .cout(unused_cout[1]), .grp_p(grp_p[1]), .grp_g(grp_g[1]));

    cla4 u2 (.a(a[11:8]),  .b(b_xor[11:8]),  .cin(c8),
             .sum(sum[11:8]),  .cout(unused_cout[2]), .grp_p(grp_p[2]), .grp_g(grp_g[2]));

    cla4 u3 (.a(a[15:12]), .b(b_xor[15:12]), .cin(c12),
             .sum(sum[15:12]), .cout(unused_cout[3]), .grp_p(grp_p[3]), .grp_g(grp_g[3]));

    // 2nd-level group lookahead carry equations
    assign c4  = grp_g[0] | (grp_p[0] & c0);
    assign c8  = grp_g[1] | (grp_p[1] & grp_g[0]) | (grp_p[1] & grp_p[0] & c0);
    assign c12 = grp_g[2] | (grp_p[2] & grp_g[1]) | (grp_p[2] & grp_p[1] & grp_g[0]) |
                            (grp_p[2] & grp_p[1] & grp_p[0] & c0);
    assign c16 = grp_g[3] | (grp_p[3] & grp_g[2]) | (grp_p[3] & grp_p[2] & grp_g[1]) |
                            (grp_p[3] & grp_p[2] & grp_p[1] & grp_g[0]) |
                            (grp_p[3] & grp_p[2] & grp_p[1] & grp_p[0] & c0);

    assign cout = c16;
endmodule
