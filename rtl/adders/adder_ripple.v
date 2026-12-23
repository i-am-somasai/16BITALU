`timescale 1ns/1ps
// Parameterized Ripple-Carry Adder (structural 1-bit full-adder chain)
module adder_ripple #(
    parameter WIDTH = 16
) (
    input  wire [WIDTH-1:0] a,
    input  wire [WIDTH-1:0] b,
    input  wire             cin,
    output wire [WIDTH-1:0] sum,
    output wire             cout
);
    /* verilator lint_off UNOPTFLAT */
    wire [WIDTH:0] c;
    /* verilator lint_on UNOPTFLAT */
    assign c[0] = cin;

    genvar i;
    generate
        for (i = 0; i < WIDTH; i = i + 1) begin : gen_fa
            wire p_i;
            wire g_i;
            assign p_i    = a[i] ^ b[i];
            assign g_i    = a[i] & b[i];
            assign sum[i] = p_i ^ c[i];
            assign c[i+1] = g_i | (p_i & c[i]);
        end
    endgenerate

    assign cout = c[WIDTH];
endmodule
