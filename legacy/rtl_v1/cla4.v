`timescale 1ns/1ps
// 4-bit Carry Lookahead Block
module cla4 (
    input  wire [3:0] a,
    input  wire [3:0] b,
    input  wire       cin,
    output wire [3:0] sum,
    output wire       cout,
    output wire       grp_p, // group propagate
    output wire       grp_g  // group generate
);
    wire [3:0] p_bit, g_bit;
    wire c1, c2, c3, c4;

    assign p_bit = a ^ b;    // propagate
    assign g_bit = a & b;    // generate

    assign c1 = g_bit[0] | (p_bit[0] & cin);
    assign c2 = g_bit[1] | (p_bit[1] & g_bit[0]) | (p_bit[1] & p_bit[0] & cin);
    assign c3 = g_bit[2] | (p_bit[2] & g_bit[1]) | (p_bit[2] & p_bit[1] & g_bit[0]) |
                           (p_bit[2] & p_bit[1] & p_bit[0] & cin);
    assign c4 = g_bit[3] | (p_bit[3] & g_bit[2]) |
                           (p_bit[3] & p_bit[2] & g_bit[1]) |
                           (p_bit[3] & p_bit[2] & p_bit[1] & g_bit[0]) |
                           (p_bit[3] & p_bit[2] & p_bit[1] & p_bit[0] & cin);

    assign sum[0] = p_bit[0] ^ cin;
    assign sum[1] = p_bit[1] ^ c1;
    assign sum[2] = p_bit[2] ^ c2;
    assign sum[3] = p_bit[3] ^ c3;

    assign cout = c4;

    // Group signals
    assign grp_p = p_bit[3] & p_bit[2] & p_bit[1] & p_bit[0];
    assign grp_g = g_bit[3] | (p_bit[3] & g_bit[2]) |
                              (p_bit[3] & p_bit[2] & g_bit[1]) |
                              (p_bit[3] & p_bit[2] & p_bit[1] & g_bit[0]);
endmodule
