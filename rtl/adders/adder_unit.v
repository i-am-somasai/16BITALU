`timescale 1ns/1ps
`include "alu_defines.vh"

// Parameterized Adder Selector Wrapper
module adder_unit #(
    parameter WIDTH      = 16,
    parameter ADDER_ARCH = `ADDER_CLA
) (
    input  wire [WIDTH-1:0] a,
    input  wire [WIDTH-1:0] b,
    input  wire             cin,
    output wire [WIDTH-1:0] sum,
    output wire             cout
);
    generate
        if (ADDER_ARCH == `ADDER_RIPPLE) begin : gen_ripple
            adder_ripple #(.WIDTH(WIDTH)) u_add (
                .a(a), .b(b), .cin(cin), .sum(sum), .cout(cout)
            );
        end else if (ADDER_ARCH == `ADDER_CLA) begin : gen_cla
            adder_cla #(.WIDTH(WIDTH)) u_add (
                .a(a), .b(b), .cin(cin), .sum(sum), .cout(cout)
            );
        end else if (ADDER_ARCH == `ADDER_CSEL) begin : gen_csel
            adder_csel #(.WIDTH(WIDTH)) u_add (
                .a(a), .b(b), .cin(cin), .sum(sum), .cout(cout)
            );
        end else if (ADDER_ARCH == `ADDER_KOGGE_STONE) begin : gen_ks
            adder_kogge_stone #(.WIDTH(WIDTH)) u_add (
                .a(a), .b(b), .cin(cin), .sum(sum), .cout(cout)
            );
        end else begin : gen_bk
            adder_brent_kung #(.WIDTH(WIDTH)) u_add (
                .a(a), .b(b), .cin(cin), .sum(sum), .cout(cout)
            );
        end
    endgenerate
endmodule
