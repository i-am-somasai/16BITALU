`timescale 1ns/1ps
// 4-bit Carry-Lookahead Block with Group Propagate and Group Generate
module adder_cla4 (
    input  wire [3:0] a,
    input  wire [3:0] b,
    input  wire       cin,
    output wire [3:0] sum,
    output wire       grp_p,
    output wire       grp_g
);
    wire [3:0] p_bit;
    wire [3:0] g_bit;
    wire c1, c2, c3;

    assign p_bit = a ^ b;
    assign g_bit = a & b;

    assign c1 = g_bit[0] | (p_bit[0] & cin);
    assign c2 = g_bit[1] | (p_bit[1] & g_bit[0]) | (p_bit[1] & p_bit[0] & cin);
    assign c3 = g_bit[2] | (p_bit[2] & g_bit[1]) | (p_bit[2] & p_bit[1] & g_bit[0]) |
                           (p_bit[2] & p_bit[1] & p_bit[0] & cin);

    assign sum[0] = p_bit[0] ^ cin;
    assign sum[1] = p_bit[1] ^ c1;
    assign sum[2] = p_bit[2] ^ c2;
    assign sum[3] = p_bit[3] ^ c3;

    assign grp_p = &p_bit;
    assign grp_g = g_bit[3] | (p_bit[3] & g_bit[2]) |
                              (p_bit[3] & p_bit[2] & g_bit[1]) |
                              (p_bit[3] & p_bit[2] & p_bit[1] & g_bit[0]);
endmodule
